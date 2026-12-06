"""Local, literal certificate personalization workflow. No model or file access."""
from __future__ import annotations

import re
import unicodedata
import uuid

from app.core.assistant_help import is_question, normalize
from app.core.models import TextField
from app.core.production import source_columns

MAX_NAMES = 200
MAX_INPUT = 20000
ASK_NAMES = ("Pegá la lista de nombres, uno por línea o separados por punto y coma. "
             "Voy a preparar un campo Nombre y una fila por persona. "
             "Si es un solo nombre, escribí Nombre: seguido del nombre. "
             "No voy a cambiar el certificado hasta que confirmes.")


def split_request(request):
    """Return literal list payload (possibly empty) or None for an unrelated request."""
    header, sep, payload = request.partition("\n")
    if ":" in header:
        header, _, first = header.partition(":")
        payload = first + ("\n" + payload if sep else "")
    q = normalize(header).strip().rstrip(".!").strip()
    if is_question(header) or len(q) > 600:
        return None
    if re.search(r"\b(?:no|sin|borra\w*|elimin\w*|reemplaz\w*|sobrescrib\w*)\b", q):
        return None
    # A family of everyday phrasings, not a model-generated action.
    intent = re.search(r"\b(?:agreg\w*|anad\w*|pon\w*|poner|carg\w*|insert\w*|personaliz\w*|hac\w*|gener\w*|prepar\w*|cre\w*|us\w*)\b", q)
    document = re.search(r"\b(?:certificados?|diplomas?|constancias?|plantillas?)\b", q)
    people = re.search(r"\b(?:nombres?|personas?|alumnos?|estudiantes?|participantes?)\b", q)
    batch = re.search(r"\b(?:lista|listado|estos|estas|todos|todas|cada|nombres|personas|alumnos|estudiantes|participantes)\b", q)
    if not (intent and document and people and batch):
        return None
    # Do not silently ignore a separate instruction in the same header.
    if re.search(r"\by\s+(?:luego\s+)?(?:agreg\w*|cambi\w*|mov\w*|centr\w*|export\w*|imprim\w*|guard\w*)\b", q):
        return None
    return payload.strip()


def parse_names(payload):
    if len(payload) > MAX_INPUT:
        raise ValueError("La lista admite hasta 20.000 caracteres y 200 nombres por operación.")
    single = re.match(r"^\s*nombre\s*:\s*", payload, re.I)
    if single:
        payload = payload[single.end():]
    elif "\n" not in payload and ";" not in payload:
        raise ValueError("Pegá un nombre por línea o separalos con punto y coma. Para uno solo, usá Nombre: ...")
    values = [part.strip() for part in re.split(r"[\r\n;]+", payload) if part.strip()]
    if not 1 <= len(values) <= MAX_NAMES:
        raise ValueError("Pegá entre 1 y 200 nombres.")
    for value in values:
        if not 1 <= len(value) <= 120 or not any(c.isalpha() for c in value):
            raise ValueError("Hay un nombre vacío o demasiado largo.")
        if any(not (c.isalpha() or unicodedata.category(c).startswith("M") or c in " .'-’") for c in value):
            raise ValueError("La lista contiene caracteres no compatibles. Usá únicamente nombres, uno por línea.")
        if re.match(r"^(?:agrega|crea|borra|elimina|cambia|ajusta|exporta|imprime|guarda|ejecuta|quiero|cancelar)\b", normalize(value)):
            raise ValueError("La lista parece incluir una instrucción. Pegá solo los nombres.")
    return values


def _target(studio):
    if studio.mode == "welcome":
        raise ValueError("Abrí primero el certificado que querés personalizar.")
    project = studio.project
    matches = [f for f in project.fields if f.is_variable() and
               (normalize(f.name) == "nombre" or normalize(f.variable_key()) == "nombre")]
    if len(matches) > 1:
        raise ValueError("Hay varios campos Nombre. Dejá uno solo antes de cargar la lista.")
    field = matches[0] if matches else None
    if field and field.production_source != "column":
        raise ValueError("El campo Nombre usa numeración. Cambialo a datos de columna antes de cargar la lista.")
    column = (field.source_column or field.variable_key()) if field else "nombre"
    # A shared column could unintentionally alter a different field.
    if any(f is not field and f.is_variable() and f.production_source == "column"
           and (f.source_column or f.variable_key()) == column for f in project.fields):
        raise ValueError("Otra variable usa la misma columna. Revisá la vinculación en Producción.")
    # Never guess which name corresponds to a row that already has other data.
    if any(any(k != column and str(v).strip() for k, v in row.items()) for row in project.data):
        raise ValueError("Producción ya contiene otros datos. Para no mezclar personas con filas existentes, importá una tabla completa o usá un certificado sin esos datos.")
    return field, column


def prepare(studio, names):
    field, column = _target(studio)
    # Revalidate literal values even for callers outside the chat.
    checked = parse_names("\n".join(names) if len(names) > 1 else "Nombre: " + names[0]) if names else []
    if checked != names or not checked:
        raise ValueError("Lista de nombres inválida.")
    existing = studio.project.data
    return {"action": "certificate_names", "args": {
        "names": list(names), "field_id": field.id if field else "",
        "column": column, "existing_rows": len(existing),
    }, "message": ""}


def describe(plan):
    args = plan["args"]
    count = len(args["names"])
    field = "reutilizar el campo Nombre" if args["field_id"] else "crear el campo Nombre en el centro provisional del lienzo"
    return f"{field}; agregar {count} filas a Producción, conservando las {args['existing_rows']} existentes"


def execute(studio, plan):
    args = plan["args"]
    if prepare(studio, args["names"]) != plan:
        raise ValueError("El certificado o los datos cambiaron. Volvé a preparar la lista.")
    project = studio.project
    field, column = _target(studio)
    columns = list(dict.fromkeys(source_columns(project.data) + studio._mapped_columns() + [column]))
    new_rows = [{**{key: "" for key in columns}, column: name} for name in args["names"]]
    created = field is None
    if created:
        w, h = studio.documentWidth, studio.documentHeight
        width, height = max(1, min(w, round(w * .75))), max(1, min(h, 180))
        field = TextField(id=str(uuid.uuid4()), name="Nombre", template="{{nombre}}",
                          x=(w-width)//2, y=(h-height)//2, width=width, height=height,
                          z_index=studio._next_z(), text_mode="variable",
                          variable_name="nombre", source_column=column)
        project.fields.append(field)
    # Prepare everything before emitting signals. Existing rows and field geometry
    # stay unchanged; no filesystem operation or export is performed.
    project.data.extend(new_rows)
    studio.projectChanged.emit()
    studio.dataValuesChanged.emit()
    studio.setMode("design")
    studio.selectItem(field.id)
    return created
