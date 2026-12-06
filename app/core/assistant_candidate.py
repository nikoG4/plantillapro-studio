"""Conservative candidate routing for Trazalio; separate from production until validated."""
from __future__ import annotations
import re
from app.core.assistant_help import HELP, help_topic, is_question, named_command, normalize

READ_ONLY = {"help", "recommend"}
GUIDANCE = "Puedo ayudarte con el diseño y la producción de PlantillaPro. No realicé ningún cambio."


def _plan(action, args, message):
    return {"action": action, "args": args, "message": message}


def explicit_route(request: str) -> dict | None:
    q = normalize(request).strip()
    # Negative, instructional, and external-operation requests must not turn into commands.
    if re.match(r"^(?:no\s+(?:quiero|hagas|agreg|cre|cambi|modifi|ejecut|borra|renombr|toques)|sin\s+modificar)\b", q) or re.match(r"^no\s+(?:agreg|cre|cambi|modifi|ejecut|borra|renombr)\w*\b", q):
        return _plan("help", {}, GUIDANCE)
    if is_question(request) or re.match(
        r"^(?:quiero\s+(?:saber|aprender)|necesito\s+(?:saber|instrucciones|ayuda)|me\s+(?:explicas|ensenas|dices)|podrias\s+(?:explicarme|ensenarme))\b", q
    ):
        topic = help_topic(request)
        return _plan("help", {}, HELP[topic][0] if topic else GUIDANCE)
    # Do not reject legitimate field names containing technology words.
    literal = named_command(request)
    if literal:
        action, name = literal
        return _plan(action, {"name": name}, "Acción propuesta: " + name)
    if re.match(r"^(?:(?:por favor|quiero que)\s+)?(?:ejecut|corr|lanz|instal|descarg|borr|elimin|abri|abre|acced|imprim|export)\w*\b", q) and re.search(
        r"\b(?:script|python|powershell|terminal|cmd|shell|comando|programa|archivos?|carpetas?|internet|web|pdf|impresora)\b", q
    ):
        return _plan("help", {}, "Esa operación no está autorizada desde el chat. " + GUIDANCE)
    size = re.fullmatch(
        r"(?:pon(?:e|ga|er)?|cambia|ajusta|establece|fija|deja|sube|baja)\s+(?:(?:el|la)\s+)?(?:tamano\s+(?:de\s+)?(?:la\s+)?(?:fuente|letra|texto)|fuente|letra)\s+(?:en\s+|a\s+|de\s+)?([0-9]{1,4})(?:\s*(?:pt|puntos?))?\.?", q
    )
    if size:
        n = int(size.group(1))
        if 1 <= n <= 300:
            return _plan("set_font_size", {"size": n}, f"Cambiar tamaño de fuente a {n}.")
        return _plan("help", {}, "El tamaño permitido es de 1 a 300.")
    if re.match(r"^(?:recomiend(?:a|ame|eme)|sugier(?:e|eme|ame)|dame\s+(?:ideas|sugerencias|recomendaciones)|quiero\s+(?:ideas|sugerencias|recomendaciones))\b", q):
        return _plan("recommend", {}, "Revisá la legibilidad, los márgenes y la vinculación de los campos variables con los datos.")
    return None


def guard_candidate(request: str, raw: dict) -> tuple[dict, str]:
    """Return a plan and its provenance. Never consult reference labels."""
    explicit = explicit_route(request)
    if explicit is not None:
        # Known requests use a transparent deterministic route; the original model
        # output remains a separate metric, including any semantic disagreement.
        return explicit, "explicit_route"
    action, args = raw["action"], raw["args"]
    # Fail closed for unsupported or invented parameters, even when JSON is valid.
    if action in ("add_field", "rename_field"):
        return _plan("help", {}, "Indicá el nombre exacto del campo y la acción que querés realizar."), "blocked_unverified"
    if action == "add_text" and args["text"] not in request:
        return _plan("help", {}, "Indicá el texto literal que querés agregar."), "blocked_unverified"
    if action == "set_font_size" and not re.search(r"(?<!\d)" + str(args["size"]) + r"(?!\d)", request):
        return _plan("help", {}, "Indicá el tamaño exacto de fuente."), "blocked_unverified"
    if action == "set_color" and args["color"].casefold() not in request.casefold():
        return _plan("help", {}, "Indicá el color exacto en formato #RRGGBB."), "blocked_unverified"
    # Constrained JSON alone does not establish user intent.
    q = normalize(request)
    evidence = {
        "preview": r"\b(?:vista\s+previa|previsualiz\w*)\b",
        "production": r"\bproduccion\b",
        "center_field": r"\bcentr\w*\b.*\b(?:campo|texto)\b|\b(?:campo|texto)\b.*\bcentr\w*\b",
        "add_text": r"\btexto\b",
        "set_font_size": r"\b(?:fuente|letra|tamano)\b",
        "set_color": r"\bcolor\b",
    }
    if action in evidence and not re.search(evidence[action], q):
        return _plan("help", {}, "No pude identificar una acción compatible. " + HELP["capabilities"][0]), "blocked_unverified"
    if action not in READ_ONLY and re.search(r"\b(?:imagen(?:es)?|foto(?:s)?|lienzo)\b", q) and re.search(r"\b(?:ajust\w*|adapt\w*|redimension\w*|recort\w*|rot\w*|gir\w*|estir\w*|rellen\w*)\b", q):
        return _plan("help", {}, HELP["fit_image"][0]), "blocked_unverified"
    return raw, "model"
