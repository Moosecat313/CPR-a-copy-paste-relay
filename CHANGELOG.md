# Changelog

CPR — Copy-Paste Relay. The current published release is [v0.10.0](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.10.0), December 12, 2026. Earlier releases are historical source references. Full detailed entries and original references are preserved in the [pre-cleanup changelog](https://github.com/Moosecat313/CPR-a-copy-paste-relay/blob/4bf16295fd39c1c9e9c5534e2cbc5ba4dacee940/CHANGELOG.md). Version headings remain compatible with the build gate.

## [Unreleased]
- **Docs:** a new demo GIF at the top of the README shows the 0.10 home screen (pick, Preview, Start Live, the reply streaming in and landing). Screenshots refreshed; the house-style, responsible-use and releasing pages were merged into the safety page and CONTRIBUTING, and outdated screenshots and a screenshot helper script were removed.
- Small interface touches: a subtitle that does not fit is left out instead of being cut mid-word, and the run bar says "chat box".

## [0.10.0] - 2026-12-12
- **Step rail home screen:** A visible rail (Pick → Check → Preview → Live) shows your current step and what comes next. A banner names the one next action in plain words. The main button always matches the step.
- **App A and App B cards:** Each card has a large letter tile, a "Pick window" button, "Look again", and a menu offering mouse-pick or list-choose. The card you need next is outlined in gold and labelled "Start here".
- **Direction selector:** Three buttons (A to B, both ways, B to A) with a sentence below explaining who copies and who pastes.
- **Safety chips:** Chips under the cards show ask-before-paste status, round count, stop key, and that data stays on this PC. Click any chip to change it.
- **New visual style:** Black background, graphite cards, gold for the next step, green for ready, red only for stop and errors (always paired with a symbol). Replaces the six-colour palette. Contrast meets 4.5:1 for text and 3:1 for edges; system high contrast is respected.
- **Outline icon set:** Open-source ISC-licensed icons drawn at build time into built-in masks; no new runtime dependency.
- **Settings > Names:** Rename App A and App B (label only; window detection unchanged) and set the title bar text. Status appends after it, e.g. "My Relay, Ready to preview".
- **Opacity slider:** Available on the main screen; minimum keeps text readable. CPR's own title bar has no icon; the taskbar keeps CPR's icon.
- **Safety check replaces Target check:** Opens with a plain summary (from, into, ask, stop key) above details. Errors start with a cross; a stop shows a red card listing what was and wasn't done.
- **Stop button always visible:** It never moves and is disabled when nothing runs. "Chat box" is used everywhere instead of "message box".
- **Safety unchanged:** Dry-run default, Ask before each paste on for new connections, max rounds, the stop key, pause on user activity, the Safety check, and Live locked until a Preview works all stay exactly as before.

## [0.9.1] - 2026-12-12
- **New OCR copy mode:** A new copy mode (`ocr`) lets CPR read reply text from a window region as an image, useful for apps that don't expose their text directly. You define the area with `copy.ocr_region` (left, top, right, bottom as fractions) and can optionally set `copy.ocr_start_regex` to skip lines before the last match. The chat box area is always excluded so its blinking caret never triggers a false change.
- **Bundled offline OCR engine:** CPR now ships an optional built-in OCR engine alongside the Windows system engine. Set `ocr.engine` to `"bundled"` to use it, `"system"` (the default) for Windows OCR, or `"auto"` to fall back to the bundled engine when Windows has none. It runs entirely on the CPU with no network access, and its English language file is included inside CPR. If the chosen engine fails to load, CPR automatically uses the other. The executable grows by about 25 MB.
- **Spot reading for speed:** The reply area and banner strip are now cut into bands of text. Only bands that actually changed are re-read; unchanged bands reuse their previous result. The log reports how many parts were read again and how many were reused. The "still changing" signal uses a cheap picture fingerprint rather than full OCR.
- **Two-way timing fix:** CPR now enforces one turn at a time. After sending into a window it waits `waits.turn_cooldown_s` (default 1.5 s) so the app's copy of the message appears first. A reply counts only when the window shows busy or its newest message is new and not CPR's own. Fast replies that finish before CPR detects the busy state no longer time out. An echo check prevents CPR from relaying its own message back, and the two directions can never fire simultaneously. After the last round, CPR no longer waits for a next reply.
- **Adaptive settle wait:** The settle wait now learns per window. With `waits.settle_auto` on (the default), CPR observes pauses inside replies and sets the wait to the longest recent pause × 1.25 + 0.25 s, clamped between `waits.settle_s` (default 1 s) and `waits.settle_max_s` (default 10 s). Learned values are stored in `logs/settle.json`. Set `settle_auto` to false to pin the old fixed value.
- **New tests:** Unit tests cover spot reading, the turn token, and settle learning (`tests/test_091.py`). A fake-window regression test (`selftest_detect.py`) checks the fast reply race, slow reply after the echo, and a reply painted as pixels read with the bundled engine. The streaming fake window gained an auto-reply mode and a painted (pixels only) mode.
- **Safety unchanged:** Dry-run default, ask-before-paste, max rounds, pause on user activity, and every other guard work exactly as before. Nothing is sent anywhere.

## [0.9.0] - 2026-12-12

- **License:** CPR is now open source under the Apache License, Version 2.0 (`LICENSE`, `NOTICE`).
- **Chat box first:** with no name set, the chat box is the lowest visible edit box in the window, so a search box at the top is never chosen. A reply is taken only after it has stopped changing; just before taking it CPR reads it again (`waits.settle_s`, default 1 s) and, if it changed (a pause mid-reply), waits for it to finish again. New per-window setting `busy.text_stable_s` sets how long the text must stay unchanged, in seconds.
- New regression test on a self-made streaming chat window (reply in small chunks with a long pause in the middle, a decoy search box at the top): the reply is taken only when complete and never sent twice.
- New docs: chat-box relay guide, configuration reference, safety model, quickstart in the README, and a security report.
- Detection works at any display scale: the send-button size limits and the banner strip widen with the window's scale (never narrower than at 100 %), and a reference picture taken at one scale is also compared resized to the button found now.
- A window that can't be captured (minimised, or not drawing) now reads as unknown with the reason, never as a picture of nothing. Reference pictures are read once and cached until they change.
- The clipboard is put back only if it still holds what CPR put there: anything you copy while CPR works is never overwritten.
- Copy waits until the app has finished writing the clipboard; bringing a window forward gets one more try before CPR stops; a window that is busy or just closed no longer breaks a read.
- Same-text check: a text that differs only in line endings or spaces counts as the same; a send CPR couldn't confirm is remembered too, so it is never sent twice. The last-sent file is written safely and a damaged one no longer stops CPR from starting.
- Clearer log: each state change says why (reference scores, button shape, or why the picture couldn't be read).

## [0.8.2] - 2026-12-05

- **Cable-first Home:** choose two windows, read the direction at a glance, and follow one main action. The cable stacks vertically in a narrow window.
- **Preview before Live:** Home reports whether the connection is ready and confirms nothing was sent. The existing Target check still requires approval before Live starts.
- **Less clutter:** run controls show while a relay is active. Connection options keep profiles and other advanced setup off the main path.
- **Shared house style v1.1:** shared icons and semantic red, CPR's yellow accent, visible keyboard focus, explicit safety labels and Windows contrast support.

## [0.8.1] - 2026-12-04

- Smaller download: the executable is about 8.7 MB instead of about 19.1 MB, with the same behaviour and every safety check unchanged. It also starts a little faster and uses about 10 MB less memory.
- UI Automation now goes straight through comtypes, and the clipboard, focus, keys and clicks through the same Windows calls via ctypes, so pywin32 (with its MFC runtime) and pywinauto are no longer needed. Reads and clipboard behaviour were checked identical on the test windows.
- The build leaves out what CPR never uses: unused standard-library parts (OpenSSL included; CPR has no network code), Tcl/Tk time-zone and demo data and encodings that are never a Windows system code page, the unused Windows Runtime Globalization projection, type stubs and package metadata, and the C runtime copies that Windows 10/11 already supply.
- Packaging self-check for testers: `CPR_SELFCHECK=<result file>` runs the read-only pieces a trimmed build could lose (UI Automation, clipboard read, Tk, OCR, hashing) and exits.
- CPR's red is now `#FF5555`, a lighter red that reads better on black (6.7:1). Red text on dark grey is used only large or bold; red never carries meaning alone (errors keep their ✗).
- The preview panel is now one status line with a folded **Preview details** button (mouse or keyboard). Anything unresolved stays visible without unfolding.
- Bigger window-select buttons (pick with the mouse, choose from a list) on the App A and App B cards; they still fit at 640×480 and 150 % scaling.
- While you set up a connection, CPR outlines the message box it found in each app in gold (dashed for candidates while it asks which one). The outline is click-through, never takes focus, follows the window, is not kept on top and clears when the relay starts, the window changes or closes, you switch connections or CPR exits. Setting: **Settings › Display › Outline message boxes while setting up** (on by default).

## [0.8.0] - 2026-12-04

- Effortless connections: home screen with App A, direction (A → B, B → A, two-way) and App B, and one primary button naming the next step; no profile needed before picking windows; tabs replaced by header icons.
- Automatic read-only discovery on each pick; when ambiguous CPR asks only that choice; stale results for a replaced window are dropped. New or changed connections drop the preview and keep Ask before each paste and Enter on.
- B → A via an optional profile `flow` field (older profiles load unchanged); saved connections list with apps, direction, last use, tested scope and current readiness; reopening rechecks and never starts; `last_ok` is recorded, never a Live permission.
- Self-drawn icon set (no font, emoji or library) with tooltips also on keyboard focus; safety-critical controls keep their words. Opacity slider; CPR stays behind your apps while it works and comes forward when it needs you.
- Fixes: a receive-only side uses the Stop-button busy check; no gap between a run ending and the window showing it; no Ready claim before windows are chosen; nothing cut off at 640 × 480 / 150 %. Screen-reader exposure of drawn controls remains a tkinter limitation.

## [0.7.0] - 2026-12-04

- Migrated from the large third-party GUI toolkit to tkinter/ttk and plain-Python/ctypes detection and PNG handling. Reported executable reduction from about 106 MB to about 18 MB; published executable 19,081,907 bytes.
- High contrast only: six-colour monochrome-friendly palette, system contrast colours, pixel-aligned black/white icons, visible focus and 640 × 480 minimum size. Removed Light/Dark/System picker, Mica, themed logos and tray icon; taskbar flashes when waiting or halted.
- Mouse picker captures exact title and program; keyboard list remains. Step merged into Live with optional Ask before paste and Enter; legacy `--step` still works.
- Wait for user, configured handoffs, Pause/Continue, separate F7 confirm and F8 pause, never click unknown controls. Bundled guides and local Help with online fallback.
- Added smoke checks for palette contrast, keyboard/run bar, picker, Ask/wait/handoff/pause, PNG and help; fake-window self-test extended. Screen-reader announcements and accessible names on drawn controls reduced by tkinter migration; broader accessibility remains a limitation.

## [0.6.0] - 2026-11-28

- Windows house style, theme tokens, settings cards, text scaling, native high contrast, responsive 640 × 480 layout and theme-aware logos. Earlier theme and Mica approach superseded by 0.7.0; relay engine unchanged for this visual milestone.

## [0.5.0] - 2026-11-28

- Target check with preview and explicit selection, pinned windows, non-activating run bar, plain-language halt report and dry-run result.
- First-run setup, profile editing/management, computed Tested status, verified hotkeys, clipboard restoration, secret checks and privacy safeguards. Retained read-only default and guarded Live operation.

## [0.4.1] - 2026-11-28

- Generic Source/Target naming, placeholder example profile, private gitignored working profile and removal of third-party-specific examples.

## [0.4.0] - 2026-11-28

- JSON profiles for one/two-way operation, window picker, read-only UIA discovery, last-text/text-stable methods, optional OCR/banner stop and broader fake-window self-test.

## [0.3.0] - 2026-11-28

- Single-file PyInstaller Windows desktop, Relay/Settings/Log tabs, status and control dock. CLI retained.

## [0.2.0] - 2026-11-27

- Guarded UI Automation copy/paste/send loop, dry-run/step/live, stop and repeat/size/target protections, two-way relay, local logs.

## [0.1.0] - 2026-11-27

- Read-only window/pixel detection, template matching, optional Windows OCR, configuration, hotkeys and local logging.

[Unreleased]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/compare/v0.10.0...HEAD
[0.10.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.10.0
[0.9.1]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/a2f4fdd4978713e6803245d4368091eede2d3657
[0.9.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/69958b5699d3b626941df9ddc6d97ff8d3f2c313
[0.8.2]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/78de8ae
[0.8.1]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/6e4030574b60b6500f351ba32a9a8d6881383ca7
[0.8.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/27263fde0c8369fc01063bd7c32e55d09ec8e0a6
[0.7.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/2eb01c32ca458882dad4c16326a3c4bdd8639fa6
[0.6.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/667da4edd19f03fe7fdce8501835901243a091d5
[0.5.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/compare/a96179725f14ed618132c9afd15b04d5a7802cc2...3befbcf31df06723afa735acb595b4f7f3301c37
[0.4.1]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/a96179725f14ed618132c9afd15b04d5a7802cc2
