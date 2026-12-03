"""macOS implementation of the piano-roll script trigger.

``auto`` activates the discovered FL Studio app with AppleScript before sending
the run-last-script hotkey. ``hotkey`` skips activation for users who focus FL
themselves. The dispatcher also provides a manual mode that sends nothing.

Synthetic keystrokes require macOS Accessibility permission. The Piano Roll must
be FL's active panel. Override the default Ctrl+Alt+Y shortcut with
FLSTUDIO_MCP_TRIGGER_HOTKEY if the FL/macOS build uses a different mapping.
"""

from __future__ import annotations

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


def trigger(hotkey=("ctrl", "alt", "y"), settle=0.35, mode="auto"):
    """Return exactly which trigger steps completed and whether manual apply is needed."""
    shortcut = "+".join(hotkey)
    app = find_fl_app() if mode == "auto" else None
    focused = _activate(app) if app else False
    result = {
        "platform": "darwin",
        "mode": mode,
        "fl_found": bool(app) if mode == "auto" else None,
        "focused": focused,
        "hotkey": shortcut,
        "app": app,
        "sent_hotkey": False,
        "manual_required": True,
        "note": None,
    }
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
