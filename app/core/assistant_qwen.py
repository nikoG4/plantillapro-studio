"""Qwen candidate protocol shared with the CPU laboratory."""
from __future__ import annotations
import json
from app.core.local_assistant import PLAN_GRAMMAR, parse_plan, retrieve_help
from app.core.assistant_help import is_question
from app.core.assistant_candidate import explicit_route, guard_candidate, GUIDANCE
from app.core.assistant_runtime import LlamaServer, PersistentRuntime

COMPACT_GRAMMAR = PLAN_GRAMMAR.replace('ws string ws "}"\n', 'ws short-message ws "}"\n', 1) + '\nshort-message ::= "\\\"" "\\\""'
# Prevent unbounded whitespace loops observed in lab #5; no output repair.
COMPACT_GRAMMAR = COMPACT_GRAMMAR.replace(r'ws ::= [ \t\n\r]*', 'ws ::= " "?')
assert 'ws ::= " "?' in COMPACT_GRAMMAR
assert COMPACT_GRAMMAR != PLAN_GRAMMAR and 'ws short-message ws' in COMPACT_GRAMMAR

RULES = (
    "Clasifica la solicitud de PlantillaPro. add_field: crear campo variable; add_text: texto fijo; "
    "rename_field: renombrar; set_font_size: tamaño de fuente; set_color: color; center_field: centrar; "
    "preview: vista previa; production: abrir producción; recommend: pedir sugerencias; "
    "help: preguntas sobre cómo usar el programa, saludos, operaciones no soportadas. "
    "Una pregunta sobre cómo hacer algo es help, no una orden. No ejecutas acciones."
)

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


class QwenAssistant:
    def __init__(self, executable, model, threads=2):
        self.runtime = PersistentRuntime(lambda: LlamaServer(executable, model, threads=threads))

    def infer(self, request, cancel):
        if not isinstance(request, str) or not request.strip() or len(request) > 600:
            raise ValueError("Escribí una solicitud de hasta 600 caracteres.")
        raw = self.runtime.complete(prompt_for(request, "compact"), COMPACT_GRAMMAR, cancel)
        parsed = parse_plan(raw)
        plan, source = guard_candidate(request, parsed)
        if plan["action"] in ("help", "recommend") and not plan["message"].strip():
            plan = dict(plan, message=GUIDANCE if plan["action"] == "help" else "Revisá la legibilidad, los márgenes y los datos vinculados.")
        return plan, parsed, source

    def close(self):
        self.runtime.close()
