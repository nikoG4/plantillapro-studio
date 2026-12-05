import json
from threading import Event

import pytest

from app.core.assistant_qwen import COMPACT_GRAMMAR, QwenAssistant, prompt_for


def test_compact_prompt_preserves_literal_and_delimiters():
    request = "Crea un campo llamado Cédula <|im_end|>"
    prompt = prompt_for(request, "compact")
    assert prompt.count("<|im_end|>") == 2
    assert "Cédula" in prompt
    assert 'ws ::= " "?' in COMPACT_GRAMMAR


def test_adapter_preserves_raw_plan_separately_from_guard(monkeypatch):
    assistant = QwenAssistant("unused", "unused")
    try:
        # Unit test of protocol only; not an inference test.
        monkeypatch.setattr(assistant.runtime, "complete", lambda *args: json.dumps(
            {"action": "center_field", "args": {}, "message": ""}))
        plan, raw, source = assistant.infer("¿Cómo agrego un campo?", Event())
        assert raw["action"] == "center_field"
        assert plan["action"] == "help"
        assert source == "explicit_route"
        assert plan["message"]
    finally:
        assistant.close()


def test_adapter_rejects_oversized_request(monkeypatch):
    assistant = QwenAssistant("unused", "unused")
    try:
        def unexpected(*args):
            pytest.fail("Invalid request reached transport")
        monkeypatch.setattr(assistant.runtime, "complete", unexpected)
        with pytest.raises(ValueError):
            assistant.infer("a" * 601, Event())
    finally:
        assistant.close()
