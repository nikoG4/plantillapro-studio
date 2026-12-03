"""Single-turn local assistant protocol. No tools, paths or shell commands from the LLM."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from threading import Event

from app.core.assistant_help import HELP, help_topic, is_question, named_command, normalize

ACTIONS = {
    "add_field": {"name"}, "add_text": {"text"}, "rename_field": {"name"},
    "set_font_size": {"size"}, "set_color": {"color"}, "center_field": set(),
    "preview": set(), "production": set(), "recommend": set(), "help": set(),
}
# Each alternative pairs the action with its own argument schema.
# The model still chooses the action and generates every argument.
PLAN_GRAMMAR = r'''root ::= "{" ws "\"action\"" ws ":" ws (named | text-action | size-action | color-action | empty-action) ws "," ws "\"message\"" ws ":" ws string ws "}"
named ::= ("\"add_field\"" | "\"rename_field\"") ws "," ws "\"args\"" ws ":" ws "{" ws "\"name\"" ws ":" ws string ws "}"
text-action ::= "\"add_text\"" ws "," ws "\"args\"" ws ":" ws "{" ws "\"text\"" ws ":" ws string ws "}"
size-action ::= "\"set_font_size\"" ws "," ws "\"args\"" ws ":" ws "{" ws "\"size\"" ws ":" ws ([1-9] [0-9]? | [12] [0-9] [0-9] | "300") ws "}"
color-action ::= "\"set_color\"" ws "," ws "\"args\"" ws ":" ws "{" ws "\"color\"" ws ":" ws "\"" "#" hex hex hex hex hex hex "\"" ws "}"
empty-action ::= ("\"center_field\"" | "\"preview\"" | "\"production\"" | "\"recommend\"" | "\"help\"") ws "," ws "\"args\"" ws ":" ws "{" ws "}"
hex ::= [0-9a-fA-F]
string ::= "\"" ([^"\\\x00-\x1f] | "\\" (["\\/bfnrt] | "u" hex hex hex hex))* "\""
ws ::= [ \t\n\r]*'''

MUTATIONS = {"add_field", "add_text", "rename_field", "set_font_size", "set_color", "center_field"}


def parse_plan(raw: str) -> dict:
    """Reject unknown actions, extra keys, bad types and trailing commands."""
    if len(raw) > 4000:
        raise ValueError("Respuesta demasiado larga.")
    raw = raw.strip().removesuffix("<|eot_id|>").strip()
    if raw.startswith("Assistant:"):
        raw = raw[len("Assistant:"):].strip()
    if raw.startswith("\x60\x60\x60json") and raw.endswith("\x60\x60\x60"):
        raw = raw[7:-3].strip()
    elif raw.startswith("\x60\x60\x60") and raw.endswith("\x60\x60\x60"):
        raw = raw[3:-3].strip()
    if len(raw) > 4000:
        raise ValueError("Respuesta demasiado larga.")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Clave JSON duplicada.")
            result[key] = value
        return result
    try:
        plan = json.loads(raw, object_pairs_hook=unique)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("La IA no devolvió un JSON válido.") from exc
    if not isinstance(plan, dict) or not isinstance(plan.get("action"), str):
        raise ValueError("La IA no devolvió una acción válida.")
    action = plan["action"]
    if action not in ACTIONS or set(plan) != {"action", "args", "message"}:
        raise ValueError("Acción no autorizada.")
    args, message = plan["args"], plan["message"]
    if not isinstance(args, dict) or set(args) != ACTIONS[action]:
        raise ValueError("Parámetros no válidos.")
    if not isinstance(message, str) or len(message) > 500:
        raise ValueError("Mensaje no válido.")
    for key in ("name", "text"):
        if key in args:
            value = args[key]
            if not isinstance(value, str) or not value.strip() or len(value) > (80 if key == "name" else 300):
                raise ValueError("Texto no válido.")
            if any(ord(c) < 32 for c in value):
                raise ValueError("No se permiten caracteres de control.")
            args[key] = value.strip()
    if "size" in args and (type(args["size"]) is not int or not 1 <= args["size"] <= 300):
        raise ValueError("Tamaño fuera de rango.")
    if "color" in args and (not isinstance(args["color"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", args["color"])):
        raise ValueError("Color inválido; se espera #RRGGBB.")
    return plan


def retrieve_help(request: str) -> list[str]:
    """Retrieve at most two grounded guide entries; no embedding model or network."""
    topic = help_topic(request)
    if topic:
        return [HELP[topic][0]]
    words = set(re.findall(r"[a-z0-9]+", normalize(request)))
    words -= {"como", "que", "para", "con", "del", "una", "puedo", "el", "la", "de", "en", "un", "se"}
    ranked = []
    for key, (guide, _) in HELP.items():
        tokens = set(re.findall(r"[a-z0-9]+", normalize(guide)))
        score = len(words & tokens)
        if score:
            ranked.append((score, key, guide))
    return [guide for _, _, guide in sorted(ranked, reverse=True)[:2]]


def build_prompt(request: str, context: dict) -> str:
    # Microsoft 2B-4T chat format. Short instructions and contrasting examples.
    rules = (
        "Eres Trazalio, asistente local de PlantillaPro. Devuelve solo un JSON con action, args, message en español. "
        "Acciones: add_field(name) crea campo variable; add_text(text) crea texto fijo; rename_field(name); "
        "set_font_size(size); set_color(color #RRGGBB); center_field(); preview(); production(); recommend(); help(). "
        "Parámetros vacíos son {}. Copia nombres y texto EXACTOS del usuario, sin inventar ni traducir. "
        "Las preguntas son help, sin cambios; sugerencias son recommend. Si no sabes, help. "
        "Nunca digas que ya ejecutaste una acción. No borres, imprimas, exportes ni accedas a archivos. "
        "Ejemplo: 'Crea un campo llamado Curso' -> "
        '{"action":"add_field","args":{"name":"Curso"},"message":"Crear campo Curso"}. '
        "Ejemplo: '¿Cómo creo un campo?' -> "
        '{"action":"help","args":{},"message":"Usa el botón de campo variable en Diseño"}.'
    )
    command = named_command(request)
    question = is_question(request)
    # Contextual retrieval replaces the complete manual in every prompt.
    payload = json.dumps({"request": request, "editor": context, "question": question,
                          "explicit_action": command[0] if command else None,
                          "explicit_name": command[1] if command else None,
                          "guide": retrieve_help(request) if question else []}, ensure_ascii=False)
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e")
    return "System: " + rules + "<|eot_id|>User: " + payload + "<|eot_id|>Assistant: "

def run_local(executable: str, model: str, prompt: str, threads: int, cancel: Event, timeout: float = 90, *, diagnostic_path: Path | None = None) -> dict:
    exe = Path(executable).expanduser().resolve()
    gguf = Path(model).expanduser().resolve()
    if not exe.is_file() or not gguf.is_file() or gguf.suffix.lower() != ".gguf":
        raise ValueError("Configura llama-completion de BitNet y el modelo GGUF.")
    threads = max(1, min(4, int(threads), os.cpu_count() or 1))
    if cancel.is_set():
        raise InterruptedError("Cancelado.")
    cmd = [str(exe), "-m", str(gguf), "-p", prompt, "-t", str(threads),
           "-tb", str(threads), "-c", "2048", "-n", "192", "-ngl", "0",
           "--temp", "0", "--no-display-prompt", "--no-conversation",
           "--override-kv", "tokenizer.ggml.pre=str:llama-bpe",
           "--grammar", PLAN_GRAMMAR]
    options = {}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    started = time.monotonic()
    with subprocess.Popen(cmd, cwd=str(exe.parent), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          shell=False, **options) as process:
        try:
            while True:
                if cancel.is_set():
                    raise InterruptedError("Cancelado.")
                if time.monotonic() - started > timeout:
                    raise TimeoutError(f"La inferencia superó {timeout:g} segundos.")
                try:
                    out, err = process.communicate(timeout=0.15)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if cancel.is_set():
                raise InterruptedError("Cancelado.")
            # Explicitly requested only by synthetic CI smoke tests, never normal user prompts.
            if diagnostic_path is not None:
                diagnostic_path.write_text(json.dumps({
                    "returncode": process.returncode,
                    "stdout_length": len(out),
                    "stderr_length": len(err),
                    "stdout_repr": repr(out[:8192]),
                    "stderr_tail": err[-12000:].decode("utf-8", errors="replace"),
                }, ensure_ascii=True, indent=2), encoding="utf-8")
            if process.returncode:
                raise RuntimeError("BitNet terminó con código " + str(process.returncode) +
                                   ". " + err.decode("utf-8", errors="replace")[-350:])
            try:
                # llama-completion appends a literal transport marker after EOS.
                # Remove only that exact terminal marker; the strict JSON parser
                # still rejects extra prose, multiple objects and invalid actions.
                raw = out.decode("utf-8", errors="strict").rstrip()
                raw = raw.removesuffix(" [end of text]").rstrip()
                return parse_plan(raw)
            except UnicodeDecodeError as exc:
                raise ValueError("El motor devolvió texto que no es UTF-8 válido.") from exc
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
