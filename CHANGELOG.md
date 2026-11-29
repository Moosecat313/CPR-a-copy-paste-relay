# Changelog

All notable changes to CPR — Copy-Paste Relay are documented here. Only the latest release (0.6.0) is published; older entries are kept as history, and their links point at the source code of that version. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Documentation
- README, user guide, privacy, threat model, security, contributing, releasing and the issue / pull request templates checked against 0.6.0: run bar Step prompt buttons (*Paste* / *Send*), Relay tab and dock layout, the ⋯ menu, editor tabs, the Display settings section, the themed logo, hotkey rules and every command-line flag (including `--screenshot`).
- New screenshots from 0.6.0: Light, Dark and high contrast, Settings, Display settings, Target check, run bar, profile editor and the logo variants.
- Changelog links for the unpublished 0.5.0 and 0.4.1 releases now point at the source history instead of deleted release pages.

## [0.6.0] - 2026-11-28

A look-and-feel release: CPR now follows the house style for small Windows utilities. It looks like a native Windows 11 app, follows the Windows light / dark mode and high contrast, and works in a 640 × 480 window. The relay engine is unchanged.

### Added
- **Themes:** *System* (default, follows Windows), *Light* and *Dark* in **Settings › Display › App theme**. Switching applies instantly, with no restart, and is saved in `config.json` (`ui.theme`).
- **High contrast:** when Windows high contrast is on, every surface, text, button, focus ring and the run bar uses your Windows system colours only. CPR switches as soon as you turn it on or off.
- **Design tokens** in `assets/tokens.json`: colour roles per mode, the type ramp, spacing, corner radii, sizes and motion. The theme is built from this file.
- **Mica backdrop** and rounded corners on Windows 11 22H2 or later. Title bars follow the theme. A solid background is used in high contrast, on older Windows or when transparency effects are off.
- **Themed logo.** The logo now has a variant for each mode, recoloured from the original (same design and outline), so it never sits on the wrong background:
  - Dark: the gold-on-navy original, with the outer field faded out (no square or hard edge)
  - Light: navy ring and icon with dark-gold accents on a transparent background
  - high contrast: one colour, your Windows text colour, on a transparent background

  It appears in the header, the About window, the setup guide and the run bar (gold on navy there; click it to bring the main window back), and swaps the moment the theme changes. The window and taskbar icon follow the Windows light / dark taskbar and high contrast; the exe icon is unchanged. `tools/make_logo_variants.py` rebuilds the variants and `tools/logo_sheet.py` draws them side by side.
- **Reduce animations** (Settings › Display). CPR's short fades (83 ms hover, 167 ms run bar) are also off when *Animation effects* is off in Windows.
- **Settings cards:** each setting has an icon, a name, a one-line description and its control on the right. Each section has **Reset to defaults…**, which asks first. **Save as defaults** and **Revert…** stay visible below the list.
- Smoke tests for the theme:
  - every text pair is at least 4.5:1 and every control edge 3:1, in Light, Dark, high contrast and the run bar
  - high contrast uses no brand colours
  - a live Light → Dark switch recolours labels and the primary button
  - the theme choice persists
  - Start and Stop stay visible at 640 × 480
  - no colour values in `gui.py`, `dialogs.py` or `hud.py`
  - the review polish: Max rounds above the fold at 900 × 811, the run-bar status ellipsis, the pinned Target check switch, the high contrast Stop and disabled buttons, outline chips, the status icon and On / Off text; high contrast White passes the contrast pairs too
  - the logo: one text-coloured colour in high contrast, transparent corners, the right variant per mode and on the run bar, a live swap in the header

### Changed
- **Neutral surfaces with brand accents.** Navy and gold now mark only:
  - the CPR mark in the header
  - the one primary button per view: navy with white text in Light, gold with dark text in Dark, the Highlight colour in high contrast
  - the floating run bar, which keeps its gold-on-navy glass
- **Status colours are used only for status, and always with an icon and a word.**
  - green: finished
  - amber: working or warning (the active loop step is amber instead of gold)
  - red: errors and Stop
  - grey: idle
- **The Start buttons:**
  - **Start Live** is the primary button, no longer red.
  - **Start** comes first in the control dock.
  - **Save as defaults** is a normal button, because Start is the one primary button in the main window.
- **Type:** Segoe UI Variable (Segoe UI on Windows 10) on a fixed ramp: caption 12, body 14, subtitle 20 and title 28 px.
  - Semibold is used only for titles and section headers; there is no bold.
  - Text is in sentence case: *Finished*, *Working*, *Not found*, *Dry-run*.
  - Cascadia Mono is used for the log, file paths, patterns and window titles.
  - The header no longer uses a serif font.
- **Icons:** glyphs from the Windows icon font (Segoe Fluent Icons, or Segoe MDL2 Assets on Windows 10), drawn in the text colour, with plain-text fallbacks. No icon files are bundled.
- **Focus ring:** a 2-pixel ring in the text colour with a 1-pixel inner ring in the surface colour, on every control.
- **Spacing and shape:** a 4 px grid, 4 px corners on controls and cards, and 8 px corners on windows, menus and the run bar.
- **Small windows:**
  - The minimum window size is now 640 × 480 (was 760 × 560).
  - Below about 600 px, the window panels, the run options and the Target check sides stack.
  - The control dock and the dialog buttons stay visible, also at 150 % display scaling.
- **Run bar:**
  - **Stop** is the largest button and is shown in every theme.
  - The bar fades in unless animations are off.
  - The mode badge reads *Live* / *Step* / *Dry-run* with an icon.
- Previews of the text to send (Target check, profile editor test, run bar) are boxed mono text in theme colours.
- The stop-key warning is now an inline warning bar.
- **Polish from the UX review:**
  - The Run settings (Mode, Start with, Max rounds) now come right after the two window cards, so they are above the fold at the default window size; Loop follows.
  - The run bar's status line is cut with "…" instead of mid-word, with the full sentence in its tooltip.
  - In the Target check, the untested-profile and Stop button switches sit just above the buttons, next to the *To start: …* line, so they are visible at 640 × 480.
  - High contrast: **Stop** has the Highlight fill and a thicker edge, so it differs from Pause and Details; disabled buttons have no fill and a dashed GrayText edge.
  - The chosen Mode and Start with options are an outline with a check and an accent bar, not a filled button; Start is the only filled button.
  - The status line under Start has an icon (done, warning, error or info) as well as colour and words.
  - Switches show **On** / **Off** beside them, like Windows settings.
  - The title bar and Mica tint follow a live theme switch straight away.

### Removed
- Hard-coded colours in the GUI code, and the glass sheen on buttons and in-page cards.


## [0.5.0] - 2026-11-28

A usability and safety release, based on a full UX review. The headline: CPR now shows you exactly which windows will get text, and what the text is, before it types anything.

### Added
- **Target check** before every Step or Live run (also from shortcuts with `--autostart`): full window title and program per side with an on-screen outline, a forced choice when more than one window matches, the message box, a preview of the next text and its checks, the run settings, and switches to acknowledge an untested profile or an unavailable stop key. *Cancel* is the default; the start button says *Start Step run* or *Start Live*.
- **Window pinning:** the confirmed windows are kept for the whole run; if one closes, stops matching or belongs to another program, the run stops (*The window changed* / *The window was closed*). In Step and Live, CPR halts instead of guessing between two matching windows.
- **Floating run bar:** always on top and never takes focus; shows the mode, round and current action with Pause and Stop; in Step mode it asks *Paste into "‹window›"?* / *Press Enter in "‹window›"?* with a preview and Confirm / Skip / Stop; counts down 5 seconds (with Cancel) before an auto-started Live run. Taskbar flash, tray message and screen-reader announcements when CPR stops or needs you.
- **Halt report** in plain words: what happened, what CPR did and didn't do (took the text / pasted / pressed Enter, with "?" when unsure), and buttons for the next step (*Open the text*, *Allow this text once*, *Choose the window*, *Edit profile*, *Copy details*). Pressing Stop reports whether anything was pasted or sent.
- **Dry-run result:** the text that would be sent (first 300 characters), its size, the target and whether each check passes. Panels show when each window was last looked at.
- **First-run setup guide** (five steps: pick source, pick target, find the parts automatically, save, Dry-run).
- **Profile editor:** Source / Target / Checks tabs, plain labels with explanations, basic and advanced fields, a live *matches N windows* count under each window pattern, **Test this profile** (read-only) and Save / Cancel that stay visible.
- **Profile management:** Duplicate, Rename, Delete (recoverable from `profiles/.deleted/`), Import, Export, Restore the example profile. The last used profile is remembered.
- **Computed *Tested*:** set automatically after a full Step round and cleared when the windows or message-box settings change (`tested_info` with a fingerprint). The manual Tested switch is gone.
- **Secret check:** stops text that looks like a private key, a password or token assignment, an access key or a card number (Settings › Safety; *Allow this text once* for false alarms).
- **Clipboard care:** your clipboard text is put back after each transfer (or the clipboard is emptied if it held no text); relayed text is kept out of clipboard history, cloud clipboard and clipboard monitors.
- **Live waits while you use the PC** (keyboard or mouse), so CPR's keystrokes don't collide with yours.
- **Privacy settings:** save relayed texts or not, delete them after N days (default 30), write the first line of each text to the log or not (default off), *Delete saved texts now*. `relay.log` rotates at 2 MB (three old files). The Log tab hides window titles and text unless you show them, and **Copy log for sharing** copies a redacted log.
- **Settings tab:** Timing, Safety (must-match checks for both directions), Hotkeys, Privacy, Advanced and Display (text size 100–150 %). Changes apply to the next Start; a dot on the tab marks unsaved changes; **Save as defaults** and **Revert**.
- **Keyboard and accessibility:** every control is reachable with Tab and has a visible focus ring, an accessible name and a description; Alt+letter shortcuts, Ctrl+Enter to start, F1 for help, arrow keys in the mode buttons; standard tabs and number boxes; higher-contrast input borders and larger text.
- **About** dialog (version, keyboard shortcuts, hotkey status, file locations), Help (F1), a **⋯** menu, `--version`, and a single running instance (starting CPR again brings the open window forward).
- Self-test scenarios for refusing an ambiguous window, restoring the clipboard, and a Step run whose prompts must name the target window and preview the text (with the pause key pressed at each prompt to prove it doesn't confirm). Smoke tests for all of the above, including offscreen GUI checks for keyboard access. A documentation link check in CI.
- `message_item_regex` profile field (*Other buttons that mark a message*) for telling a current stop message from old history.

### Changed
- **Hotkeys are verified and only held while needed.** Stop (F9) and pause (F8) are registered when a run starts and released when it ends; CPR checks that Windows granted each key and warns (header, Target check, run bar) when the stop key is taken by another program. **Confirm is now a separate key (F7)**, registered only while a Step prompt waits; **pause never confirms**. An optional start key (off by default) opens the Target check. Keys are configurable (`hotkeys.stop`, `pause`, `confirm`, `start`; the old `start_pause` key is still read) and Settings has *Test the stop key*.
- **Step prompts re-check before acting:** after you confirm, CPR brings the target to the front and checks its message box again before pasting or pressing Enter.
- **New profiles start with no window chosen** (no more match-everything default), and a pattern that matches every window is refused unless a program filter is set. Program matching is case-insensitive; CPR's own windows are never matched.
- A window must be seen *finished* on two looks in a row before CPR acts (the first look no longer counts as stable), so a reply still being written at Start isn't taken half-done.
- After a halt (other than your own Stop) the mode returns to Dry-run.
- Plain-language messages everywhere: halts, panels, buttons (*Find parts automatically…*, *Message box*, *Where to read the reply*, *How CPR knows it has finished*), with technical detail behind *Details*.
- Main window: smaller minimum size (fits 1366×768), scrollable tabs, a pinned control dock with Stop / Start (named after the mode) / Pause / Confirm, a compact header, remembered size and position. Dialogs are resizable and always fit on the screen.
- The navy and gold look is unchanged; focus rings, disabled states and the tab bar were redrawn to match it.
- Closing CPR during a run asks first.
- `config.json`: new `safety` keys (`sensitive_guard`, `pause_on_user_activity`, `autostart_countdown_s`), new `privacy` and `ui` sections, `hotkeys` reworked; `worked_regex` removed. Missing keys fall back to defaults.
- Code split into `theme.py`, `hud.py`, `dialogs.py`, `hotkeys.py`, `guards.py`, `messages.py` and `version.py`; `gui.py` is now the main window only.
- The self-test's fake apps find their output folder relative to the script, and the engine no longer falls back to a developer-specific project folder.

### Removed
- The manual *Tested* switch in the profile editor (replaced by the computed status).
- The app-specific "worked for" message-item rule; profiles can set `message_item_regex` instead.

### Earlier changes since 0.4.1

#### Added
- **Documentation set:** [user guide](docs/USER_GUIDE.md), [troubleshooting](docs/TROUBLESHOOTING.md), [architecture](docs/ARCHITECTURE.md), [privacy and data handling](docs/PRIVACY.md), [responsible use](docs/RESPONSIBLE_USE.md), [STRIDE threat model](docs/THREAT_MODEL.md), [releasing](docs/RELEASING.md), [contributing](CONTRIBUTING.md) and a [security policy](SECURITY.md). The README now follows the same layout as the author's other apps (architecture diagram, design decisions, security summary, install with SHA-256 check, FAQ).
- **Smoke tests** (`tests/test_smoke.py`): imports, profile validation and normalisation, preferred-profile lookup and config compilation. They need no other app and run in CI.
- **CI:** secret scan over the full git history (gitleaks, checksum-verified), compile + pyflakes + smoke tests, dependency audit (pip-audit), PyInstaller build, release-layout zip check and `SHA256SUMS.txt` uploaded as a build artifact. All Actions are pinned to commit SHAs and workflows use least-privilege tokens.
- **CodeQL** (Python, `security-extended`) on push, pull requests and weekly; **Dependabot** for pip and GitHub Actions.
- Pull request template; bug-report and feature-request templates with environment, log and "never post conversation text" guidance; `.editorconfig`.
- Release zip (`CopyPasteRelay-<version>.zip`: exe, `config.json`, example profile, `refs\`, readme) so the download runs as unpacked.

#### Changed
- The project is now **All rights reserved** (Copyright © 2026 Chris Monoxide), matching the author's other products. The MIT `LICENSE` file has been removed; the release zip no longer includes a license file.
- `docs/profiles.md` is now [docs/PROFILES.md](docs/PROFILES.md) (validation section corrected); screenshots moved to `docs/screenshots/`.
- `CopyPasteRelay.spec` resolves its paths from the spec location and the installed packages, so the exe builds from any checkout and in CI.
- `requirements.txt` no longer lists `mss` and `pynput`, which the code never imported.
- Removed unused imports (`gui.py`, `detect.py`).

## [0.4.1] - 2026-11-28

### Changed
- Generic wording in the app, docs and shipped example profile. Window matching stays in each user's own profile file.
- Default example profile is now `profiles/default_two_way.json` (**Two-way relay (example)**) with placeholder titles, not a real app setup.
- The GUI uses Source / Target wording (header, loop steps, start buttons); panels show the profile's own names, defaulting to "Source window" / "Target window".
- A local `profiles/my_relay.json` (gitignored) is used when present if no `--profile` is given.
- Docs, comments, issue templates and reference-image filenames no longer name third-party products.

## [0.4.0] - 2026-11-28

### Added
- JSON profiles in `profiles/`, one-way or two-way; GUI profile dropdown with New / Edit / Save; panels, loop steps and labels use the profile's window names; `--profile NAME` (a file stem or a path to a `.json`).
- Window picker: visible top-level windows (title and program).
- Read-only UI Automation probe: candidate message boxes, Copy / Send / Stop buttons and message text, with an on-screen highlight and "use as…" actions.
- Generic copy mode `last_text` and done fallback `text_stable` (unchanged text for N polls), plus an optional stop-text / OCR banner.
- Header, window, taskbar and exe icon use `assets/relay_logo.jpg` (multi-size `.ico`, slightly cropped to the ring for small sizes).
- Self-test covers two-way, one-way, text-stable, banner stop, same-text guard and the A→B regex, against fake windows only.

### Changed
- `capture_refs.py` reads the selected profile.

## [0.3.0] - 2026-11-28

### Added
- PyInstaller one-file, windowed `CopyPasteRelay.exe` (theme assets bundled; `config.json` is still read from the project folder).
- Desktop shortcuts for Live (`--live --autostart --max-rounds 10`) and Step (`--step --autostart --max-rounds 1`).
- PySide6 GUI: Relay / Settings / Log tabs, live status panels, loop tracker, F8 / F9, Start / Pause / Confirm / Stop.

### Changed
- `--cli` keeps the previous console mode; the windowed exe attaches a console when `--cli` is used.

## [0.2.0] - 2026-11-27

### Added
- A real copy / paste loop driven by UI Automation (pywinauto): Copy-button invoke, message-box `SetValue` / Ctrl+V, Enter to send; the pixel busy/done check stays as a cross-check.
- Modes: `--dry-run` (default, read-only), `--step` (confirm every paste and Enter) and `--live`.
- Loop: wait until the source is done, copy its reply, paste into the target, wait until the target is done, copy that reply, paste back into the source.
- Hard stops: missing window, empty clipboard, same text twice, message box not empty, usage-limit banner, max rounds and **F9**.
- Sent text saved under `logs/rounds/`; F8 starts / pauses / confirms; F9 always stops.

## [0.1.0] - 2026-11-27

### Added
- A read-only detector: finds the source and target windows without focusing them; `PrintWindow` capture, HSV detection of the round blue send button, stop-square glyph vs idle, template match against `refs/`.
- Windows OCR on the banner strip above the button.
- Config file, F8 / F9 hotkeys and a timestamped log at `logs/relay.log`.

[Unreleased]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.6.0
[0.5.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/compare/a96179725f14ed618132c9afd15b04d5a7802cc2...3befbcf31df06723afa735acb595b4f7f3301c37
[0.4.1]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/a96179725f14ed618132c9afd15b04d5a7802cc2
