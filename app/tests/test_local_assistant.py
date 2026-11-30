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
