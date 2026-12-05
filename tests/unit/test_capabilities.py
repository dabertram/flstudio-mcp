"""Unit tests for the capability-introspection report (pure)."""
from __future__ import annotations

import sys

import pytest

from fl_studio_mcp import capabilities

pytestmark = pytest.mark.unit


def test_report_shape():
    rep = capabilities.describe_capabilities()
    for key in ("platform", "transport", "midi_ports", "note_bridge",
                "automated", "manual_steps", "fl_api_limits"):
        assert key in rep
    assert isinstance(rep["automated"], list) and rep["automated"]
    assert isinstance(rep["manual_steps"], list) and rep["manual_steps"]


def test_platform_matches_host():
    rep = capabilities.describe_capabilities()
    expected = {"win32": "win32", "darwin": "darwin"}.get(sys.platform, "linux")
    assert rep["platform"] == expected


def test_transport_reflects_env(monkeypatch):
    monkeypatch.setenv("FLSTUDIO_MCP_TRANSPORT", "tcp")
    assert capabilities.describe_capabilities()["transport"] == "tcp"


def test_virtual_ports_note_toggles(monkeypatch):
    monkeypatch.setenv("FLSTUDIO_MCP_VIRTUAL_PORTS", "1")
    rep = capabilities.describe_capabilities()
    assert rep["midi_ports"]["virtual_ports_enabled"] is True

    monkeypatch.setenv("FLSTUDIO_MCP_VIRTUAL_PORTS", "0")
    rep = capabilities.describe_capabilities()
    assert rep["midi_ports"]["virtual_ports_enabled"] is False


def test_app_control_block():
    rep = capabilities.describe_capabilities()
    ac = rep["app_control"]
    assert ac["supported"] is (rep["platform"] in ("win32", "darwin"))


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS-specific note")
def test_darwin_mentions_accessibility(monkeypatch):
    monkeypatch.delenv("FLSTUDIO_MCP_TRIGGER_MODE", raising=False)
    rep = capabilities.describe_capabilities()
    assert any("Accessibility" in s for s in rep["manual_steps"])


def _darwin_report(monkeypatch, mode):
    from fl_studio_mcp import pyscript_trigger

    monkeypatch.setattr(pyscript_trigger, "platform_name", lambda: "darwin")
    monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_MODE", mode)
    monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", "cmd+alt+y")
    return capabilities.describe_capabilities()


def test_darwin_auto_mode_reports_full_automation(monkeypatch):
    bridge = _darwin_report(monkeypatch, "auto")["note_bridge"]
    assert bridge["trigger_mode"] == "auto"
    assert bridge["focus_automated"] is True
    assert bridge["hotkey_automated"] is True
    assert bridge["manual_apply_required"] is False
    assert "AppleScript" in bridge["focus_method"]


def test_darwin_hotkey_mode_reports_focus_prerequisite(monkeypatch):
    rep = _darwin_report(monkeypatch, "hotkey")
    bridge = rep["note_bridge"]
    assert bridge["trigger_mode"] == "hotkey"
    assert bridge["focus_automated"] is False
    assert bridge["hotkey_automated"] is True
    assert bridge["manual_apply_required"] is False
    assert "before each tool call" in bridge["focus_note"]
    assert any("before each note-write" in step for step in rep["manual_steps"])


def test_darwin_manual_mode_is_explicit_in_capabilities(monkeypatch):
    rep = _darwin_report(monkeypatch, "manual")
    bridge = rep["note_bridge"]
    assert bridge["trigger_mode"] == "manual"
    assert bridge["focus_automated"] is False
    assert bridge["hotkey_automated"] is False
    assert bridge["manual_apply_required"] is True
    assert "press command+alt+y" in bridge["focus_note"]
    assert any("press command+alt+y" in step for step in rep["manual_steps"])
    assert not any("Accessibility" in step for step in rep["manual_steps"])
    assert not any("piano-roll note writing" in item for item in rep["automated"])
