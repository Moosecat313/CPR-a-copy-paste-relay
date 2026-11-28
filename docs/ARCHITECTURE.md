# Architecture

CPR is a single-process Windows desktop app written in Python. This page describes the modules, the relay loop, how a window is judged **busy** or **done**, and how the GUI and the engine share work. For the user's view see the [user guide](USER_GUIDE.md); for the trust analysis see the [threat model](THREAT_MODEL.md).

## Contents
- [Overview](#overview)
- [Modules](#modules)
- [The relay loop](#the-relay-loop)
- [Looking at a window](#looking-at-a-window)
- [Reading a reply](#reading-a-reply)
- [Pasting and sending](#pasting-and-sending)
- [Threads and events](#threads-and-events)
- [Configuration and profiles](#configuration-and-profiles)
- [Files on disk](#files-on-disk)
- [Packaging](#packaging)
- [Testing](#testing)
- [Extending CPR](#extending-cpr)

## Overview
```mermaid
flowchart TB
    subgraph UI["gui.py (PySide6)"]
        W[Main window<br/>Relay / Settings / Log]
        E[Profile editor,<br/>window picker, probe]
    end
    subgraph Engine["relay.py"]
        L[Relay loop<br/>look, wait, guard, transfer]
        H[Hotkey thread<br/>F8 / F9]
        LG[Logging]
    end
    subgraph Sense["Reading windows"]
        UIA[uia.py<br/>UI Automation snapshot,<br/>clipboard, paste, Enter]
        DET[detect.py<br/>window list, PrintWindow capture,<br/>blue button, OCR]
    end
    PR[profiles.py<br/>defaults, validate, load, save]
    CFG[(config.json)]
    PRF[(profiles/*.json)]
    OUT[(logs/relay.log<br/>logs/rounds/*.txt<br/>logs/state.json)]

    W -->|starts worker thread| L
    E --> PR
    PR <--> PRF
    L --> PR
    L --> CFG
    L --> UIA
    L --> DET
    H --> L
    L --> LG --> OUT
    LG --> W
    L --> OUT
```

Everything runs locally. There are no servers, sockets or background services; the only external interfaces are Windows APIs (UI Automation, Win32 window and clipboard functions, `RegisterHotKey`, Windows OCR) and the files listed below.

## Modules
| Module | Responsibility |
|---|---|
| `relay.py` | Command-line entry point (`main`), `load_cfg`, project-folder lookup (`project_dir`), global hotkeys (`hotkey_thread`), logging (`setup_log`) and the `Relay` class: `look`, `guard`, `wait_state`, `wait_changed`, `check_text`, `pick_source_text`, `transfer`, `run_loop`, `rehearse`, `watch`, `checkpoint` (pause and F9), `confirm` (Step mode). `run_session` runs one session in the current thread and returns the halt reason. |
| `gui.py` | PySide6 interface: custom-painted theme widgets (`Card`, `GoldButton`, `SegButton`, `Toggle`, `Meter`, `Pill`, `Steps`, `TabBar`, `Stepper`), the `Window` class (tabs, panels, dock, start / stop / pause), `WindowPicker`, `ProbeDialog` with an on-screen `Overlay`, `EndpointForm` and `ProfileEditor`. Log lines reach the Log tab through `LogBridge`. |
| `uia.py` | `snapshot` (a flat list of UI Automation `Item`s: type, name, rectangle, pattern support), finders (`find_edit`, `last_writing_copy`, `last_reply_copy`, `last_text`, `stop_button`, `current_banner`, `text_signature`), `probe`, clipboard helpers (`clip_seq`, `clip_get`, `clip_set`), `foreground`, `copy_via`, `paste_text`, `send_enter`, and the `Halt` exception. |
| `detect.py` | `list_windows`, `find_window` (title regexes, program filter, largest visible match), `capture` (`PrintWindow`, works for windows that are partly covered), blue send/stop button detection (`find_button`, `glyph_metrics`, `classify_glyph`), template matching (`match_ref`), `composer_state`, and Windows OCR for the strip above the composer (`ocr_lines`, `banner_ocr`). Sets per-monitor DPI awareness. |
| `profiles.py` | `EP_DEFAULTS` and `DEFAULT_PROFILE`, `normalize`, `validate`, `list_profiles`, `load`, `save`, `preferred_id` (a local `my_relay.json` wins over the shipped example) and `compile_cfg` (merges a profile into the loaded `config.json`). |
| `capture_refs.py` | Optional helper that saves reference crops of the send button (`python capture_refs.py idle` / `busy`). |
| `uia_probe.py` | Read-only command-line probe for the windows of a profile. |
| `selftest.py`, `selftest/fake_apps.ps1` | The end-to-end test against fake windows. |

Dependencies point one way: `gui` → `relay` → `uia`, `detect`, `profiles`; `detect` and `profiles` import nothing from the others, and `uia` imports no CPR module.

## The relay loop
`Relay.run_loop` (live and step) runs up to `safety.max_rounds` rounds. Each phase calls `checkpoint()` so Pause and F9 are honoured within about 200 ms.

```mermaid
stateDiagram-v2
    [*] --> wait_a
    wait_a --> to_b: source = done (N stable polls)
    to_b --> b_start: two-way
    to_b --> a_change: one-way
    b_start --> wait_b: target = busy
    wait_b --> to_a: target = done (N stable polls)
    to_a --> a_start
    a_start --> wait_a: next round
    a_change --> wait_a: source text changed
    wait_a --> [*]: max_rounds, a Halt, or F9
```

| Phase | What happens |
|---|---|
| `wait_a` | Polls the source until it is *done* for `stable_polls` looks in a row (timeout `a_timeout_s`). |
| `to_b` | `transfer("a", "b")`: copy, guards, save, paste, Enter. |
| `b_start` | (two-way) waits up to `busy_start_timeout_s` for the target to become *busy*, which proves the message arrived and the target started. |
| `wait_b` | Waits for the target to be *done* (timeout `b_timeout_s`, default 4 hours). |
| `to_a`, `a_start` | The same transfer in the other direction, then waits for the source to start working. |
| `a_change` | (one-way) waits for new source text before the next round. |

*Start with: Target* skips the first source phase of round 1.

`transfer(src, dest, round)` is the only code that changes anything on screen:
1. `look(src)` and `pick_source_text` (copy via the Copy button, or read the UIA text).
2. `check_text`: empty, `max_chars`, *must match* regex, same-text hash (SHA-1, keyed `profile_id:dest`).
3. Save the text to `logs\rounds\<timestamp>_r<n>_to_<dest>.txt` and log its length and first line (up to 100 characters).
4. `look(dest)`: refuse if busy; `guard()` re-checks stop-text banners.
5. `uia.paste_text` then `uia.send_enter`, each with its own verification and, in Step mode, a `confirm()` that waits for F8.
6. Store the new hash in memory and in `logs\state.json`.

In **dry-run**, `run_session` calls `rehearse()` (one read-only look at both windows and a log of what it *would* do) and then `watch()` (state changes only). Neither touches the clipboard or sends input.

Any problem raises `uia.Halt`; `run_session` catches it, logs `HALT: <reason>` and returns the reason to the CLI or GUI. Unexpected exceptions are logged with a traceback and also halt.

## Looking at a window
`Relay.look(role)` returns the state of one side:

1. `detect.find_window` finds the window (or raises `Halt("<name> not found")`).
2. `uia.snapshot` reads the UI Automation tree into a flat list. If it returns fewer than `min_elements` items the tree is probably not exposed yet, so it waits and reads again.
3. `uia.find_edit` locates the composer; `uia.stop_button` looks for a Stop button near it; `uia.text_signature` hashes the text above it.
4. With `pixel_check` and a profile that enables it, `detect.capture` takes a `PrintWindow` image and `detect.find_button` locates the round blue send/stop button by HSV colour; `classify_glyph` tells idle from stop, `match_ref` compares with reference crops.
5. With a `stop_text` regex, `uia.current_banner` checks the text next to the composer, and `ocr_banner` can OCR the strip above it using Windows OCR.

The state is **busy** if a Stop button matches or the pixel test says busy. Otherwise, with `busy.method = pixel` it is **done** when the pixel test says idle (or the pixel test is not in use), and with `busy.method = text_stable` it is **done** once the text signature has not changed for `text_stable_polls` looks (the first look counts as already stable). If no composer is found the state is **unknown**, which never satisfies a wait, so the wait ends in a timeout. The latest look is kept in `Relay.last_look` for the GUI panels.

## Reading a reply
The profile's `copy.mode` decides what `pick_source_text` does:

| Mode | Source of the text |
|---|---|
| `after_label` | Find the last element named `copy.label`, take the `copy.button` on that row, press it (`uia.copy_via`) and read the clipboard. |
| `last_button` | Take the last `copy.button` after the last `copy.user_msg_copy`, press it and read the clipboard. |
| `last_text` | Join the last sufficiently long Text elements above the composer (`uia.last_text`). No clipboard use. |

`copy_via` brings the window to the front, remembers the clipboard sequence number, calls `Invoke`, waits for the sequence number to change **and** the text to be non-empty, and optionally falls back to a real mouse click.

## Pasting and sending
`paste_text`: foreground the window, find the composer, refuse if it already has text, make sure the clipboard holds the relay text, wait for the Step confirmation, set focus, check the window still has the foreground and the box has keyboard focus, send Ctrl+V, then poll for the text (or, as a second opinion, the blue-button state) to appear. If it does not, the optional `ValuePattern.SetValue` fallback runs and is verified the same way.

`send_enter`: Step confirmation, foreground check, `{ENTER}`, then poll until the composer is empty (= sent). Anything else halts.

## Threads and events
- The **GUI thread** owns all Qt objects. The relay runs in a **worker thread** started by `Window.start`; log lines cross over through `LogBridge` (a `logging.Handler` that emits a Qt signal) and the panels poll `Relay.last_look`.
- A **hotkey thread** (`hotkey_thread`) registers F8 and F9 with `RegisterHotKey` and runs a message loop. It only sets two `threading.Event`s: `ev_toggle` (start / pause / resume / confirm) and `ev_stop`.
- The relay checks `ev_stop` and `ev_toggle` in `checkpoint()`, in `sleep()` and in `confirm()`. A Halt unwinds to `run_session`.
- Closing the window sets `ev_stop` and joins the worker for up to 3 seconds.

## Configuration and profiles
`config.json` holds general settings: `poll_interval_s`, `heartbeat_polls`, `pixel_check`, `waits`, `safety`, `uia`, `button` (colour bounds), `ocr`, `hotkeys` and `paths`. Everything about *which windows* and *how to read them* lives in a profile ([PROFILES.md](PROFILES.md)). `profiles.compile_cfg` validates a profile and attaches it to the config as `cfg["profile"]`, `cfg["ep"]` (`a` and `b`) and `cfg["two_way"]`.

`project_dir()` finds the folder that holds `config.json`: next to the exe, one level up, the current folder, `COPYPASTERELAY_HOME`, then a development default. Every relative path (`profiles\`, `refs\`, `logs\`) is resolved from it.

## Files on disk
| Path | Written by | Content |
|---|---|---|
| `config.json` | **Save settings** | General settings |
| `profiles\*.json` | Profile editor | Profiles (the example is re-created if it is missing) |
| `refs\*.png` | `capture_refs.py` | Reference crops of the send button |
| `logs\relay.log` | `setup_log` | Timestamped log |
| `logs\rounds\*.txt` | `transfer` | Each relayed text |
| `logs\state.json` | `transfer` | Same-text hashes |

## Packaging
`CopyPasteRelay.spec` builds a one-file, windowed executable with PyInstaller, bundling Python, PySide6 (essentials only), the Windows Runtime projections used for OCR, OpenCV, NumPy, Pillow, pywin32, pywinauto, comtypes, and the logo assets. `config.json`, `profiles\` and `refs\` are deliberately **not** bundled so users can edit them. Paths in the spec are computed from the spec's location and the installed packages, so it builds from any checkout. See [RELEASING.md](RELEASING.md).

## Testing
`selftest.py` launches three fake windows (`selftest/fake_apps.ps1`), writes throw-away profiles and a config into `logs_selftest\`, and runs the real `Relay` in live mode against them. It covers: a full two-way live loop (two rounds) with a labelled box and Copy button; the stop-text hard stop; the same-text guard persisted across runs; a dry-run that sends nothing; the *must match* guard; a one-way relay with a text-stable source; and a two-way relay with a text-stable source. It never touches a real app, but it does overwrite the clipboard while it runs and needs an interactive desktop, so CI only compiles and packages the code.

## Extending CPR
- **A new pairing:** write a profile (JSON); no code change.
- **A new way to read a reply:** add a mode name to `profiles.validate`, `gui.COPY_MODES` / `COPY_LABELS`, and a branch in `Relay.pick_source_text` backed by a function in `uia.py`.
- **A new way to judge done:** add a method to `validate`, `gui.BUSY_MODES` / `BUSY_LABELS`, and handle it in `Relay.look`.
- **A new guard:** add it to `Relay.check_text` (text guards) or `Relay.guard` (window guards) and raise `Halt` with a clear reason; add a case to `selftest.py` and a row to the [user guide](USER_GUIDE.md#safety-guards).
