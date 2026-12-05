"""Unit tests for the cross-platform trigger dispatcher.

The critical regression these guard against: importing ``pyscript_trigger`` (and,
on the host platform, its backend) must NOT crash on macOS/Linux -- the old
module executed ``ctypes.windll`` at import time.
"""
from __future__ import annotations

import sys

import pytest

from fl_studio_mcp import pyscript_trigger as pt

pytestmark = pytest.mark.unit


class _FakePyAutoGUI:
    def __init__(self, error=None):
        self.FAILSAFE = True
        self.error = error
        self.hotkeys = []

    def hotkey(self, *keys):
        self.hotkeys.append(keys)
        if self.error:
            raise self.error


def test_import_does_not_crash():
    # Reaching here means the module imported cleanly on this platform.
    assert hasattr(pt, "trigger_run_last_script")


def test_platform_name_matches_host():
    expected = {"win32": "win32", "darwin": "darwin"}.get(sys.platform, "linux")
    assert pt.platform_name() == expected


class TestHotkey:
    @pytest.mark.parametrize("plat", ["win32", "linux"])
    def test_default(self, monkeypatch, plat):
        monkeypatch.setattr(pt, "platform_name", lambda: plat)
        monkeypatch.delenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", raising=False)
        assert pt._hotkey() == ("ctrl", "alt", "y")

    def test_default_darwin_is_cmd_opt_y(self, monkeypatch):
        monkeypatch.setattr(pt, "platform_name", lambda: "darwin")
        monkeypatch.delenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", raising=False)
        assert pt._hotkey() == ("command", "alt", "y")

    def test_env_override(self, monkeypatch):
        monkeypatch.setattr(pt, "platform_name", lambda: "linux")
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", "cmd+alt+y")
        assert pt._hotkey() == ("cmd", "alt", "y")

    def test_env_override_darwin_normalises_aliases(self, monkeypatch):
        monkeypatch.setattr(pt, "platform_name", lambda: "darwin")
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", "cmd+opt+y")
        assert pt._hotkey() == ("command", "option", "y")

    def test_env_override_with_spaces(self, monkeypatch):
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", " ctrl + shift + r ")
        assert pt._hotkey() == ("ctrl", "shift", "r")


class TestTriggerMode:
    def test_default(self, monkeypatch):
        monkeypatch.delenv("FLSTUDIO_MCP_TRIGGER_MODE", raising=False)
        assert pt.trigger_mode() == "auto"

    @pytest.mark.parametrize("value", ["hotkey", "hotkey-only", "HOTKEY_ONLY"])
    def test_hotkey_aliases(self, monkeypatch, value):
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_MODE", value)
        assert pt.trigger_mode() == "hotkey"

    def test_unknown_falls_back_to_auto(self, monkeypatch):
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_MODE", "invalid")
        assert pt.trigger_mode() == "auto"

    def test_manual_sends_no_automation(self, monkeypatch):
        monkeypatch.setattr(pt, "platform_name", lambda: "darwin")
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_MODE", "manual")
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", "cmd+alt+y")
        result = pt.trigger_run_last_script()
        assert result["sent_hotkey"] is False
        assert result["manual_required"] is True
        assert result["focused"] is False
        assert result["hotkey"] == "command+alt+y"
        assert "press command+alt+y" in result["note"]

    def test_windows_backend_contract_is_unchanged(self, monkeypatch):
        calls = []

        class Backend:
            @staticmethod
            def trigger(hotkey, settle):
                calls.append((hotkey, settle))
                return {"platform": "win32", "fl_found": True, "focused": True}

        monkeypatch.setattr(pt, "platform_name", lambda: "win32")
        monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_MODE", "manual")
        monkeypatch.setitem(sys.modules, "fl_studio_mcp._trigger_win32", Backend)
        result = pt.trigger_run_last_script(settle=0.2)
        assert calls == [(("ctrl", "alt", "y"), 0.2)]
        assert result["mode"] == "auto"
        assert result["sent_hotkey"] is True
        assert result["manual_required"] is False


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS-only backend")
def test_darwin_find_fl_app_env_override(monkeypatch, tmp_path):
    from fl_studio_mcp import _trigger_darwin as td

    fake = tmp_path / "FL Studio 9999.app"
    fake.mkdir()
    monkeypatch.setenv("FLSTUDIO_MCP_APP", str(fake))
    assert td.find_fl_app() == str(fake)


class TestDarwinTrigger:
    @pytest.fixture(autouse=True)
    def _trusted(self, monkeypatch):
        # Default: Accessibility granted, independent of the host running the tests.
        from fl_studio_mcp import _trigger_darwin as td

        monkeypatch.setattr(td, "accessibility_trusted", lambda: True)

    def test_activation_uses_applescript(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        calls = []

        def run(command, **kwargs):
            calls.append((command, kwargs))

        monkeypatch.setattr(td.subprocess, "run", run)
        assert td._activate("/Applications/FL Studio 2025.app") is True
        assert calls[0][0] == [
            "osascript", "-e", 'tell application "FL Studio 2025" to activate'
        ]
        assert calls[0][1]["check"] is True

    def test_auto_activates_then_sends_hotkey(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        fake = _FakePyAutoGUI()
        monkeypatch.setitem(sys.modules, "pyautogui", fake)
        monkeypatch.setattr(td, "find_fl_app", lambda: "/Applications/FL Studio 2025.app")
        monkeypatch.setattr(td, "_activate", lambda app: True)
        monkeypatch.setattr(td.time, "sleep", lambda seconds: None)
        result = td.trigger(hotkey=("cmd", "alt", "y"), mode="auto")
        assert fake.hotkeys == [("cmd", "alt", "y")]
        assert result["focused"] is True
        assert result["sent_hotkey"] is True
        assert result["manual_required"] is False
        assert result["hotkey"] == "cmd+alt+y"

    def test_activation_failure_requires_manual_apply(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        fake = _FakePyAutoGUI()
        monkeypatch.setitem(sys.modules, "pyautogui", fake)
        monkeypatch.setattr(td, "find_fl_app", lambda: "/Applications/FL Studio 2025.app")
        monkeypatch.setattr(td, "_activate", lambda app: False)
        result = td.trigger(settle=0)
        assert fake.hotkeys == []
        assert result["sent_hotkey"] is False
        assert result["manual_required"] is True
        assert "Could not activate" in result["note"]

    def test_missing_app_requires_manual_apply(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        fake = _FakePyAutoGUI()
        monkeypatch.setitem(sys.modules, "pyautogui", fake)
        monkeypatch.setattr(td, "find_fl_app", lambda: None)
        result = td.trigger(settle=0)
        assert fake.hotkeys == []
        assert result["fl_found"] is False
        assert result["sent_hotkey"] is False
        assert result["manual_required"] is True

    def test_hotkey_only_skips_app_discovery_and_activation(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        fake = _FakePyAutoGUI()
        monkeypatch.setitem(sys.modules, "pyautogui", fake)
        monkeypatch.setattr(td.time, "sleep", lambda seconds: None)

        def unexpected_lookup():
            raise AssertionError("hotkey-only mode must not discover or activate FL")

        monkeypatch.setattr(td, "find_fl_app", unexpected_lookup)
        result = td.trigger(hotkey=("ctrl", "alt", "y"), mode="hotkey")
        assert fake.hotkeys == [("ctrl", "alt", "y")]
        assert result["fl_found"] is None
        assert result["focused"] is False
        assert result["sent_hotkey"] is True
        assert result["manual_required"] is False
        assert "must be focused before" in result["note"]

    def test_hotkey_failure_is_not_reported_as_sent(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        fake = _FakePyAutoGUI(RuntimeError("permission denied"))
        monkeypatch.setitem(sys.modules, "pyautogui", fake)
        monkeypatch.setattr(td.time, "sleep", lambda seconds: None)
        result = td.trigger(hotkey=("cmd", "alt", "y"), mode="hotkey")
        assert result["sent_hotkey"] is False
        assert result["manual_required"] is True
        assert "permission denied" in result["note"]
        assert "cmd+alt+y" in result["note"]

    def test_untrusted_sends_nothing_and_requires_manual(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        fake = _FakePyAutoGUI()
        monkeypatch.setitem(sys.modules, "pyautogui", fake)
        monkeypatch.setattr(td, "accessibility_trusted", lambda: False)

        def unexpected(*args, **kwargs):
            raise AssertionError("no activation without Accessibility")

        monkeypatch.setattr(td, "find_fl_app", lambda: "/Applications/FL Studio 2025.app")
        monkeypatch.setattr(td, "_activate", unexpected)
        for mode in ("auto", "hotkey"):
            result = td.trigger(hotkey=("command", "alt", "y"), settle=0, mode=mode)
            assert result["accessibility"] is False
            assert result["sent_hotkey"] is False
            assert result["manual_required"] is True
            assert "Accessibility" in result["note"]
            assert "command+alt+y" in result["note"]
        assert fake.hotkeys == []

    def test_unknown_trust_falls_back_to_sending(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        fake = _FakePyAutoGUI()
        monkeypatch.setitem(sys.modules, "pyautogui", fake)
        monkeypatch.setattr(td, "accessibility_trusted", lambda: None)
        monkeypatch.setattr(td.time, "sleep", lambda seconds: None)
        result = td.trigger(mode="hotkey")
        assert fake.hotkeys == [("command", "alt", "y")]
        assert result["accessibility"] is None
        assert result["sent_hotkey"] is True

    def test_accessibility_trusted_never_raises(self, monkeypatch):
        from fl_studio_mcp import _trigger_darwin as td

        monkeypatch.undo()  # drop the autouse stub; exercise the real check
        def boom(path):
            raise OSError("no framework")

        monkeypatch.setattr(td.ctypes.cdll, "LoadLibrary", boom)
        assert td.accessibility_trusted() is None


def test_pianoroll_untrusted_reports_manual(monkeypatch, tmp_path):
    """End-to-end through apply_notes: revoked Accessibility -> triggered=False."""
    from fl_studio_mcp import _trigger_darwin as td
    from fl_studio_mcp import pianoroll

    monkeypatch.setattr(pt, "platform_name", lambda: "darwin")
    monkeypatch.setenv("FLSTUDIO_MCP_TRIGGER_MODE", "auto")
    monkeypatch.delenv("FLSTUDIO_MCP_TRIGGER_HOTKEY", raising=False)
    monkeypatch.setattr(td, "accessibility_trusted", lambda: False)
    monkeypatch.setattr(pianoroll, "write_apply_script", lambda notes, mode: str(tmp_path / "x"))
    result = pianoroll.apply_notes([{"pitch": 60}])
    assert result["triggered"] is False
    assert result["manual_required"] is True
    assert result["shortcut"] == "command+alt+y"
    assert "command+alt+y" in result["hint"]
