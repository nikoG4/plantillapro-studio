"""Explicit local editor commands; intentionally separate from model-generated plans."""
from __future__ import annotations

import re

from app.core.assistant_help import is_question, normalize
from app.core.models import ImageElement, TextField

LABELS = {
    "fit_image": "Ajustar imagen seleccionada al lienzo",
    "add_shape": "Insertar forma",
    "duplicate_item": "Duplicar elemento seleccionado",
    "front_item": "Traer elemento al frente",
    "back_item": "Enviar elemento al fondo",
    "lock_item": "Bloquear elemento seleccionado",
    "unlock_item": "Desbloquear elemento seleccionado",
    "bold": "Cambiar negrita del texto seleccionado",
    "italic": "Cambiar cursiva del texto seleccionado",
    "rotate_item": "Establecer rotación del elemento seleccionado",
    "opacity_item": "Cambiar opacidad del elemento seleccionado",
    "add_rows": "Agregar filas vacías en Producción",
    "enable_numbering": "Activar numeración del campo seleccionado",
}
SHAPES = {"rectangulo": "rectangle", "rectangulo redondeado": "rounded_rectangle",
          "elipse": "ellipse", "circulo": "circle", "triangulo": "triangle",
          "rombo": "diamond", "linea": "line"}


def _plan(action, **args):
    return {"action": action, "args": args, "message": ""}


def editor_plan(request):
    if is_question(request):
        return None
    q = normalize(request).strip().rstrip(".!").strip()
    q = re.sub(r"^por favor,?\s+", "", q)
    q = re.sub(r"\s+por favor$", "", q)
    target = r"(?:el\s+)?(?:elemento(?:\s+seleccionado)?|objeto(?:\s+seleccionado)?|(?:la\s+)?seleccion)"
    page = r"(?:lienzo|documento|pagina)"
    image = r"(?:la\s+)?imagen(?:\s+seleccionada)?"
    if re.fullmatch(r"(?:ajust(?:a|ar|ame|e)|adapt(?:a|ar|ame|e)|redimension(?:a|ar|ame|e)|estir(?:a|ar|ame|e))\s+" + image + r"\s+(?:al\s+(?:tamano\s+del\s+)?|a\s+las\s+dimensiones\s+del\s+)" + page, q):
        return _plan("fit_image", mode="stretch" if q.startswith("estir") else "contain")
    if re.fullmatch(r"rellen(?:a|ar|ame|e)\s+(?:el\s+)?" + page + r"\s+con\s+" + image, q):
        return _plan("fit_image", mode="cover")
    match = re.fullmatch(r"(?:agreg(?:a|ar|ame|ue)|cre(?:a|ar|ame|e)|insert(?:a|ar|ame|e))\s+(?:un[ao]?\s+)?(" + "|".join(SHAPES) + ")", q)
    if match:
        return _plan("add_shape", shape=SHAPES[match[1]])
    for verb, action in [
        (r"duplic(?:a|ar|ame|e)", "duplicate_item"),
        (r"(?:trae|traer|lleva|llevar|mueve|mover)", "front_item"),
        (r"(?:envia|enviar|manda|mandar|lleva|llevar|mueve|mover)", "back_item"),
        (r"bloque(?:a|ar|ame|e)", "lock_item"),
        (r"desbloque(?:a|ar|ame|e)", "unlock_item"),
    ]:
        suffix = r"\s+al frente" if action == "front_item" else r"\s+al fondo" if action == "back_item" else ""
        if re.fullmatch(verb + r"\s+" + target + suffix, q):
            return _plan(action)
    match = re.fullmatch(r"(pon(?:e|er)?|aplica|aplicar|activa|activar|quita|quitar|desactiva|desactivar)\s+(negrita|cursiva)(?:\s+(?:al|del|en el)\s+texto(?:\s+seleccionado)?)?", q)
    if match:
        return _plan("bold" if match[2] == "negrita" else "italic",
                     enabled=not match[1].startswith(("quit", "desactiv")))
    match = re.fullmatch(r"(?:gira|girar|rota|rotar)\s+" + target + r"\s+(?:a\s+)?(-?\d{1,3})\s*(?:grados?|°)", q)
    if match and -360 <= int(match[1]) <= 360:
        return _plan("rotate_item", degrees=int(match[1]))
    match = re.fullmatch(r"(?:cambia|cambiar|ajusta|ajustar|pon(?:e|er)?|fija|fijar)\s+(?:la\s+)?opacidad(?:\s+del\s+elemento(?:\s+seleccionado)?)?\s+(?:a|en|al)\s+(\d{1,3})\s*%", q)
    if match and 0 <= int(match[1]) <= 100:
        return _plan("opacity_item", percent=int(match[1]))
    match = re.fullmatch(r"(?:agrega|agregar|anade|anadir|crea|crear)\s+(una|\d{1,3})\s+filas?(?:\s+vacias?)?(?:\s+en produccion)?", q)
    if match:
        count = 1 if match[1] == "una" else int(match[1])
        if 1 <= count <= 100:
            return _plan("add_rows", count=count)
    if re.fullmatch(r"(?:activa|activar|habilita|habilitar)\s+(?:la\s+)?numeracion(?:\s+automatica)?(?:\s+(?:del|en el|para el)\s+campo(?:\s+seleccionado)?)?", q):
        return _plan("enable_numbering")
    return None


def validate(studio, plan):
    action = plan["action"]
    if action == "add_rows":
        if studio.mode != "production":
            raise ValueError("Abrí Producción primero para agregar filas.")
        return None
    if studio.mode != "design" and not (action == "enable_numbering" and studio.mode == "production"):
        raise ValueError("Abrí Diseño primero para realizar esta acción.")
    if action == "add_shape":
        return None
    item = studio._find_item(studio.selectedId)
    if action == "fit_image" and not isinstance(item, ImageElement):
        if studio.project.image_path and not any(isinstance(e, ImageElement) for e in studio.project.elements):
            raise ValueError("La imagen de fondo ya ocupa todo el lienzo.")
        raise ValueError("Seleccioná una imagen insertada en el lienzo.")
    if item is None:
        raise ValueError("Seleccioná un elemento primero.")
    if item.locked and action != "unlock_item":
        raise ValueError("Desbloqueá el elemento antes de modificarlo.")
    if action == "fit_image" and item.rotation % 360 != 0:
        raise ValueError("Establecé la rotación de la imagen en 0° antes de ajustarla.")
    if action in ("bold", "italic", "enable_numbering") and not isinstance(item, TextField):
        raise ValueError("Seleccioná un campo de texto.")
    if action == "enable_numbering" and not item.is_variable():
        raise ValueError("Seleccioná un campo variable.")
    if action == "duplicate_item" and isinstance(item, TextField) and item.is_variable():
        if any(f.is_variable() and f.variable_key() == item.variable_key() + "_copia" for f in studio.project.fields):
            raise ValueError("Ya existe una copia con ese nombre; renombrala primero.")
    if action == "unlock_item" and not item.locked:
        raise ValueError("El elemento ya está desbloqueado.")
    return item


def execute(studio, plan, request):
    # Re-derive the command from the original request. Model output cannot
    # introduce new local-only actions or change their arguments.
    if editor_plan(request) != plan:
        raise ValueError("La acción requiere una solicitud explícita compatible.")
    item = validate(studio, plan)
    action, args = plan["action"], plan["args"]
    if action == "fit_image":
        item.x = item.y = 0
        item.width, item.height = studio.documentWidth, studio.documentHeight
        item.fit_mode = args["mode"]
        studio.projectChanged.emit()
        studio.selectionChanged.emit()
    elif action == "add_shape":
        studio.addShape(args["shape"])
    elif action == "duplicate_item":
        studio.duplicateSelected()
    elif action == "front_item":
        studio.bringSelectedToFront()
    elif action == "back_item":
        studio.sendSelectedToBack()
    elif action in ("lock_item", "unlock_item"):
        studio.toggleSelectedLock()
    elif action == "bold":
        studio.setSelectedBold(args["enabled"])
    elif action == "italic":
        studio.setSelectedItalic(args["enabled"])
    elif action == "rotate_item":
        studio.setSelectedRotation(args["degrees"])
    elif action == "opacity_item":
        studio.setSelectedOpacity(args["percent"] / 100)
    elif action == "add_rows":
        for _ in range(args["count"]):
            studio.addEmptyDataRow()
    elif action == "enable_numbering":
        studio.setVariableSource(item.id, "numbering")
    else:
        raise ValueError("Acción no permitida.")
