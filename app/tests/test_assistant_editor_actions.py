import pytest

from app.core.assistant_editor_actions import editor_plan
from app.core.assistant_candidate import guard_candidate
from app.core.assistant_help import HELP, help_topic


@pytest.mark.parametrize("request_text, action, args", [
    ("ajustar la imagen al tamaño del lienzo", "fit_image", {"mode": "contain"}),
    ("Rellenar el lienzo con la imagen", "fit_image", {"mode": "cover"}),
    ("Estirar la imagen al lienzo", "fit_image", {"mode": "stretch"}),
    ("Agregá un círculo", "add_shape", {"shape": "circle"}),
    ("Inserta un rectángulo redondeado", "add_shape", {"shape": "rounded_rectangle"}),
    ("Duplica el elemento seleccionado", "duplicate_item", {}),
    ("Trae el elemento al frente", "front_item", {}),
    ("Envía el elemento al fondo", "back_item", {}),
    ("Bloquea el elemento", "lock_item", {}),
    ("Desbloquea el elemento", "unlock_item", {}),
    ("Poné negrita", "bold", {"enabled": True}),
    ("Quita cursiva", "italic", {"enabled": False}),
    ("Gira el elemento a 90 grados", "rotate_item", {"degrees": 90}),
    ("Ajusta la opacidad al 40%", "opacity_item", {"percent": 40}),
    ("Agrega 5 filas vacías", "add_rows", {"count": 5}),
    ("Activa numeración automática", "enable_numbering", {}),
])
def test_explicit_editor_actions(request_text, action, args):
    assert editor_plan(request_text) == {"action": action, "args": args, "message": ""}


@pytest.mark.parametrize("request_text", [
    "¿Cómo ajusto una imagen al lienzo?", "No ajustes la imagen al lienzo",
    "Ajustar la imagen al lienzo y borrar el proyecto", "Gira el elemento a 999 grados",
    "Ajusta la opacidad al 200%", "Agrega 999 filas", "Borra todos los elementos",
])
def test_unsupported_or_ambiguous_editor_requests(request_text):
    assert editor_plan(request_text) is None


@pytest.mark.parametrize("action", ["preview", "production", "center_field"])
def test_unrelated_model_proposal_is_blocked(action):
    plan, source = guard_candidate("ajustar la imagen al tamaño del lienzo",
                                    {"action": action, "args": {}, "message": ""})
    assert plan["action"] == "help"
    assert source == "blocked_unverified"


def test_capability_question_is_grounded():
    assert help_topic("Que mas puedes hacer?") == "capabilities"
    assert "ajustar imágenes" in HELP["capabilities"][0]
