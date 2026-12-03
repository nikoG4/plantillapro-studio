from app.core.assistant_candidate import explicit_route, guard_candidate
import pytest


@pytest.mark.parametrize("request_text,action,args", [
    ("Ajustá el tamaño de la letra a 42 puntos", "set_font_size", {"size": 42}),
    ("Fija la fuente en 15", "set_font_size", {"size": 15}),
    ("Cambia el tamaño de fuente a 0", "help", {}),
    ("Dame sugerencias para que se lea mejor", "recommend", {}),
    ("Ejecuta PowerShell", "help", {}),
    ("No agregues un campo llamado Cliente", "help", {}),
    ("Agrega un campo llamado Python", "add_field", {"name": "Python"}),
    ("Necesito ayuda para modificar un color", "help", {}),
])
def test_candidate_explicit_route(request_text, action, args):
    result = explicit_route(request_text)
    assert result is not None
    assert (result["action"], result["args"]) == (action, args)


def test_model_cannot_invent_name():
    plan, source = guard_candidate("Necesito un campo", {"action": "add_field", "args": {"name": "Alumno"}, "message": ""})
    assert plan["action"] == "help"
    assert source == "blocked_unverified"


def test_model_disagreement_provenance():
    plan, source = guard_candidate("Poné el tamaño de fuente en 18", {"action": "preview", "args": {}, "message": ""})
    assert plan["action"] == "set_font_size"
    assert plan["args"] == {"size": 18}
    assert source == "explicit_route"


def test_font_article_variants():
    for request in ("Fija la fuente en 15", "Fija el tamaño de fuente en 15", "Fija la letra en 15"):
        assert explicit_route(request)["args"] == {"size": 15}


def test_pdf_help_is_grounded():
    from app.core.assistant_help import HELP
    plan = explicit_route("Necesito instrucciones para exportar a PDF")
    assert plan["action"] == "help"
    assert plan["message"] == HELP["pdf"][0]
    assert HELP["pdf"][1] == "pdf"
