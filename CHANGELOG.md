# Changelog

All notable changes to **CPR — Copy-Paste Relay** are documented here.

## 0.4.1 — 2026-11-28

Generic wording in the app, docs and shipped example profile. Window matching stays in each user's own profile file.

- Default example profile is now `profiles/default_two_way.json` (**Two-way relay (example)**) with placeholder titles, not a real app setup
- GUI uses Source / Target wording (header, loop steps, start buttons); panels show the profile's own names, defaulting to "Source window" / "Target window"
- A local `profiles/my_relay.json` (gitignored) is used when present if no `--profile` is given
- Docs, comments, issue templates and reference-image filenames no longer name third-party products

## 0.4.0 — 2026-11-28

Profiles, a window picker and probe, and a custom logo.

- JSON profiles in `profiles/` — one-way or two-way
- GUI profile dropdown with New / Edit / Save; panels, loop steps and labels use the profile's window names
- `--profile NAME` (a file stem or a path to a `.json`)
- Window picker: visible top-level windows (title + program)
- Read-only UIA probe: candidate composers, Copy / Send / Stop buttons and message text, on-screen highlight, "use as..." actions
- Generic copy mode `last_text` and done fallback `text_stable` (unchanged text for N polls), plus optional stop-text / OCR banner
- Header, window, taskbar and exe icon use `assets/relay_logo.jpg` (multi-size `.ico`, slightly cropped to the ring for small sizes)
- Self-test covers two-way, one-way, text-stable, banner stop, same-text guard and the A→B regex, against fake windows only
- `capture_refs.py` reads the selected profile

## 0.3.0 — 2026-11-28

A single-file exe and a desktop GUI.

- PyInstaller one-file, windowed `CopyPasteRelay.exe` (theme assets bundled; `config.json` still read from the project folder)
- Desktop shortcuts for Live (`--live --autostart --max-rounds 10`) and Step (`--step --autostart --max-rounds 1`)
- PySide6 GUI: Relay / Settings / Log tabs, live status panels, loop tracker, F8 / F9, Start / Pause / Confirm / Stop
- `--cli` keeps the previous console mode; a windowed exe attaches a console when `--cli` is used

## 0.2.0 — 2026-11-27

A real copy / paste loop, driven by UI Automation, with the pixel busy/done check as a cross-check.

- pywinauto UIA: Copy-button invoke, composer `SetValue` / Ctrl+V, Enter to send
- Modes: `--dry-run` (default, read-only), `--step` (confirm every paste and Enter), `--live`
- Loop: wait until the source is done → copy its reply → paste into the target → wait until the target is done → copy that reply → paste back into the source
- Hard stops: missing window (retried), empty clipboard, same text twice, composer not empty, usage-limit banner, max rounds, **F9**
- Sent text saved under `logs/rounds/`
- F8 starts / pauses / confirms; F9 always stops

## 0.1.0 — 2026-11-27

A read-only detector, no clicking or typing.

- Find the source and target windows without focusing them
- PrintWindow capture, HSV detection of the round blue composer button, stop-square glyph vs idle, template match against `refs/`
- Windows OCR on the banner strip above the button
- Config file, F8 / F9 hotkeys, timestamped log at `logs/relay.log`
