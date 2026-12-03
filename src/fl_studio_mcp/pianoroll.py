"""Piano-roll note authoring -- the generate-script bridge.

FL's pyscript sandbox blocks file I/O (read AND write), so we can't pass note
data via a job file. Instead we GENERATE a .pyscript with the notes baked in
(pyscript_gen), write it into FL's Piano roll scripts folder, then force-focus
FL and fire the platform "Run last script again" shortcut
(Ctrl+Alt+Y on Windows, Cmd+Opt+Y on macOS). FL re-reads the file on that
hotkey, so the fresh notes apply with no manual click.

This runs in a process that can write files + send keystrokes (the daemon, or
a normally-launched MCP server). Under the Store/MSIX Claude Desktop the MCP
server can't, so it delegates here via the daemon's "apply_notes" op.

One-time setup the user must do: run MCP_Apply once from the piano-roll
Scripting menu so it becomes FL's "last script".
"""

from __future__ import annotations

from .pyscript_gen import write_apply_script, write_quantize_script


def apply_notes(notes, mode="replace", trigger=True, quantize=None, snap_ends=False):
    """Write a pyscript into MCP_Apply.pyscript and (optionally) trigger FL.

    Normally writes the given notes. If ``quantize`` (grid in bars) is set, writes
    a script that instead reads the score and snaps existing notes to that grid.
    Returns {ok, ..., script, triggered, focused, hint?}.
    """
    if quantize is not None:
        path = write_quantize_script(float(quantize), snap_ends)
        result = {"ok": True, "action": "quantize", "grid_bars": float(quantize),
                  "snap_ends": bool(snap_ends), "script": path}
    else:
        path = write_apply_script(notes, mode)
        result = {"ok": True, "count": len(notes), "script": path, "mode": mode}

    if not trigger:
        result["triggered"] = False
        result["manual_required"] = True
        return result

    try:
        from .pyscript_trigger import trigger_run_last_script
        trig = trigger_run_last_script()
        shortcut = trig.get("hotkey") or trig.get("shortcut") or "Ctrl+Alt+Y"
        result["triggered"] = bool(trig.get("sent_hotkey", False))
        result["focused"] = bool(trig.get("focused", False))
        result["trigger_mode"] = trig.get("mode", "auto")
        result["manual_required"] = bool(
            trig.get("manual_required", not result["triggered"])
        )
        result["shortcut"] = shortcut
        if trig.get("error"):
            result["error"] = trig["error"]
        if trig.get("note"):
            result["trigger_note"] = trig["note"]
        # The trigger can't confirm the script actually ran. The Piano roll is
        # auto-opened by the caller, but the shortcut only fires OUR script if
        # MCP_Apply was run once this FL session (no API to arm it). So if notes
        # don't appear, that one-time arm is the cause.
        result["setup"] = ("If notes did not appear: run 'MCP Apply' ONCE from the "
                           "Piano roll Scripting menu this FL session (the only "
                           "manual step -- arms the shortcut; no FL API to automate it).")
        if result["manual_required"]:
            result["hint"] = (
                "Script written but the hotkey was not sent. Click the FL Piano roll "
                f"and press {shortcut} to apply."
            )
        elif not result["focused"] and result["trigger_mode"] == "auto":
            result["hint"] = (
                "Could not focus FL automatically -- click the FL Piano roll "
                f"and press {shortcut}."
            )
    except Exception as e:
        # Script is written regardless; trigger is best-effort.
        result["triggered"] = False
        result["manual_required"] = True
        result["error"] = f"{type(e).__name__}: {e}"
        result["hint"] = (
            f"Notes written but auto-trigger failed ({e}). Click the FL Piano "
            "roll and press the run-last-script shortcut to apply."
        )
    return result
