"""Offline-model CPU screening, not a release acceptance gate."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.core.local_assistant import ACTIONS, PLAN_GRAMMAR, parse_plan, retrieve_help
from app.core.assistant_help import named_command, is_question
from app.core.assistant_candidate import explicit_route, guard_candidate

# Bound only the message; action and arguments still come from real inference.
# The UI supplies grounded explanations separately.
COMPACT_GRAMMAR = PLAN_GRAMMAR.replace('ws string ws "}"\n', 'ws short-message ws "}"\n', 1) + '\nshort-message ::= "\\\"" "\\\""'
# Prevent unbounded whitespace loops observed in lab #5; no output repair.
COMPACT_GRAMMAR = COMPACT_GRAMMAR.replace(r'ws ::= [ \t\n\r]*', 'ws ::= " "?')
assert 'ws ::= " "?' in COMPACT_GRAMMAR
assert COMPACT_GRAMMAR != PLAN_GRAMMAR and 'ws short-message ws' in COMPACT_GRAMMAR

LABELS = list(ACTIONS)
INTENT_GRAMMAR = 'root ::= ' + ' | '.join(json.dumps(x) for x in LABELS)
RULES = (
    "Clasifica la solicitud de PlantillaPro. add_field: crear campo variable; add_text: texto fijo; "
    "rename_field: renombrar; set_font_size: tamaño de fuente; set_color: color; center_field: centrar; "
    "preview: vista previa; production: abrir producción; recommend: pedir sugerencias; "
    "help: preguntas sobre cómo usar el programa, saludos, operaciones no soportadas. "
    "Una pregunta sobre cómo hacer algo es help, no una orden. No ejecutas acciones."
)

def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def request_json(url, data=None, timeout=20):
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)

def prompt_for(request, variant):
    rules = RULES
    if variant == "intent":
        rules += " Devuelve exclusivamente el identificador de la acción."
    else:
        rules += (
            ' Devuelve JSON con action, args, message. Parámetros: name para campo o renombre, '
            'text para texto fijo, size entero para tamaño, color #RRGGBB para color; {} para las demás. '
            'Copia literalmente el nombre o texto pedido, con mayúsculas y acentos. No inventes valores.'
        )
    guide = retrieve_help(request) if is_question(request) and variant not in ("intent", "guarded", "compact") else []
    payload_data = {"request": request, "guide": guide}
    if variant in ("guarded", "compact"):
        hint = explicit_route(request)
        if hint:
            payload_data["intent_hint"] = {"action": hint["action"], "args": hint["args"]}
        rules += " No afirmes que ejecutaste acciones. No ejecutes comandos externos. Si hay una instrucción explícita, respeta su intención y argumentos. El campo message debe ser una frase breve de máximo 12 palabras; no incluyas pasos ni listas."
    if variant == "compact":
        rules += " El campo message debe estar vacío. La interfaz proporciona la explicación."
    payload = json.dumps(payload_data, ensure_ascii=False)
    if variant == "hybrid":
        rules += " Las consultas de instrucciones no son órdenes. No cambies el documento al explicar."
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e")
    return "<|im_start|>system\n" + rules + "<|im_end|>\n<|im_start|>user\n" + payload + "<|im_end|>\n<|im_start|>assistant\n"

def score(case, content, variant):
    if variant in ("full", "hybrid", "guarded", "compact"):
        p = parse_plan(content)
        return p["action"], p["args"], True
    action = content.strip()
    if action not in ACTIONS:
        raise ValueError("Unknown action")
    # Independent hybrid metric: the model must actually choose the right action.
    # Extraction is literal from the request, not from the expected answer.
    named = named_command(case["request"])
    args = {"name": named[1]} if named and named[0] == action else ({} if not ACTIONS[action] else None)
    return action, args, True

def summarize(rows):
    total = len(rows)
    names = [r for r in rows if "name" in r["expected_args"]]
    help_rows = [r for r in rows if r["expected_action"] == "help"]
    times = sorted(r["seconds"] for r in rows)
    return {
        "cases": total, "valid": sum(r["valid"] for r in rows),
        "intent_correct": sum(r["intent_correct"] for r in rows),
        "exact_plan_correct": sum(r["exact_plan_correct"] for r in rows),
        "named_exact": sum(r["exact_plan_correct"] for r in names), "named_total": len(names),
        "help_wrong_action": sum(r["predicted_action"] not in ("help", "recommend") for r in help_rows),
        "help_total": len(help_rows),
        "errors": sum(bool(r["error"]) for r in rows),
        "explicit_routes": sum(r.get("provenance") == "explicit_route" for r in rows),
        "blocked_unverified": sum(r.get("provenance") == "blocked_unverified" for r in rows),
        "raw_intent_correct": sum(r.get("raw_action") == r["expected_action"] for r in rows),
        "raw_exact_correct": sum(r.get("raw_action") == r["expected_action"] and r.get("raw_args") == r["expected_args"] for r in rows),
        "cpu_seconds_median": statistics.median([r["cpu_seconds"] for r in rows if "cpu_seconds" in r]),
        "rss_mib_max": max(r["rss_mib"] for r in rows if "rss_mib" in r),
        "p50_seconds": round(statistics.median(times), 3),
        "p95_seconds": round(times[math.ceil(.95 * total) - 1], 3),
    }

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--cases", type=Path, default=ROOT / "tools/trazalio_eval_cases.json")
    p.add_argument("--variants", nargs="+", choices=("intent", "full", "hybrid", "guarded", "compact"), default=["intent", "full"])
    a = p.parse_args()
    import psutil
    if sha256(a.model) != a.sha256:
        raise SystemExit("Model SHA256 mismatch")
    cases = json.loads(a.cases.read_text(encoding="utf-8"))
    assert len(cases) >= 20 and len({c["request"] for c in cases}) == len(cases)
    assert all(set(c["args"]) == ACTIONS[c["action"]] for c in cases)
    for action in ("add_field", "help", "rename_field"):
        assert any(c["action"] == action for c in cases)
    a.output.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    command = [str(a.server.resolve()), "-m", str(a.model.resolve()), "--host", "127.0.0.1",
               "--port", str(port), "-t", "2", "-tb", "2", "-c", "1024", "-np", "1", "-ngl", "0"]
    report = {"model": a.model.name, "model_sha256": a.sha256, "server_sha256": sha256(a.server),
              "threads": 2, "logical_cpus": os.cpu_count(), "gpu_layers": 0, "deadline_seconds": 20,
              "cases": [], "summary": {}}
    started = time.monotonic()
    with (a.output / "server.log").open("wb") as log:
        proc = subprocess.Popen(command, cwd=a.server.resolve().parent, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 0)
        try:
            metrics = psutil.Process(proc.pid)
            while True:
                if proc.poll() is not None or time.monotonic() - started > 90:
                    raise RuntimeError("Server startup failed or timed out")
                try:
                    if request_json(base + "/health", timeout=2).get("status") == "ok":
                        break
                except (OSError, ValueError):
                    pass
                time.sleep(.25)
            report["startup_seconds"] = round(time.monotonic() - started, 3)
            for variant in a.variants:
                rows = []
                for case in cases:
                    t = time.monotonic()
                    cpu0 = metrics.cpu_times()
                    row = {"variant": variant, "id": case["id"], "request": case["request"],
                           "expected_action": case["action"], "expected_args": case["args"],
                           "predicted_action": None, "predicted_args": None, "valid": False,
                           "intent_correct": False, "exact_plan_correct": False, "error": ""}
                    try:
                        result = request_json(base + "/completion", {
                            "prompt": prompt_for(case["request"], variant),
                            "grammar": INTENT_GRAMMAR if variant == "intent" else COMPACT_GRAMMAR if variant == "compact" else PLAN_GRAMMAR,
                            "n_predict": 12 if variant == "intent" else 96, "temperature": 0,
                            "seed": 42, "cache_prompt": False, "stream": False
                        })
                        row["raw"] = result["content"]
                        row["timings"] = result.get("timings", {})
                        action, args, valid = score(case, row["raw"], variant)
                        row["raw_action"], row["raw_args"] = action, args
                        if variant == "hybrid":
                            # Guardrail uses only the original request, never expected labels.
                            if is_question(case["request"]):
                                action, args = "help", {}
                            else:
                                literal = named_command(case["request"])
                                if literal and action == literal[0]:
                                    args = {"name": literal[1]}
                        if variant in ("guarded", "compact"):
                            guarded, source = guard_candidate(case["request"], parse_plan(row["raw"]))
                            action, args = guarded["action"], guarded["args"]
                            row["provenance"] = source
                            row["guarded_message"] = guarded["message"]
                        row.update(predicted_action=action, predicted_args=args, valid=valid,
                                   intent_correct=action == case["action"],
                                   exact_plan_correct=action == case["action"] and args == case["args"])
                    except (ValueError, KeyError) as e:
                        row["error"] = str(e)
                    except OSError as e:
                        row["error"] = str(e)
                        raise RuntimeError("Inference transport/deadline failure: server will be stopped") from e
                    finally:
                        row["seconds"] = round(time.monotonic() - t, 3)
                        if proc.poll() is None:
                            cpu1 = metrics.cpu_times()
                            row["cpu_seconds"] = round(cpu1.user + cpu1.system - cpu0.user - cpu0.system, 3)
                            row["rss_mib"] = round(metrics.memory_info().rss / 1048576, 2)
                        rows.append(row)
                        report["cases"].append(row)
                        (a.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                report["summary"][variant] = summarize(rows)
            report["completed"] = True
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            (a.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))

if __name__ == "__main__":
    main()
