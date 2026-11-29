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
    subgraph UI["GUI (PySide6)"]
        W[gui.py main window<br/>Relay / Settings / Log, dock, halt report]
        E[dialogs.py<br/>picker, Find parts, editor,<br/>Target check, setup guide]
        HUD[hud.py run bar<br/>Step prompt, countdown]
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
        DET[detect.py<br/>window list, PrintWindow capture,<br/>blue button, OCR]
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
| `relay.py` | Command-line entry point (`main`), `load_cfg` (merges safety / privacy defaults), project-folder lookup (`project_dir`), `start_hotkeys`, logging (`setup_log`, rotating 2 MB × 3), `prune_rounds` (retention) and the `Relay` class: `locate` (find, refuse ambiguity, pin), `look`, `guard`, `wait_state`, `wait_changed`, `verdicts` / `check_text`, `pick_source_text`, `transfer`, `relay_once`, `run_loop`, `preview_text`, `rehearse`, `watch`, `checkpoint` (pause and stop), `confirm` (Step prompt), `wait_user_idle` (Live). `run_session` runs one session in the current thread and returns the halt reason (the `Halt` with its code is kept in `relay.halt`). |
| `gui.py` | The main `Window` (header, Relay / Settings / Log tabs in scroll areas, pinned control dock), `Panel`, `HaltCard`, `LogBridge` and `redact` (hides titles and text in the Log tab), profile management, settings apply / save, `single_instance` and `run`. |
| `dialogs.py` | `WindowPicker` / `WindowTable`, `ProbeDialog` (*Find parts*), `EndpointForm` and `ProfileEditor`, `TargetCheck` (window choice, preview, acknowledgements, returns `pins`), `FirstRunGuide` with `suggest`, `AboutDialog`, and `Worker` / `read_only_check` (a read-only `Relay.rehearse` off the GUI thread). |
| `hud.py` | `RunHud`: frameless, always-on-top, never-activating run bar with the Step prompt (`set_prompt`), Live countdown and stop summary. |
| `theme.py` | Design tokens (`tokens()` reads `assets/tokens.json`), theme state and `apply_theme` (System / Light / Dark, high contrast, live switching), colour roles (`Role`, `set_role`, `qc`, `contrast`), the type ramp (`type_font`), icon glyphs, `window_chrome` (title bar colours, rounded corners, Mica), the themed logo (`LogoMark`, `logo_pixmap`, `app_icon`), the focusable custom widgets (`Card`, `GoldButton`, `SegButton`, `Toggle`, `Meter`, `Pill`, `Steps`, `NumberBox`, `SettingsCard`, `InfoBar`, `Responsive`), `Dlg` (resizable, clamped to the screen), `Overlay` (on-screen outline), `announce` (accessible alerts) and the style sheet (`qss`). |
| `hotkeys.py` | `parse` / `label` for key specs, `keys_from_cfg`, and `HotkeyManager`: one thread with a Win32 message queue; `register` / `unregister` / `probe` are posted to it and each key reports `ok` or the reason it failed. |
| `guards.py` | `sensitive_findings` (private key, password / token assignment, signed web token, access key id, card number with Luhn check), `preview`, `is_wildcard`. |
| `messages.py` | `explain(code, …)`: halt code → title, body, what was / wasn't done, suggested actions. |
| `version.py` | App name and `__version__`. |
| `uia.py` | `snapshot` (a flat list of UI Automation `Item`s), finders (`find_edit`, `last_writing_copy`, `last_reply_copy`, `last_text`, `stop_button`, `current_banner`, `text_signature`), `probe`, clipboard helpers (`clip_seq`, `clip_get`, `clip_set` with history / cloud exclusion formats, `clip_snapshot`, `clip_restore`), `user_idle_s`, `foreground`, `copy_via`, `paste_text`, `send_enter`, and the `Halt(msg, code)` / `Skip` exceptions. |
| `detect.py` | `list_windows`, `find_windows` (every match, biggest first, never CPR's own windows) and `find_window`, `window_info`, `capture` (`PrintWindow`), blue send/stop button detection (`find_button`, `glyph_metrics`, `classify_glyph`), template matching (`match_ref`), `composer_state`, and Windows OCR for the strip above the composer (`ocr_lines`, `banner_ocr`). Sets per-monitor DPI awareness. |
| `profiles.py` | `EP_DEFAULTS` and `DEFAULT_PROFILE`, `normalize`, `validate`, `list_profiles`, `load`, `save`, `duplicate`, `delete`, `unique_id`, `preferred_id`, `fingerprint` / `is_tested` / `mark_tested` / `tested_text`, and `compile_cfg`. |
| `capture_refs.py` | Optional helper that saves reference crops of the send button (`python capture_refs.py idle` / `busy`). |
| `uia_probe.py` | Read-only command-line probe for the windows of a profile. |
| `selftest.py`, `selftest/fake_apps.ps1` | The end-to-end test against fake windows. |

Dependencies point one way: `gui` → `dialogs`, `hud` → `theme`; the GUI modules → `relay` → `uia`, `detect`, `profiles`, `guards`, `messages`, `hotkeys`. `detect`, `profiles`, `guards`, `messages`, `hotkeys` and `version` import no other CPR module except `guards` in `profiles`, and `uia` imports no CPR module.

## The relay loop
`Relay.run_loop` (live and step) runs up to `safety.max_rounds` rounds. Each phase calls `checkpoint()` so Pause and Stop are honoured within about 200 ms.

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
| `b_start` | (two-way) waits up to `busy_start_timeout_s` for the target to become *busy*, which proves the message arrived and the target started. |
| `wait_b` | Waits for the target to be *done* (timeout `b_timeout_s`, default 4 hours). |
| `to_a`, `a_start` | The same transfer in the other direction, then waits for the source to start working. |
| `a_change` | (one-way) waits for new source text before the next round. |

*Start with: Target* skips the first source phase of round 1.

`transfer(src, dest, round)` is the only code that changes anything on screen:
1. In Live, `wait_user_idle()` waits until you have left the keyboard and mouse alone.
2. `look(src)` and `pick_source_text` (copy via the Copy button, or read the UIA text). The clipboard is snapshotted first.
3. `check_text`: empty, `max_chars`, *must match* regex, same-text hash (SHA-1, keyed `profile_id:dest`), and the secret check. *Allow this text once* passes the hash of one text through.
4. If `privacy.save_full_text`, save the text to `logs\rounds\<timestamp>_r<n>_to_<dest>.txt`; log its length (and its first line only if `privacy.log_text_preview`).
5. `look(dest)`: refuse if busy; `guard()` re-checks stop-text banners.
6. `uia.paste_text` then `uia.send_enter`, each with its own verification. In Step mode each calls `confirm()` first, which publishes `Relay.awaiting` (action, target title, size, preview, message box) for the run bar and registers the confirm key until answered. After the confirmation the window is brought to the front and the message box checked **again**. `Relay.progress` records taken / pasted / entered (`"maybe"` while a keystroke is in flight) for the halt report.
7. Store the new hash in memory and in `logs\state.json`; restore the clipboard snapshot (`privacy.restore_clipboard`).

In **dry-run**, `run_session` calls `rehearse()` (one read-only look at both windows; fills `Relay.rehearsal` with the preview text and `verdicts()` for the GUI's Dry-run result) and then `watch()` (state changes only). Neither touches the clipboard or sends input. The Target check and **Test this profile** use the same `rehearse()` through `dialogs.read_only_check`.

Any problem raises `uia.Halt(msg, code)`; `run_session` catches it, logs `HALT: <reason>`, keeps it in `relay.halt` and returns the reason. The GUI turns the code into the plain halt report with `messages.explain`. Unexpected exceptions are logged with a traceback and halt with code `internal`.

### Choosing and pinning windows
`locate(role)` calls `detect.find_windows`. With no match it halts `not_found`. With several matches it halts `ambiguous` in Step and Live (Dry-run watches the biggest and says so). The Target check passes the chosen handles as `pins`; otherwise the first located window is pinned. On every later look a pinned window must still exist (`target_closed`) and still match the profile's title and program (`target_changed`).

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
`paste_text`: foreground the window, find the composer, refuse if it already has text, wait for the Step confirmation, foreground again and re-check the composer, put the relay text on the clipboard (marked to stay out of clipboard history, cloud clipboard and clipboard monitors), set focus, check the window still has the foreground and the box has keyboard focus, send Ctrl+V, then poll for the text (or, as a second opinion, the blue-button state) to appear. If it does not, the optional `ValuePattern.SetValue` fallback runs and is verified the same way.

`send_enter`: Step confirmation, foreground (and focus) re-check, `{ENTER}`, then poll until the composer is empty (= sent). Anything else halts.

## Threads and events
- The **GUI thread** owns all Qt objects. The relay runs in a **worker thread** started by `Window.begin`; log lines cross over through `LogBridge` (a `logging.Handler` that emits a Qt signal), and a timer (`Window.tick`) polls `Relay.last_look`, `Relay.awaiting` and `Relay.progress` to update the panels and the run bar.
- The **hotkey thread** (`hotkeys.HotkeyManager`) owns a Win32 message queue. `register` / `unregister` / `probe` are posted to it with `PostThreadMessage`, so `RegisterHotKey` always runs on the thread that receives `WM_HOTKEY`; each call returns whether Windows granted the key. Stop and pause are registered when a run begins and released when it ends; the confirm key only while `Relay.awaiting` is set. Key presses only set `threading.Event`s: `ev_stop`, `ev_toggle` (pause / resume) and `ev_confirm`.
- The relay checks `ev_stop` and `ev_toggle` in `checkpoint()` and `sleep()`, and `ev_confirm` / `ev_skip` in `confirm()`. Pause never answers a prompt. A Halt unwinds to `run_session`.
- Dialog checks (Target check, Test this profile, Find parts) run in a `dialogs.Worker` thread with COM initialised, so the GUI stays responsive.
- Closing the window during a run asks first, then sets `ev_stop` and joins the worker for up to 3 seconds.
- A named mutex keeps a single CPR running; a second start brings the first window to the front.

## Theme and look
- **Tokens.** `assets/tokens.json` is the single source for colours, the type ramp, spacing, radii, sizes and motion. Colours are named roles per mode (`light`, `dark`, `highContrast`): surfaces (`base`, `layer`, `card`, `input`, `overlay`), strokes (`stroke`, `strokeStrong` for control edges), text (`text`, `text2`, `text3`, `disabled`), the brand primary (`primary`, `onPrimary`), status (`success`, `caution`, `critical`, `info`, `neutral` with `…Bg` backgrounds) and the run bar (`runBar`). The high-contrast map names Windows system colours (`Window`, `WindowText`, `Highlight`, `HighlightText`, `ButtonFace`, `ButtonText`, `GrayText`, `HotTrack`) and contains no brand colours. `pairs` lists the foreground / background pairs that the smoke tests check (4.5:1 for text, 3:1 for control edges).
- **Modes.** `theme.apply_theme(app, setting)` resolves `ui.theme` (`system` follows the Windows app mode, or `light` / `dark`); high contrast wins whenever Windows has it on (`SPI_GETHIGHCONTRAST`, colours from `GetSysColor`). It sets Qt's `windows11` style (Fusion elsewhere), `QStyleHints.setColorScheme`, the palette and the style sheet built from the tokens, then repaints every window and emits `theme.signals().changed`. A 2.5-second check and `colorSchemeChanged` pick up Windows changes while CPR runs. Nothing needs a restart. `CPR_THEME=light|dark|hc` overrides the mode for previews and screenshots (`hc` then uses the preview colours in `highContrastPreview`, or `highContrastWhitePreview` with `CPR_HC_PREVIEW=white`). Other screenshot dev aids: `CPR_TAB`, `CPR_SIZE`, `CPR_SCROLL` (scroll Settings to a section), `CPR_DIALOG` (+ `CPR_DLG_SIZE`, `CPR_ACK=1` to show the Target check switches on) and `CPR_DEMO=sysswitch` (captures before and after a simulated Windows light / dark change that goes through the normal 2.5-second check).
- **Roles, not colours.** Labels carry a `role` property (`theme.set_role`, `lab(…, color=Role)`) that the style sheet colours; painted widgets read `theme.T` when they paint. `gui.py`, `dialogs.py` and `hud.py` contain no colour values (a smoke test checks this).
- **Brand.** Navy (`#0A1F44`) and gold (`#C9A259`) appear only in the header mark, the one primary button per view (`GoldButton(kind="primary")`: navy with white text in Light, gold with dark text in Dark, `Highlight` in high contrast) and the run bar (`brand=True` widgets, gold on navy glass). Red (`kind="danger"`) is for Stop and for destructive actions that also ask to confirm.
- **Logo.** `assets/logo_light.png`, `logo_dark.png` and `logo_mono.png` are recoloured from `assets/relay_logo.jpg` by `tools/make_logo_variants.py` (same design: gold ring and spikes, icon and outer ring are separated by colour and position, then recoloured; the outer field is made transparent). `theme.LogoMark` paints `theme.logo_pixmap(px)` for the current mode on every paint, so it swaps with the theme: Light uses the navy variant, Dark and the run bar (`brand=True`) the gold-on-navy one, and high contrast tints the one-colour mask with the text colour. `theme.app_icon()` builds the window and taskbar icon from the variant that suits the Windows taskbar (`SystemUsesLightTheme`, or high contrast) and `apply_app_icon` re-applies it when that changes (the tray icon follows through `signals().icon`). The exe icon (`relay_icon.ico`) is fixed.
- **Status.** `success` (done), `caution` (busy / warning), `critical` (error) and `neutral` (idle) are used only for status and always with an icon and a word (`Pill`, `Steps`, `Badge`, `InfoBar`).
- **Type and icons.** Segoe UI Variable (Segoe UI on Windows 10; not bundled) on the ramp caption 12 / body 14 / body strong 14 / subtitle 20 / title 28 px, Semibold only for titles and section headers; Cascadia Mono for logs, paths, patterns and window titles. Icons are glyphs from the Windows icon font (Segoe Fluent Icons, or Segoe MDL2 Assets on Windows 10), drawn by `theme.draw_glyph`, with plain-text fallbacks; nothing is bundled.
- **Window chrome.** `theme.window_chrome` sets the title bar to the theme (`DWMWA_USE_IMMERSIVE_DARK_MODE`, caption colours), 8 px rounded corners (`DWMWA_WINDOW_CORNER_PREFERENCE`) and, for the main window on Windows 11 22H2 or later with transparency effects on, the Mica backdrop (`DWMWA_SYSTEMBACKDROP_TYPE`). In high contrast, on older Windows or with transparency off it falls back to the solid `base` colour.
- **Motion.** Hover fades take 83 ms and the run bar fades in over 167 ms; both are off when Windows *Animation effects* is off (`SPI_GETCLIENTAREAANIMATION`) or **Reduce animations** is on.
- **Layout.** A 4 px grid (8 between buttons, 12 between a control and its label, 16 inside cards, 24 at dialog edges), 4 px corners on controls and cards, 8 px on windows and flyouts. Settings are `SettingsCard`s (icon, name, description, control on the right; the control moves below the text in a narrow window). `Responsive` rows stack the window panels and the run options below about 600 px, so the window works at its 640 × 480 minimum.

## Configuration and profiles
`config.json` holds general settings: `poll_interval_s`, `heartbeat_polls`, `pixel_check`, `waits`, `safety` (max rounds, max chars, secret check, user-activity wait, Live countdown), `privacy` (saving, log preview, retention, clipboard restore and exclusion), `ui` (first run, text size, theme, reduce motion, geometry, last profile), `uia`, `button` (colour bounds), `ocr`, `hotkeys` (stop, pause, confirm, optional start) and `paths`. Missing sections are filled from defaults in `relay.load_cfg`. Everything about *which windows* and *how to read them* lives in a profile ([PROFILES.md](PROFILES.md)). `profiles.compile_cfg` validates a profile and attaches it to the config as `cfg["profile"]`, `cfg["ep"]` (`a` and `b`) and `cfg["two_way"]`.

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
`CopyPasteRelay.spec` builds a one-file, windowed executable with PyInstaller, bundling Python, PySide6 (essentials only), the Windows Runtime projections used for OCR, OpenCV, NumPy, Pillow, pywin32, pywinauto, comtypes, the logo assets and `assets/tokens.json`. `config.json`, `profiles\` and `refs\` are deliberately **not** bundled so users can edit them. Paths in the spec are computed from the spec's location and the installed packages, so it builds from any checkout. See [RELEASING.md](RELEASING.md).

## Testing
`tests/test_smoke.py` needs no other app and runs in CI: imports, profile validation (including empty and match-everything patterns), computed *Tested*, duplicate / delete, hotkey parsing and config, the secret check and previews, the plain halt messages, engine behaviour with a simulated window list (ambiguity halt, pinning, *window changed*, the Step prompt payload, pause never confirming, Skip, Stop, the secret check and *allow once*), and offscreen GUI checks (every button focusable and named, title, minimum size, the run bar never taking focus, verb start buttons, unsaved-settings indicator and settings applied on Start), and theme checks: every token pair meets its contrast minimum in Light, Dark, high contrast and the run bar; high contrast uses no brand colours; switching Light → Dark recolours existing labels and the primary button live; the theme choice is saved in `config.json`; Start and Stop stay visible at 640 × 480; and the GUI modules contain no colour values. `tests/check_links.py` checks every relative Markdown link, case-sensitively.

`selftest.py` launches three fake windows (`selftest/fake_apps.ps1`), writes throw-away profiles and a config into `logs_selftest\`, and runs the real `Relay` against them. It covers: a full two-way live loop (two rounds) with a labelled box and Copy button; the stop-text hard stop; the same-text guard persisted across runs; a dry-run that sends nothing; the *must match* guard; a one-way relay with a text-stable source, after which the clipboard must be restored; a two-way relay with a text-stable source; refusing a pattern that matches two windows; and an in-process Step run whose two prompts must name the target window and preview the text, with the pause key pressed at each prompt to prove it doesn't confirm. It never touches a real app, but it uses the clipboard and needs an interactive desktop, so CI doesn't run it.

## Extending CPR
- **A new pairing:** write a profile (JSON); no code change.
- **A new way to read a reply:** add a mode name to `profiles.validate`, `dialogs.COPY_MODES` / `COPY_LABELS`, and a branch in `Relay.pick_source_text` backed by a function in `uia.py`.
- **A new way to judge done:** add a method to `validate`, `dialogs.BUSY_MODES` / `BUSY_LABELS`, and handle it in `Relay.look`.
- **A new guard:** add it to `Relay.check_text` (text guards) or `Relay.guard` (window guards) and raise `Halt(reason, code=…)`; add the code to `messages.TEXT` (plain title and body) and `messages.ACTIONS`, a case to `tests/test_smoke.py` or `selftest.py`, and a row to the [user guide](USER_GUIDE.md#safety-checks) and [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
