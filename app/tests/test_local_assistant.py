import json
from threading import Event

import pytest

from app.core.local_assistant import build_prompt, parse_plan, run_local


def plan(action="add_field", args=None):
    return json.dumps({"action": action, "args": {"name": "Alumno"} if args is None else args, "message": "Propuesta"})


def test_valid_plan():
    assert parse_plan(plan())["args"]["name"] == "Alumno"
    assert parse_plan(plan("preview", {}))["action"] == "preview"


@pytest.mark.parametrize("raw", [
    plan("delete", {}), plan("shell", {"cmd": "anything"}),
    plan("preview", {"file": "anything"}), plan("set_font_size", {"size": True}),
    plan("set_font_size", {"size": 301}), plan("set_color", {"color": "red"}),
    plan("add_field", {"name": ""}), plan() + plan(),
    '{"action":"preview","action":"add_field","args":{},"message":""}',
])
def test_invalid_plan(raw):
    with pytest.raises(ValueError):
        parse_plan(raw)


def test_context_prompt():
    prompt = build_prompt("Agrega un campo", {"field_count": 0})
    assert prompt.endswith("<|eot_id|>Assistant: ")
    assert "Agrega un campo" in prompt


def test_missing_runtime():
    with pytest.raises(ValueError):
        run_local("nonexistent", "nonexistent.gguf", "test", 2, Event())


@pytest.fixture
def editor():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.qml.modern_bridge import ModernStudioBridge
    from app.qml.local_assistant_bridge import LocalAssistant
    app = QApplication.instance() or QApplication([])
    studio = ModernStudioBridge()
    studio.newA4()
    assistant = LocalAssistant(studio)
    yield studio, assistant
    assistant.shutdown()


def propose(assistant, action, args):
    assistant._request_revision = assistant._revision
    assistant._complete(parse_plan(plan(action, args)), "", 0.5)


def test_apply_creates_real_field(editor):
    studio, assistant = editor
    propose(assistant, "add_field", {"name": "Nombre del alumno"})
    assert assistant.canApply
    assert not studio.project.fields
    assistant.apply()
    field = studio.project.fields[0]
    assert field.name == "Nombre del alumno"
    assert field.template == "{{nombre_del_alumno}}"
    assert field.source_column == "nombre_del_alumno"
    assert not assistant.canApply


def test_stale_proposal_is_not_applied(editor):
    studio, assistant = editor
    propose(assistant, "add_field", {"name": "Alumno"})
    studio.addStaticText()
    assert not assistant.canApply
    assistant.apply()
    assert len(studio.project.fields) == 1
    assert not studio.project.fields[0].is_variable()


def test_locked_field_stays_unchanged(editor):
    studio, assistant = editor
    studio.addVariableText()
    field = studio.project.fields[0]
    field.locked = True
    size = field.style.font_size
    propose(assistant, "set_font_size", {"size": 48})
    assistant.apply()
    assert field.style.font_size == size


def test_preview_uses_real_document(editor):
    studio, assistant = editor
    studio.addStaticText()
    propose(assistant, "preview", {})
    assistant.apply()
    assert assistant._preview is not None
    assistant._preview.close()


def test_production_navigation(editor):
    studio, assistant = editor
    propose(assistant, "production", {})
    assistant.apply()
    assert studio.mode == "production"
