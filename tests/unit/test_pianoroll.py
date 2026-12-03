"""Tests for generated-script trigger outcomes returned by the note bridge."""
from __future__ import annotations

import pytest

from fl_studio_mcp import pianoroll, pyscript_trigger

pytestmark = pytest.mark.unit


def _apply_with_trigger(monkeypatch, trigger_result):
    monkeypatch.setattr(pianoroll, "write_apply_script", lambda notes, mode: "/tmp/MCP_Apply.pyscript")
    monkeypatch.setattr(pyscript_trigger, "trigger_run_last_script", lambda: trigger_result)
    return pianoroll.apply_notes([{"pitch": 60}])


def test_failed_hotkey_is_not_reported_as_triggered(monkeypatch):
    result = _apply_with_trigger(monkeypatch, {
        "platform": "darwin",
        "mode": "hotkey",
        "focused": False,
        "hotkey": "cmd+alt+y",
        "sent_hotkey": False,
        "manual_required": True,
        "note": "permission denied",
    })
    assert result["ok"] is True
    assert result["triggered"] is False
    assert result["manual_required"] is True
    assert result["shortcut"] == "cmd+alt+y"
    assert result["trigger_note"] == "permission denied"
    assert "press cmd+alt+y" in result["hint"]


def test_manual_mode_returns_explicit_apply_instruction(monkeypatch):
    result = _apply_with_trigger(monkeypatch, {
        "platform": "darwin",
        "mode": "manual",
        "focused": False,
        "hotkey": "cmd+alt+y",
        "sent_hotkey": False,
        "manual_required": True,
        "note": "manual apply selected",
    })
    assert result["trigger_mode"] == "manual"
    assert result["triggered"] is False
    assert result["manual_required"] is True
    assert "cmd+alt+y" in result["hint"]


def test_successful_auto_trigger_preserves_result(monkeypatch):
    result = _apply_with_trigger(monkeypatch, {
        "platform": "darwin",
        "mode": "auto",
        "focused": True,
        "hotkey": "cmd+alt+y",
        "sent_hotkey": True,
        "manual_required": False,
        "note": None,
    })
    assert result["triggered"] is True
    assert result["focused"] is True
    assert result["manual_required"] is False
    assert "hint" not in result


def test_trigger_exception_requires_manual_apply(monkeypatch):
    monkeypatch.setattr(pianoroll, "write_apply_script", lambda notes, mode: "/tmp/MCP_Apply.pyscript")

    def fail():
        raise RuntimeError("backend unavailable")

    monkeypatch.setattr(pyscript_trigger, "trigger_run_last_script", fail)
    result = pianoroll.apply_notes([{"pitch": 60}])
    assert result["triggered"] is False
    assert result["manual_required"] is True
    assert result["error"] == "RuntimeError: backend unavailable"
    assert "Click the FL Piano roll" in result["hint"]
