"""Trigger FL's "Run last script again" hotkey -- cross-platform dispatcher.

FL re-reads the piano-roll .pyscript on this hotkey, so paired with pyscript_gen
this applies fresh notes with no manual click. The platform-specific mechanics
(window focus + key send) live in the ``_trigger_{win32,darwin,linux}`` modules;
this module picks the right one AT CALL TIME so merely importing it never touches
a foreign platform's APIs (notably ``ctypes.windll`` on macOS/Linux).

The hotkey defaults to Ctrl+Alt+Y (Windows/Linux) or Cmd+Opt+Y (macOS, where FL
maps its Ctrl shortcuts to Cmd) and can be overridden with
``FLSTUDIO_MCP_TRIGGER_HOTKEY`` (e.g. "ctrl+alt+y" or "cmd+alt+y"). On macOS the
aliases ``cmd``/``opt`` are normalised to pyautogui's ``command``/``option``.
"""

from __future__ import annotations

import os
import sys

DEFAULT_HOTKEY = ("ctrl", "alt", "y")
DEFAULT_HOTKEY_DARWIN = ("command", "alt", "y")
_TRIGGER_MODES = {"auto", "hotkey", "manual"}
# pyautogui's macOS key table knows "command"/"option" but not "cmd"/"opt".
_DARWIN_KEY_ALIASES = {"cmd": "command", "opt": "option"}


def _hotkey() -> tuple[str, ...]:
    darwin = platform_name() == "darwin"
    env = os.environ.get("FLSTUDIO_MCP_TRIGGER_HOTKEY")
    if env:
        keys = tuple(k.strip().lower() for k in env.replace(" ", "").split("+") if k.strip())
        if keys:
            if darwin:
                keys = tuple(_DARWIN_KEY_ALIASES.get(k, k) for k in keys)
            return keys
    return DEFAULT_HOTKEY_DARWIN if darwin else DEFAULT_HOTKEY


def trigger_mode() -> str:
    """Return the macOS trigger mode: auto, hotkey-only, or manual apply."""
    mode = os.environ.get("FLSTUDIO_MCP_TRIGGER_MODE", "auto").strip().lower()
    mode = mode.replace("_", "-")
    if mode == "hotkey-only":
        mode = "hotkey"
    return mode if mode in _TRIGGER_MODES else "auto"


def platform_name() -> str:
    if sys.platform == "win32":
        return "win32"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def trigger_run_last_script(settle: float = 0.35) -> dict:
    """Return the trigger outcome without claiming FL ran the generated script.

    macOS supports ``FLSTUDIO_MCP_TRIGGER_MODE=auto|hotkey|manual``. Manual mode
    writes the script but deliberately performs no focus or keyboard automation.
    Other platforms retain their existing automatic trigger behavior.
    """
    hotkey = _hotkey()
    shortcut = "+".join(hotkey)
    plat = platform_name()
    mode = trigger_mode() if plat == "darwin" else "auto"
    if mode == "manual":
        return {
            "platform": plat,
            "mode": mode,
            "fl_found": None,
            "focused": False,
            "hotkey": shortcut,
            "sent_hotkey": False,
            "manual_required": True,
            "note": ("Manual apply mode: click FL's Piano Roll and press "
                     f"{shortcut} to run the generated script."),
        }
    try:
        if plat == "darwin":
            from ._trigger_darwin import trigger as _darwin_impl

            return _darwin_impl(hotkey=hotkey, settle=settle, mode=mode)
        if plat == "win32":
            from ._trigger_win32 import trigger as _impl
        else:
            from ._trigger_linux import trigger as _impl
    except Exception as e:
        return {"platform": plat, "mode": mode, "fl_found": None, "focused": False,
                "hotkey": shortcut, "sent_hotkey": False, "manual_required": True,
                "note": "trigger backend unavailable on this platform (%s)" % e}
    result = _impl(hotkey=hotkey, settle=settle)
    result.setdefault("mode", mode)
    result.setdefault("sent_hotkey", True)
    result.setdefault("manual_required", False)
    return result

