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
- [Theme and look](#theme-and-look)
- [Configuration and profiles](#configuration-and-profiles)
- [Files on disk](#files-on-disk)
- [Packaging](#packaging)
- [Testing](#testing)
- [Extending CPR](#extending-cpr)

## Overview
```mermaid
flowchart TB
    subgraph UI["GUI (tkinter / ttk)"]
        W[gui.py main window<br/>Relay / Settings / Log, dock, halt report]
        E[dialogs.py + picker.py<br/>window list, Pick with the mouse,<br/>Find parts, editor,<br/>Safety check, setup guide]
        HUD[hud.py run bar<br/>Ask prompt, Waiting for you,<br/>countdown]
        TH[theme.py widgets]
    end
    subgraph Engine["relay.py"]
        L[Relay loop<br/>locate + pin, look, wait,<br/>guard, confirm, transfer]
        LG[Logging, rotation,<br/>round retention]
    end
    H[hotkeys.py<br/>HotkeyManager thread<br/>stop / pause / confirm]
    GM[guards.py + messages.py<br/>secret check, previews,<br/>plain halt text]
    subgraph Sense["Reading windows"]
        UIA[uia.py<br/>UI Automation snapshot,<br/>clipboard, paste, Enter]
        DET[detect.py + pngio.py<br/>window list, window at point,<br/>PrintWindow capture, blue button, OCR]
    end
    PR[profiles.py<br/>defaults, validate, load, save]
    CFG[(config.json)]
    PRF[(profiles/*.json)]
    OUT[(logs/relay.log<br/>logs/rounds/*.txt<br/>logs/state.json)]

    W -->|starts worker thread| L
    W --> HUD
    W --> H
    L --> GM
    W --> GM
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
| `relay.py` | Command-line entry point (`main`), `load_cfg` (merges safety / privacy defaults), project-folder lookup (`project_dir`), `start_hotkeys`, logging (`setup_log`, rotating 2 MB × 3), `prune_rounds` (retention) and the `Relay` class: `locate` (find, refuse ambiguity, pin), `look`, `guard`, `wait_state`, `wait_changed`, `verdicts` / `check_text`, `pick_source_text`, `transfer`, `relay_once`, `run_loop`, `preview_text`, `rehearse`, `watch`, `checkpoint` (pause, Continue and stop), `confirm` (*Ask me before each paste*), `hand_off` (*Waiting for you*: Continue / Skip / Stop, never clicks), `wait_user_idle` (Live). `run_session` runs one session in the current thread and returns the halt reason (the `Halt` with its code is kept in `relay.halt`). |
| `gui.py` | The main `Window` (header, Relay / Settings / Log tabs in scroll areas, pinned control dock), `Panel`, `HaltCard`, `LogBridge` and `redact` (hides titles and text in the Log tab), profile management, settings apply / save, `single_instance` and `run`. |
| `connection.py` | The connection layer (no Tk, no engine calls of its own): directions (`FLOW_TEXT`, `needs`), the conceptual states (`STATES`, `overall`, `side_status`), the next primary step (`primary`), read-only `discover` (uses `uia` finders; returns parts, notes and the one choice to ask), `busy_for`, `preview_ok`, `suggest_name`, `saved_list` / `readiness`, and `Pending` (a generation counter that drops stale discovery results). The GUI asks it what to show; every run still goes through the Safety check and `relay`. |
| `icons.py` | 31 icons on a 24-unit grid, drawn by CPR (4× supersampled alpha mask → PNG via `pngio`), one meaning each (`MEANING`), cached per size, colour and Tk interpreter. |
| `picker.py` | `Picker`: Pick with the mouse (hides CPR, a near-invisible full-screen layer with a crosshair catches the click, yellow outline and title tooltip over `detect.window_at`), `spec_for` (exact title + program), `match_text`, `Outline`. |
| `pngio.py` | PNG read / write in plain Python (zlib): reference images, the logo, screenshots. |
| `dialogs.py` | `WindowPicker` / `WindowTable`, `ProbeDialog` (*Find parts*), `EndpointForm` and `ProfileEditor`, `TargetCheck` (window choice, preview, acknowledgements, returns `pins`), `FirstRunGuide` with `suggest`, `AboutDialog`, and `Worker` / `read_only_check` (a read-only `Relay.rehearse` off the GUI thread). |
| `hud.py` | `RunHud`: frameless, never-activating (`WS_EX_NOACTIVATE`) run bar. Not topmost: `running()` sends it behind the other windows; `need_you()` puts it on top and fully opaque while a prompt needs you (Ask, *Waiting for you*, a stop with a problem), `set_on_top` for the *Keep the run bar on top* setting, `set_opacity` for the slider; `set_prompt` shows the Ask prompt, *Waiting for you* (hand-off or time-out) and *Paused*, with Continue / Skip; Live countdown and stop summary. Stop is the largest button. |
| `theme.py` | The palette and roles (`assets/tokens.json`), Windows high contrast colours (`hc_on`, `sys_colour`, `refresh_colours`), contrast and grey values (`contrast`, `grey`), DPI scaling (`px`), the type scale and ttk style (`init`, `style`), the animation setting (`motion_on`), the logo and icons (`logo_image`, `logo_file`, `set_window_icon`), the focusable custom widgets (`Button`, `Toggle`, `Segmented`, `Card`, `NumberBox`, `Entry`, `Combo`, `Meter`, `ScrollFrame`), `Dlg` and the `ask` / `ask_text` boxes, and `flash_taskbar`. |
| `hotkeys.py` | `parse` / `label` for key specs, `keys_from_cfg`, and `HotkeyManager`: one thread with a Win32 message queue; `register` / `unregister` / `probe` are posted to it and each key reports `ok` or the reason it failed. |
| `guards.py` | `sensitive_findings` (private key, password / token assignment, signed web token, access key id, card number with Luhn check), `preview`, `is_wildcard`. |
| `messages.py` | `explain(code, …)`: halt code → title, body, what was / wasn't done, suggested actions. |
| `version.py` | App name and `__version__`. |
| `uia.py` | `snapshot` (a flat list of UI Automation `Item`s), finders (`find_edit`, `last_writing_copy`, `last_reply_copy`, `last_text`, `stop_button`, `current_banner`, `text_signature`), `probe`, clipboard helpers (`clip_seq`, `clip_get`, `clip_set` with history / cloud exclusion formats, `clip_snapshot`, `clip_restore`), `user_idle_s`, `foreground`, `copy_via`, `paste_text`, `send_enter`, and the `Halt(msg, code)` / `Skip` exceptions. UI Automation goes through comtypes; clipboard, focus, keys and clicks through ctypes. |
| `detect.py` | `list_windows`, `find_windows` (every match, biggest first, never CPR's own windows) and `find_window`, `window_info`, `capture` (`PrintWindow`), blue send/stop button detection (`find_button`, `glyph_metrics`, `classify_glyph`), template matching (`match_ref`), `composer_state`, and Windows OCR for the strip above the composer (`ocr_lines`, `banner_ocr`). Sets per-monitor DPI awareness. |
| `ocrengine.py` | The two offline OCR engines behind `ocr.engine`: Windows OCR (`detect.ocr_lines`) and the bundled engine (`bundled_lines`, language file in `ocrdata/`), with fallback from one to the other. |
| `spotocr.py` | Spot reading: `bands` cuts an area into text bands, `band_key` fingerprints each, `SpotReader` reads only new or changed bands and reuses the rest; `region_signature` is the cheap 'still changing' signal for copy mode `ocr`. |
| `turns.py` | `TurnGate`: two-way turn token (one transfer at a time, cooldown after a send, echo check, reply detection). |
| `settle.py` | `GapWatch` (pauses between text changes) and `SettleTuner` (learned settle wait per window, `logs/settle.json`). |
| `profiles.py` | `FLOWS`, `flow_of` / `set_flow`, `swapped` / `unswapped` (B → A), `mark_used`, `EP_DEFAULTS` and `DEFAULT_PROFILE`, `normalize`, `validate`, `list_profiles`, `load`, `save`, `duplicate`, `delete`, `unique_id`, `preferred_id`, `fingerprint` / `is_tested` / `mark_tested` / `tested_text`, and `compile_cfg`. |
| `capture_refs.py` | Optional helper that saves reference crops of the send button (`python capture_refs.py idle` / `busy`). |
| `uia_probe.py` | Read-only command-line probe for the windows of a profile. |
| `selftest.py`, `selftest_connect.py`, `selftest/fake_apps.ps1` | The end-to-end tests against fake windows (engine cases; home-screen first use, returning user and negatives). |

Dependencies point one way: `gui` → `dialogs`, `hud` → `theme`; the GUI modules → `relay` → `uia`, `detect`, `profiles`, `guards`, `messages`, `hotkeys`. `detect`, `profiles`, `guards`, `messages`, `hotkeys` and `version` import no other CPR module except `guards` in `profiles`, and `uia` imports no CPR module.

## The relay loop
`Relay.run_loop` (live) runs up to `safety.max_rounds` rounds. Each phase calls `checkpoint()` so Pause and Stop are honoured within about 200 ms.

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
    wait_a --> [*]: max_rounds, a Halt, or Stop
```

| Phase | What happens |
|---|---|
| `wait_a` | Polls the source until it is *done* for `stable_polls` looks in a row (timeout `a_timeout_s`). |
| `to_b` | `transfer("a", "b")`: copy, guards, save, paste, Enter. |
| `b_start` | (two-way) `wait_reply`: after the turn cooldown, waits up to `busy_start_timeout_s` for the target to answer: it becomes *busy*, or its newest message is new and not CPR's own (a fast reply that finished before CPR saw it busy). |
| `wait_b` | Waits for the target to be *done* (timeout `b_timeout_s`, default 4 hours). |
| `to_a`, `a_start` | The same transfer in the other direction, then (except after the last round) waits for the source to answer. |
| `a_change` | (one-way) waits for new source text before the next round. |

*Start with: Target* skips the first source phase of round 1.

`transfer(src, dest, round)` is the only code that changes anything on screen:
1. In Live, `wait_user_idle()` waits until you have left the keyboard and mouse alone.
2. `look(src)` and `pick_source_text` (copy via the Copy button, or read the UIA text). The clipboard is snapshotted first.
3. `check_text`: empty, `max_chars`, *must match* regex, same-text hash (SHA-1, keyed `profile_id:dest`), and the secret check. *Allow this text once* passes the hash of one text through.
4. If `privacy.save_full_text`, save the text to `logs\rounds\<timestamp>_r<n>_to_<dest>.txt`; log its length (and its first line only if `privacy.log_text_preview`).
5. `look(dest)`: refuse if busy; `guard()` re-checks stop-text banners.
6. `uia.paste_text` then `uia.send_enter`, each with its own verification. With *Ask me before each paste* each calls `confirm()` first, which publishes `Relay.awaiting` (action, target title, size, preview, message box) for the run bar and registers the confirm key until answered. After the confirmation the window is brought to the front and the message box checked **again**. `Relay.progress` records taken / pasted / entered (`"maybe"` while a keystroke is in flight) for the halt report.
7. Store the new hash in memory and in `logs\state.json`; restore the clipboard snapshot (`privacy.restore_clipboard`).

In **dry-run**, `run_session` calls `rehearse()` (one read-only look at both windows; fills `Relay.rehearsal` with the preview text and `verdicts()` for the GUI's Dry-run result) and then `watch()` (state changes only). Neither touches the clipboard or sends input. The Safety check and **Test this profile** use the same `rehearse()` through `dialogs.read_only_check`.

Any problem raises `uia.Halt(msg, code)`; `run_session` catches it, logs `HALT: <reason>`, keeps it in `relay.halt` and returns the reason. The GUI turns the code into the plain halt report with `messages.explain`. Unexpected exceptions are logged with a traceback and halt with code `internal`.

### Choosing and pinning windows
`locate(role)` calls `detect.find_windows`. With no match it halts `not_found`. With several matches it halts `ambiguous` in Live (Dry-run watches the biggest and says so). The Safety check passes the chosen handles as `pins`; otherwise the first located window is pinned. On every later look a pinned window must still exist (`target_closed`) and still match the profile's title and program (`target_changed`).

## Looking at a window
`Relay.look(role)` returns the state of one side:

1. `locate` finds (or re-checks) the pinned window.
2. `uia.snapshot` reads the UI Automation tree into a flat list. If it returns fewer than `min_elements` items the tree is probably not exposed yet, so it waits and reads again.
3. `uia.find_edit` locates the composer; `uia.stop_button` looks for a Stop button near it; `uia.text_signature` hashes the text above it.
4. With `pixel_check` and a profile that enables it, `detect.capture` takes a `PrintWindow` image and `detect.find_button` locates the round blue send/stop button by HSV colour; `classify_glyph` tells idle from stop, `match_ref` compares with reference crops.
5. With a `stop_text` regex, `uia.current_banner` checks the text next to the composer, and `ocr_banner` can OCR the strip above it using Windows OCR.

The state is **busy** if a Stop button matches or the pixel test says busy. Otherwise, with `busy.method = pixel` it is **done** when the pixel test says idle (or the pixel test is not in use), and with `busy.method = text_stable` it is **done** once the text signature has not changed for `text_stable_polls` looks (the first look never counts as stable, so a reply that is still being written when you press Start isn't taken half-done). If no composer is found the state is **unknown**, which never satisfies a wait, so the wait ends in a timeout. The latest look is kept in `Relay.last_look` for the GUI panels.

## Reading a reply
The profile's `copy.mode` decides what `pick_source_text` does:

| Mode | Source of the text |
|---|---|
| `after_label` | Find the last element named `copy.label`, take the `copy.button` on that row, press it (`uia.copy_via`) and read the clipboard. |
| `last_button` | Take the last `copy.button` after the last `copy.user_msg_copy`, press it and read the clipboard. |
| `last_text` | Join the last sufficiently long Text elements above the composer (`uia.last_text`). No clipboard use. |

`copy_via` brings the window to the front, remembers the clipboard sequence number, calls `Invoke`, waits for the sequence number to change **and** the text to be non-empty, and optionally falls back to a real mouse click.

## Pasting and sending
`paste_text`: foreground the window, find the composer, refuse if it already has text, wait for the confirmation (Ask on), foreground again and re-check the composer, put the relay text on the clipboard (marked to stay out of clipboard history, cloud clipboard and clipboard monitors), set focus, check the window still has the foreground and the box has keyboard focus, send Ctrl+V, then poll for the text (or, as a second opinion, the blue-button state) to appear. If it does not, the optional `ValuePattern.SetValue` fallback runs and is verified the same way.

`send_enter`: confirmation (Ask on), foreground (and focus) re-check, `{ENTER}`, then poll until the composer is empty (= sent). Anything else halts.

## Threads and events
- The **GUI thread** owns all Tk objects. The relay runs in a **worker thread** started by `Window.begin`; log lines cross over through `LogBridge` (a `logging.Handler` that puts lines on a queue), and an `after` timer (`Window.tick`, 250 ms) drains it and polls `Relay.last_look`, `Relay.awaiting` and `Relay.progress` to update the panels and the run bar.
- The **hotkey thread** (`hotkeys.HotkeyManager`) owns a Win32 message queue. `register` / `unregister` / `probe` are posted to it with `PostThreadMessage`, so `RegisterHotKey` always runs on the thread that receives `WM_HOTKEY`; each call returns whether Windows granted the key. Stop and pause are registered when a run begins and released when it ends; the confirm key only while `Relay.awaiting` is set. Key presses only set `threading.Event`s: `ev_stop`, `ev_toggle` (pause / resume) and `ev_confirm`.
- The relay checks `ev_stop` and `ev_toggle` in `checkpoint()` and `sleep()`, and `ev_confirm` / `ev_skip` in `confirm()` and `hand_off()`. While paused, `ev_confirm` (Continue) or the pause key resumes. Pause never answers a prompt or a hand-off. When `wait_state` / `wait_changed` time out with `wait_for_me` on (Live only), they call `hand_off(kind="timeout")` instead of halting; Skip returns the last look, Continue restarts the wait. A Halt unwinds to `run_session`.
- Dialog checks (Safety check, Test this profile, Find parts) run in a `dialogs.run_bg` thread with COM initialised, so the GUI stays responsive.
- Closing the window during a run asks first, then sets `ev_stop` and joins the worker for up to 3 seconds.
- A named mutex keeps a single CPR running; a second start brings the first window to the front.

## Theme and look
Follow [Windows Utility House Style v1.1](WINDOWS_UTILITY_HOUSE_STYLE.md) for shared icon meanings and semantic colours; CPR retains its yellow accent and native drawing implementation.

- **Palette (0.10).** `assets/tokens.json` `palette` holds black `#000000`, graphite surfaces `#1C1C1C` and `#2B2B2B`, hairline `#3A3A3A`, control edge `#909090`, secondary text `#B8B8B8`, white `#FFFFFF`, gold `#FFD60A` (next step, focus, selected) with its tint `#2E2600`, green `#5BE49B` (ready) and red `#FF5555` (Stop and errors) with its tint `#2E1010`. Colour never carries meaning alone: every state also has a symbol and a word. `roles` maps every UI role (`bg`, `surface`, `text`, `muted`, `line`, `hover`, `primary` / `onPrimary`, `accent`, `focus`, `danger` / `onDanger`, `caution`, `critical`, `success`) to one slot, `hc` maps each slot to a system high-contrast colour, and `pairs` lists the contrast pairs (4.5:1 text, 3:1 edges) the smoke test checks. Icons are outline masks in `icon_masks.py`, made from `assets/icons/*.svg` by `tools/gen_icon_masks.py` (a development tool; CPR itself needs no SVG library).
- **Windows high contrast.** `theme.hc_on()` reads `SPI_GETHIGHCONTRAST` at start; when it is on, `hc` maps each slot to a system colour (`GetSysColor`: Window, WindowText, GrayText, Highlight, HighlightText, HotLight). `CPR_HC=sim` simulates a high contrast black scheme for tests and screenshots.
- **Roles, not colours.** Widgets read `theme.C[role]`; `gui.py`, `dialogs.py`, `hud.py` and `picker.py` contain no colour values (a smoke test checks this). Red is for Stop and errors only; every state also has a symbol or a word (✓ ⚠ ✗ ○, On / Off).
- **Widgets.** tkinter / ttk on the `clam` base: `Button` (flat; primary white, secondary outline, danger red, subtle; a 2 px yellow focus ring), `Toggle` (track + On / Off), `Segmented` (one Tab stop, Left / Right), `Card` (1 px border), `NumberBox`, `Entry`, `Combo`, `Meter`, `ScrollFrame`, `Dlg` (modal, Esc closes), `ask`, `ask_text`. The system font on a type scale (caption 9, body 10, h2 12, h1 15, title 18 pt; Consolas for titles, paths and logs), spacing 4 / 8 / 12 / 16 / 24 px, scaled for DPI.
- **Logo and icons.** Only black and white. In the app the logo is drawn in the text colour (`theme.logo_image`), so it follows Windows high contrast: 48 px and less (header, run bar) use the simplified small design `assets/logo_small_<n>.png`, larger ones (About, setup guide) the full logo `assets/logo_mono.png`. The exe, window, taskbar and Desktop shortcut icon is `assets/relay_icon.ico` (16, 20, 24, 32, 40, 48, 64 and 256 px; `theme.set_window_icon`): white on a black disc, hand-tuned pixel art up to 64 px, the full logo at 256 px. `tools/make_icons.py` makes all of them from `logo_mono.png` and `tools/icon_sheet.py` draws every size in colour, greyscale and 1-bit.
- **Motion.** The run bar fades in over 167 ms, off when Windows *Animation effects* is off (`SPI_GETCLIENTAREAANIMATION`) or **Reduce animations** is on.
- **Opacity and stacking.** `theme.Slider` (the footer slider), `set_alpha` / `alpha_of` (window opacity, 30–100 %), `z_order` (bottom / top / topmost / notopmost with `SetWindowPos` and `SWP_NOACTIVATE`, so focus never moves) and `is_topmost`. `Window.stay_behind` runs when a run starts, `come_back` when it ends; `attention` keeps the window fully opaque while a halt report shows.
- **Limits of tkinter.** No tray icon (the taskbar button flashes instead) and CPR's own drawn controls are not exposed to screen readers with names and roles the way the old toolkit's widgets were.

## Configuration and profiles
`config.json` holds general settings: `poll_interval_s`, `heartbeat_polls`, `pixel_check`, `waits`, `safety` (max rounds, max chars, secret check, user-activity wait, Live countdown), `privacy` (saving, log preview, retention, clipboard restore and exclusion), `ui` (first run, text size, reduce motion, geometry, last profile), `run` (`ask_before_paste`), `uia`, `button` (colour bounds), `ocr`, `hotkeys` (stop, pause, confirm, optional start) and `paths`. Missing sections are filled from defaults in `relay.load_cfg`. Everything about *which windows* and *how to read them* lives in a profile ([PROFILES.md](PROFILES.md)). `profiles.compile_cfg` validates a profile and attaches it to the config as `cfg["profile"]`, `cfg["ep"]` (`a` and `b`) and `cfg["two_way"]`.

`project_dir()` finds the folder that holds `config.json`: next to the exe, one level up, the current folder, then `COPYPASTERELAY_HOME`. Every relative path (`profiles\`, `refs\`, `logs\`) is resolved from it.

## Files on disk
| Path | Written by | Content |
|---|---|---|
| `config.json` | **Save as defaults**; window size / last profile on exit | General settings |
| `profiles\*.json` | Profile editor, setup guide, Manage, `mark_tested` | Profiles (the example is re-created if it is missing) |
| `profiles\.deleted\*.json` | **Manage › Delete** | Deleted profiles, recoverable |
| `refs\*.png` | `capture_refs.py` | Reference crops of the send button |
| `logs\relay.log` (+ `.1`–`.3`) | `setup_log` | Timestamped log, rotated at 2 MB |
| `logs\rounds\*.txt` | `transfer` (if `privacy.save_full_text`) | Each relayed text; `prune_rounds` deletes files older than `privacy.keep_days` |
| `logs\state.json` | `transfer` | Same-text hashes |

## Packaging
`CopyPasteRelay.spec` builds a one-file, windowed executable with PyInstaller, bundling Python with tkinter, the Windows Runtime projections used for OCR, comtypes (UI Automation), the logo and icons in `assets/` and `assets/tokens.json`. The old GUI toolkit and image libraries, standard-library parts CPR never loads (OpenSSL included), unused Tcl/Tk data, type stubs, package metadata and the C runtime copies Windows 10/11 already supply are left out; UPX is off (packed exes trip antivirus more often). `config.json`, `profiles\` and `refs\` are deliberately **not** bundled so users can edit them. Paths in the spec are computed from the spec's location and the installed packages, so it builds from any checkout. See [RELEASING.md](RELEASING.md).

## Testing
`tests/test_smoke.py` needs no other app and runs in CI: imports, profile validation (including empty and match-everything patterns), computed *Tested*, duplicate / delete, hotkey parsing and config, the secret check and previews, the plain halt messages, engine behaviour with a simulated window list (ambiguity halt, pinning, *window changed*, `--step` = Live with Ask, the Ask prompt payload, pause never confirming, Skip, Stop, the secret check and *allow once*), *Wait for me* / *Hand off to me* with a faked look (Continue, Skip, a non-skippable hand-off, Stop, a time-out that waits instead of halting, Dry-run never waiting, pause then Continue), the PNG reader and `detect.Img`, the palette (at most 6 colours, greys at least 25 apart and as documented, every pair at its contrast minimum, also with simulated Windows high contrast colours, no colour values in the GUI modules, no imports of the old GUI toolkit or image libraries), the icons (every size in the `.ico`, only black, white and transparent, crisp small logos, no old themed logo files), Pick with the mouse (`spec_for` exact title + program, never a wildcard, `match_text`), the local / online Help fallback, and tkinter GUI checks (every enabled button focusable and named, title, 640 × 480 minimum, the run bar never taking focus, not on top while CPR works but on top and fully opaque at a prompt that needs you (and with *Keep the run bar on top*), the opacity slider (in the footer, named, arrow / Home / End keys, live on the window and the run bar, saved, full opacity at a stop with a problem), CPR's window behind another window during a run and back afterwards, Stop the largest run bar button, the *Waiting for you* and *Paused* prompts, Start verbs, the Ask switch saved, unsaved-settings indicator, settings applied on Start, status symbols, Start and Stop visible at 640 × 480, the Safety check start button). `tests/check_links.py` checks every relative Markdown link, case-sensitively.

`selftest.py` launches three fake windows (`selftest/fake_apps.ps1`), writes throw-away profiles and a config into `logs_selftest\`, and runs the real `Relay` against them. It covers: a full two-way live loop (two rounds) with a labelled box and Copy button; the stop-text hard stop; the same-text guard persisted across runs; a dry-run that sends nothing; the *must match* guard; a one-way relay with a text-stable source, after which the clipboard must be restored; a two-way relay with a text-stable source; refusing a pattern that matches two windows; an in-process Live run with *Ask me before each paste* whose two prompts must name the target window and preview the text, with the pause key pressed at each prompt to prove it doesn't confirm; a *Hand off to me* before pasting (nothing pasted until Continue); a time-out with *Wait for me* on that waits instead of halting (then Stop: nothing pasted); pause then Continue; and `detect.window_at` at a fake window's centre with a CPR-owned overlay on top, whose `spec_for` matches exactly one window. Stacking: a CPR window sent to the bottom ends up behind a fake app's window and isn't topmost, comes on top when it needs you, and goes back, all without changing the foreground window. `selftest_connect.py` drives the home screen against the same fake windows: first use (select A and B, discovery, Preview, Start Live, Safety check, a transfer with Ask, with timings and a decision count), the returning user (reopen, recheck, preview, transfer) and negatives (same window twice, target changed after the preview, a stale discovery dropped, two matching windows). It never touches a real app, but it uses the clipboard and needs an interactive desktop, so CI doesn't run it.

## Extending CPR
- **A new pairing:** write a profile (JSON); no code change.
- **A new way to read a reply:** add a mode name to `profiles.validate`, `dialogs.COPY_MODES` / `COPY_LABELS`, and a branch in `Relay.pick_source_text` backed by a function in `uia.py`.
- **A new way to judge done:** add a method to `validate`, `dialogs.BUSY_MODES` / `BUSY_LABELS`, and handle it in `Relay.look`.
- **A new guard:** add it to `Relay.check_text` (text guards) or `Relay.guard` (window guards) and raise `Halt(reason, code=…)`; add the code to `messages.TEXT` (plain title and body) and `messages.ACTIONS`, a case to `tests/test_smoke.py` or `selftest.py`, and a row to the [user guide](USER_GUIDE.md#safety-checks) and [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
