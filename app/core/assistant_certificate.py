"""Local, literal certificate personalization workflow. No model or file access."""
from __future__ import annotations

import re
import unicodedata
import uuid

from app.core.assistant_help import is_question, named_command, normalize
from app.core.models import TextField
from app.core.production import source_columns

MAX_NAMES = 200
MAX_INPUT = 20000
ASK_NAMES = ("Pegá la lista de nombres, uno por línea o separados por punto y coma. "
             "Voy a preparar un campo Nombre y una fila por persona. "
             "Si es un solo nombre, escribí Nombre: seguido del nombre. "
             "No voy a cambiar el certificado hasta que confirmes.")


def parse_request(request):
    """Identify the requested batch operations; preserve literal data separately."""
    header, sep, payload = request.partition("\n")
    if ":" in header:
        header, _, first = header.partition(":")
        payload = first + ("\n" + payload if sep else "")
    q = normalize(header).strip().rstrip(".!").strip()
    if is_question(header) or named_command(header) or len(q) > 600:
        return None
    if re.search(r"\b(?:no|sin|borra\w*|elimin\w*|reemplaz\w*|sobrescrib\w*)\b", q):
        return None
    # A family of everyday phrasings, not a model-generated action.
    intent = re.search(r"\b(?:agreg\w*|anad\w*|pon\w*|poner|carg\w*|insert\w*|personaliz\w*|hac\w*|gener\w*|prepar\w*|cre\w*|us\w*)\b", q)
    document = re.search(r"\b(?:certificados?|diplomas?|constancias?|plantillas?)\b", q)
    people = re.search(r"\b(?:nombres?|personas?|alumnos?|estudiantes?|participantes?)\b", q)
    batch = re.search(r"\b(?:lista|listado|estos|estas|todos|todas|cada|nombres|personas|alumnos|estudiantes|participantes)\b", q)
    explicit_list = re.search(r"\b(?:lista|listado)\s+(?:de\s+)?(?:nombres|personas|alumnos|estudiantes|participantes)\b", q)
    if not (intent and people and batch and (document or explicit_list)):
        return None
    numbering = bool(re.search(r"\bnumeracion(?:\s+(?:automatica|correlativa|secuencial))?\b|\bnumer(?:ar|ados|adas)\b|\bnumeros\s+correlativos\b", q))
    settings = {}
    if numbering:
        # Consume only explicit, bounded parameters. Never guess a stray number.
        remaining = q
        for key, pattern, low, high in (
            ("number_start", r"\b(?:desde|inicio(?:\s+en)?|empieza(?:\s+en)?|comienza(?:\s+en)?|inicia(?:\s+en)?)\s+(-?\d{1,9})\b", 0, 999999999),
            ("number_step", r"\b(?:incremento(?:\s+de)?|paso(?:\s+de)?|de)\s+(\d{1,9})(?:\s+en\s+\1)?\b", 1, 999999999),
            ("number_digits", r"\b(?:con\s+)?(\d{1,2})\s+digitos\b", 1, 12),
        ):
            matches = list(re.finditer(pattern, remaining))
            if len(matches) > 1 or (matches and not low <= int(matches[0][1]) <= high):
                return {"payload": payload.strip(), "numbering": True, "unsupported_settings": True}
            if matches:
                settings[key] = int(matches[0][1])
                remaining = re.sub(pattern, "", remaining)
        if re.search(r"\d|\b(?:prefijo|sufijo|digitos|incremento|desde|empieza|comienza|inicia|inicio|paso)\b", remaining):
            return {"payload": payload.strip(), "numbering": True, "unsupported_settings": True}
    # Do not silently ignore a separate instruction in the same header.
    rest = re.sub(r"\by\s+(?:tambien\s+)?(?:agreg\w*\s+|activ\w*\s+|pon\w*\s+)?(?:la\s+)?numeracion(?:\s+(?:automatica|correlativa|secuencial))?\b", "", q)
    if re.search(r"\by\s+(?:luego\s+)?(?:agreg\w*|cambi\w*|mov\w*|centr\w*|export\w*|imprim\w*|guard\w*|borr\w*|elimin\w*)\b", rest):
        return None
    result = {"payload": payload.strip(), "numbering": numbering, "unsupported_settings": False}
    if settings:
        result["settings"] = settings
    return result


def split_request(request):
    """Compatibility wrapper for the original names-only parser."""
    parsed = parse_request(request)
    return parsed["payload"] if parsed is not None else None


def ask_names(numbering=False):
    if numbering:
        return ("Pegá la lista de nombres, uno por línea o separados por punto y coma. "
                "Voy a preparar Nombre y Número, con una fila y un número por persona. "
                "Si no existe una numeración, empezaré en 1 y avanzaré de uno en uno. "
                "Si ya existe una numeración compatible, conservaré su configuración. "
                "No modificaré el documento hasta que confirmes.")
    return ASK_NAMES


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


def _number_target(studio):
    variables = [f for f in studio.project.fields if f.is_variable()]
    matches = [f for f in variables if normalize(f.name) == "numero" or normalize(f.variable_key()) == "numero"]
    numbered = [f for f in variables if f.production_source == "numbering"]
    if len(matches) > 1 or len(numbered) > 1:
        raise ValueError("Hay varias numeraciones o campos Número. Revisá cuál querés utilizar.")
    field = matches[0] if matches else (numbered[0] if numbered else None)
    if field and (field.production_source != "numbering" or field.locked):
        raise ValueError("El campo Número existente no es una numeración editable. Revisalo en Producción; no cambiaré su configuración.")
    if field and numbered and field is not numbered[0]:
        raise ValueError("Hay otra numeración en el documento. Revisá cuál querés utilizar.")
    key = field.variable_key() if field else "numero"
    if any(f is not field and (normalize(f.variable_key()) == normalize(key) or
           (f.production_source == "column" and normalize(f.source_column or f.variable_key()) == normalize(key)))
           for f in variables):
        raise ValueError("Otra variable utiliza la columna de numeración. Revisá las vinculaciones.")
    if any(str(row.get(key, "")).strip() for row in studio.project.data):
        raise ValueError("Ya existen números cargados en los datos. No los reemplazaré por una numeración automática.")
    if field and (field.number_step == 0 or field.number_count <= 0):
        raise ValueError("La numeración existente necesita un incremento distinto de cero y una cantidad válida.")
    return field


def prepare(studio, names, numbering=False, settings=None):
    field, column = _target(studio)
    number = _number_target(studio) if numbering else None
    settings = dict(settings or {})
    bounds = {"number_start": (0, 999999999), "number_step": (1, 999999999), "number_digits": (1, 12)}
    if settings and not numbering:
        raise ValueError("La configuración requiere numeración automática.")
    for key, value in settings.items():
        if key not in bounds or type(value) is not int or not bounds[key][0] <= value <= bounds[key][1]:
            raise ValueError("Configuración de numeración inválida.")
    if number and any(getattr(number, key) != value for key, value in settings.items()):
        raise ValueError("La numeración existente tiene otra configuración. Cambiala en Producción antes de agregar nombres.")
    # Revalidate literal values even for callers outside the chat.
    checked = parse_names("\n".join(names) if len(names) > 1 else "Nombre: " + names[0]) if names else []
    if checked != names or not checked:
        raise ValueError("Lista de nombres inválida.")
    existing = studio.project.data
    return {"action": "certificate_names", "args": {
        "names": list(names), "field_id": field.id if field else "",
        "column": column, "existing_rows": len(existing),
        "numbering": bool(numbering), "number_id": number.id if number else "",
        "settings": settings,
        "number_start": settings.get("number_start", number.number_start if number else 1),
        "number_step": settings.get("number_step", number.number_step if number else 1),
        "number_digits": settings.get("number_digits", number.number_digits if number else 0),
        "number_prefix": number.number_prefix if number else "",
        "number_suffix": number.number_suffix if number else "",
    }, "message": ""}


def describe(plan):
    args = plan["args"]
    count = len(args["names"])
    field = "reutilizar el campo Nombre" if args["field_id"] else "crear el campo Nombre en el centro provisional del lienzo"
    description = f"{field}; agregar {count} filas a Producción, conservando las {args['existing_rows']} existentes"
    if args["numbering"]:
        first = str(args["number_start"] + args["existing_rows"] * args["number_step"]).zfill(args["number_digits"])
        last = str(args["number_start"] + (args["existing_rows"] + count - 1) * args["number_step"]).zfill(args["number_digits"])
        first = args["number_prefix"] + first + args["number_suffix"]
        last = args["number_prefix"] + last + args["number_suffix"]
        description += ("; reutilizar la numeración existente" if args["number_id"] else "; crear Número con numeración automática")
        description += f" ({first} a {last} para las nuevas filas)"
    return description


def execute(studio, plan):
    args = plan["args"]
    if prepare(studio, args["names"], args["numbering"], args["settings"]) != plan:
        raise ValueError("El certificado o los datos cambiaron. Volvé a preparar la lista.")
    project = studio.project
    field, column = _target(studio)
    number = _number_target(studio) if args["numbering"] else None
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
    new_number = None
    if args["numbering"] and number is None:
        w, h = studio.documentWidth, studio.documentHeight
        width = max(1, min(w, round(w * .30)))
        height = max(1, min(h, 120))
        # Provisional position below Name when possible; no visual inference.
        y = field.y + field.height + 12
        if y + height > h:
            y = max(0, field.y - height - 12)
        new_number = TextField(id=str(uuid.uuid4()), name="Número", template="{{numero}}",
                               x=(w-width)//2, y=y, width=width, height=height,
                               z_index=studio._next_z() + int(created), text_mode="variable",
                               variable_name="numero", production_source="numbering",
                               number_start=args["number_start"], number_step=args["number_step"],
                               number_digits=args["number_digits"],
                               number_count=len(project.data) + len(new_rows))
    if created:
        project.fields.append(field)
    if new_number is not None:
        project.fields.append(new_number)
    # Prepare everything before emitting signals. Existing rows and field geometry
    # stay unchanged; no filesystem operation or export is performed.
    project.data.extend(new_rows)
    studio.projectChanged.emit()
    studio.dataValuesChanged.emit()
    studio.setMode("design")
    studio.selectItem(field.id)
    return created
