# macOS Live Checklist — note-bridge trigger validation

Live pass for the macOS trigger stack (todo.md Phase C: C1–C4, C6) on
**FL Studio 2025 / macOS**. The pass conditions below are read from the result
dict of `pyscript_trigger.trigger_run_last_script()` (implemented in
`_trigger_darwin.trigger`); every field name (`mode`, `fl_found`, `focused`,
`app`, `hotkey`, `sent_hotkey`, `manual_required`, `accessibility`, `note`)
is a key of that dict.

## Setup

1. **Install from `main`** (4474cdc or later):
   `git clone https://github.com/dabertram/flstudio-mcp && cd flstudio-mcp && ./scripts/install_macos.sh`
   The installer copies the controller, pip-installs the server, seeds
   `MCP_Apply.pyscript`, and checks the MIDI ports.
2. **Grant Accessibility** to the host app that will run the daemon
   (Terminal/iTerm/…): System Settings > Privacy & Security > Accessibility.
   **Restart the daemon (and its terminal) after granting** — the
   `AXIsProcessTrusted` preflight is evaluated per process, so a running
   daemon keeps the old answer.
3. **Start the daemon** from that terminal: `fl-studio-mcp-daemon`. It
   self-creates the `FLStudioMCP RX` / `FLStudioMCP TX` CoreMIDI ports
   (no IAC Driver needed).
4. **Scratch FL 2025 project.** Options > MIDI Settings: enable
   `FLStudioMCP RX` (input, Controller type **FLStudioMCP**) and
   `FLStudioMCP TX` (output) with the **same** port number.
   View > Script output must show `[FLStudioMCP] Ready`.
5. **Arm the hotkey:** open the Piano Roll and run **MCP_Apply** once from its
   Scripting menu. This arms **Cmd+Opt+Y** ("Run last script again") for the
   session — the one manual step (see NOTE_BRIDGE_SETUP.md).
6. **Verify the bridge:** call `fl_ping` from the MCP client.

## Reading the trigger result

Inspect the raw dict for each scenario from the **same terminal app that runs
the daemon**, so the Accessibility grant (and therefore `accessibility`)
matches what note-writes through the daemon will see:

```bash
python3 -c "import pprint; from fl_studio_mcp.pyscript_trigger import trigger_run_last_script as t; pprint.pprint(t())"
```

Select the scenario with `FLSTUDIO_MCP_TRIGGER_MODE` (`auto` is the default).
The default shortcut is **Cmd+Opt+Y**; override with
`FLSTUDIO_MCP_TRIGGER_HOTKEY` (`cmd`/`opt` are accepted aliases).

> **`sent_hotkey: true` only proves macOS accepted the posted keystroke** —
> it cannot confirm FL ran the script. A scenario passes only when the notes
> **visibly change** in the Piano Roll (write a test chord with
> `fl_write_piano_roll_notes` and look).

## Scenarios

| # | Scenario | Run conditions | Pass conditions |
|---|----------|----------------|-----------------|
| 1 | `auto` (default) | Mode unset or `auto`; FL open, any focus | `mode` = `auto`, `fl_found` = true, `focused` = true (FL activated via AppleScript), `accessibility` = true, `sent_hotkey` = true, `manual_required` = false — and the written notes visibly change |
| 2 | `hotkey` | `FLSTUDIO_MCP_TRIGGER_MODE=hotkey`; focus FL's Piano Roll **by hand** before the call | `mode` = `hotkey`, `fl_found` = null (activation not attempted), `sent_hotkey` = true, `manual_required` = false, `note` states hotkey-only mode — notes visibly change |
| 3 | `manual` | `FLSTUDIO_MCP_TRIGGER_MODE=manual` | `sent_hotkey` = false (nothing is sent), `manual_required` = true, `note` names the shortcut — then pressing **Cmd+Opt+Y** in FL's Piano Roll applies the written notes |
| 4 | Accessibility removed | Revoke the daemon host app's Accessibility grant, mode `auto` | `accessibility` = false, `sent_hotkey` = false (no keystroke posted, FL untouched), `manual_required` = true, `note` explains the missing permission — after re-granting and restarting the daemon, scenario 1 passes |

A `null`/`false` field means the JSON `null`/`false` in the printed dict.
If a scenario fails, fix the setup (steps 2–5) before re-running; do not edit
the trigger code to make the dict match.
