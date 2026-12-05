"""macOS implementation of the piano-roll script trigger.

``auto`` activates the discovered FL Studio app with AppleScript before sending
the run-last-script hotkey. ``hotkey`` skips activation for users who focus FL
themselves. The dispatcher also provides a manual mode that sends nothing.

Synthetic keystrokes require macOS Accessibility permission. Without it macOS
silently DROPS posted key events (pyautogui does not raise), so we preflight the
permission with ``AXIsProcessTrusted`` and report manual apply instead of a
false success. The permission belongs to the process that sends the key (the
bridge daemon or the MCP server, i.e. its terminal/python host app). The Piano
Roll must be FL's active panel. The default shortcut is Cmd+Opt+Y; override it
with FLSTUDIO_MCP_TRIGGER_HOTKEY if the FL/macOS build uses a different mapping.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import glob
import os
import subprocess
import time

_APP_ENV = "FLSTUDIO_MCP_APP"          # explicit path to FL Studio.app (optional)


def find_fl_app() -> str | None:
    """Return the path to the FL Studio .app bundle, or None. Env override wins."""
    env = os.environ.get(_APP_ENV)
    if env and os.path.isdir(env):
        return env
    candidates: list[str] = []
    for root in ("/Applications", os.path.expanduser("~/Applications")):
        candidates.extend(sorted(glob.glob(os.path.join(root, "FL Studio*.app")), reverse=True))
    return candidates[0] if candidates else None


def accessibility_trusted() -> bool | None:
    """Return whether this process may post synthetic key events.

    True/False from ``AXIsProcessTrusted`` (no prompt is shown); None if the
    check itself is unavailable, in which case the caller proceeds as before.
    """
    try:
        path = ctypes.util.find_library("ApplicationServices") or (
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        lib = ctypes.cdll.LoadLibrary(path)
        fn = lib.AXIsProcessTrusted
        fn.restype = ctypes.c_bool
        fn.argtypes = []
        return bool(fn())
    except Exception:
        return None


def _activate(app_path: str) -> bool:
    """Activate the versioned FL app by its bundle display name."""
    app_name = os.path.splitext(os.path.basename(app_path))[0]
    app_name = app_name.replace("\\", "\\\\").replace('"', '\\"')
    try:
        subprocess.run(["osascript", "-e", f'tell application "{app_name}" to activate'],
                       check=True, capture_output=True, timeout=5)
        return True
    except Exception:
        return False


def trigger(hotkey=("command", "alt", "y"), settle=0.35, mode="auto"):
    """Return exactly which trigger steps completed and whether manual apply is needed."""
    shortcut = "+".join(hotkey)
    # Preflight first: without Accessibility nothing below can reach FL.
    trusted = accessibility_trusted()
    app = find_fl_app() if mode == "auto" else None
    focused = _activate(app) if (app and trusted is not False) else False
    result = {
        "platform": "darwin",
        "mode": mode,
        "fl_found": bool(app) if mode == "auto" else None,
        "focused": focused,
        "hotkey": shortcut,
        "app": app,
        "sent_hotkey": False,
        "manual_required": True,
        "accessibility": None,
        "note": None,
    }
    result["accessibility"] = trusted
    if trusted is False:
        result["note"] = (
            "This process lacks macOS Accessibility permission, so a synthetic hotkey "
            "would be silently dropped. Grant it to the app running the bridge daemon "
            "or MCP server (System Settings > Privacy & Security > Accessibility), or "
            "click FL's Piano Roll and press %s to apply manually." % shortcut
        )
        return result
    if mode == "auto" and not app:
        result["note"] = (
            "FL Studio.app not found under /Applications. Set %s to its path, or click "
            "FL's Piano Roll and press %s to apply manually." % (_APP_ENV, shortcut)
        )
        return result
    if mode == "auto" and not focused:
        result["note"] = (
            "Could not activate FL Studio. Click FL's Piano Roll and press %s to apply "
            "manually, or use hotkey mode after focusing FL yourself." % shortcut
        )
        return result
    if mode == "hotkey":
        result["note"] = (
            "Hotkey-only mode: FL's Piano Roll must be focused before the tool call; "
            "FL activation was not attempted."
        )

    time.sleep(settle)
    try:
        import pyautogui

        pyautogui.FAILSAFE = False
        pyautogui.hotkey(*hotkey)
        result["sent_hotkey"] = True
        result["manual_required"] = False
    except Exception as e:
        result["note"] = ("could not send hotkey (%s). On macOS this usually means the "
                          "process lacks Accessibility permission (System Settings > "
                          "Privacy & Security > Accessibility). Click FL's Piano Roll "
                          "and press %s to apply manually." % (e, shortcut))
    return result
