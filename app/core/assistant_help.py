"""Grounded PlantillaPro help and conservative, exact-name command routing."""
from __future__ import annotations

import re
import unicodedata

HELP = {
    "add_field": ("Campo variable: abrí Diseño y pulsá el icono {} de la barra izquierda. Seleccioná el campo y escribí su nombre en Propiedades > Nombre. En Producción podrás vincular una columna o numeración.", "variable"),
    "rename": ("Seleccioná el campo en el lienzo o en Capas. En el panel derecho, abrí Propiedades, editá Nombre y presioná Enter.", "name"),
    "font": ("Seleccioná un texto o campo variable. En Propiedades > Fuente elegí la tipografía; ajustá Tamaño, Color, Negrita o Cursiva.", "font"),
    "import": ("En Producción > Datos elegí el modo CSV (automático, con encabezados o sin encabezados) y pulsá el icono Importar CSV / Excel / TXT. Vinculá cada campo a su columna.", "import"),
    "rows": ("En Producción > Datos pulsá Agregar fila y escribí los valores en las celdas. Limpiar filas elimina los datos, no el diseño.", "addrow"),
    "numbering": ("En Producción, elegí Numeración automática en el campo variable. Ajustá Inicio, Incremento, Dígitos, Cantidad, Prefijo y Sufijo.", "numbering"),
    "pdf": ("En Producción revisá los datos y las columnas vinculadas. Pulsá Generar PDF y elegí dónde guardar el resultado.", "pdf"),
    "save": ("Usá el icono Guardar proyecto de la barra superior. Así conservás el diseño y podés volver a abrirlo más adelante.", "save"),
    "background": ("En Diseño usá Imagen de fondo en la barra izquierda, o Cambiar imagen de fondo en las propiedades del lienzo sin selección.", "background"),
    "capabilities": ("Puedo crear y renombrar campos, agregar texto fijo, cambiar tamaño y color de fuente, aplicar o quitar negrita y cursiva, centrar campos, ajustar imágenes al lienzo, insertar formas, duplicar elementos seleccionados, traerlos al frente o enviarlos al fondo, bloquearlos, desbloquearlos, girarlos y cambiar su opacidad. En Producción puedo agregar filas, activar la numeración y cargar una lista de nombres en el documento abierto, con numeración automática opcional. También puedo mostrar una vista previa y guiarte para importar Excel/CSV, guardar y generar PDF. Las acciones requieren confirmación. No borro archivos ni ejecuto programas externos.", ""),
    "fit_image": ("Seleccioná una imagen insertada en Diseño. Pedime «Ajustar la imagen al tamaño del lienzo» para conservar proporciones, «Rellenar el lienzo con la imagen» para recortar si hace falta, o «Estirar la imagen al lienzo» para ocuparlo deformando si es necesario. La imagen de fondo ya ocupa el lienzo.", ""),
    "overview": ("PlantillaPro tiene Diseño para armar la plantilla y Producción para completar campos variables con filas, archivos o numeración. Luego podés generar PDF o exportar imágenes.", ""),
}

APP_GUIDE = "\n".join(text for text, target in HELP.values())

def normalize(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))

def is_question(request: str) -> bool:
    q = normalize(request).strip()
    return "?" in q or q.startswith("¿") or bool(re.match(
        r"^(?:necesito\s+(?:instrucciones|ayuda|saber)|quiero\s+(?:saber|aprender)|como|donde|que|cual|cuando|por que|para que|explicame|explica|ensename|enseña|muestrame como|mostrame como|dime como|decime como|puedo|se puede|ayuda)\b", q))

def help_topic(request: str) -> str | None:
    q = normalize(request)
    if not is_question(request):
        return None
    if re.search(r"\b(?:que\s+(?:mas\s+)?(?:puedes|podes|puedo|sabes)\s+hacer|que\s+(?:funciones|acciones)\s+(?:tienes|tenes|soportas))\b", q):
        return "capabilities"
    if "imagen" in q and any(word in q for word in ("ajust", "adapt", "redimension", "estir", "rellen")) and any(word in q for word in ("lienzo", "documento", "pagina")):
        return "fit_image"
    if ("nombre" in q or "renombr" in q or "llamar" in q) and ("campo" in q or "texto" in q):
        return "rename"
    if "campo" in q and any(x in q for x in ("agreg", "crea", "anad", "insert", "nuevo", "variable")):
        return "add_field"
    if any(x in q for x in ("fuente", "tipografia", "letra", "cursiva", "negrita", "color")):
        return "font"
    if any(x in q for x in ("csv", "excel", "import", "txt")):
        return "import"
    if any(x in q for x in ("numeracion", "correlativ", "secuencial")):
        return "numbering"
    if any(x in q for x in ("fila", "datos manual", "escribir datos")):
        return "rows"
    if "pdf" in q or "exportar" in q:
        return "pdf" if "pdf" in q else None
    if "guard" in q and "proyecto" in q:
        return "save"
    if "fondo" in q:
        return "background"
    if any(x in q for x in ("funciona la aplicacion", "funciona plantillapro", "que puedo hacer", "para que sirve", "como funciona")):
        return "overview"
    return None

def named_command(request: str) -> tuple[str, str] | None:
    """Preserve literal user spelling; no guessing or question-to-action conversion."""
    if is_question(request):
        return None
    q = request.strip()
    patterns = (
        ("add_field", r"(?:agreg[aá]|añad[eí]|anad[eí]|cre[aá]|insert[aá])(?:me)?\s+(?:un\s+)?campo(?:\s+variable)?(?:\s+(?:con\s+)?(?:llamad[oa]|de nombre|con nombre|que se llame))?\s+(.+)"),
        ("rename_field", r"(?:renombr[aá]|cambi[aá](?:le)?\s+el\s+nombre\s+a)\s+(?:el\s+)?campo(?:\s+seleccionado)?\s+(?:a|como)\s+(.+)"),
    )
    for action, pattern in patterns:
        m = re.fullmatch(pattern, q, re.I)
        if not m:
            continue
        name = m.group(1).strip().strip("\"'“”").strip()
        if (not name or len(name) > 80 or any(ord(c) < 32 for c in name)
                or re.search(r"[;!?]|\s+y\s+(?:agreg|crea|cambi|elimin|pon|guard|export)", normalize(name))
                or normalize(name) in {"variable", "llamado", "llamada", "con nombre", "de nombre", "con llamado"}):
            return None
        return action, name
    return None

def exact_plan(request: str) -> dict | None:
    command = named_command(request)
    if command is None:
        return None
    action, name = command
    return {"action": action, "args": {"name": name},
            "message": ("Crear campo variable: " if action == "add_field" else "Renombrar campo: ") + name}
