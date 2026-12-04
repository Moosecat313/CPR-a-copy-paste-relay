# Changelog

All notable changes to CPR — Copy-Paste Relay are documented here. Only the latest release (0.6.0) is published (0.7.0 is not released yet); older entries are kept as history, and their links point at the source code of that version. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.7.0] - 2026-12-04

A smaller, simpler CPR. The app is now high contrast only, the window is drawn with tkinter (part of Python) instead of a large third-party GUI toolkit, and image detection is plain Python, so the exe is much smaller. Step mode is merged into Live, and CPR can now wait for you when an app needs a click.

### Added
- **Pick with mouse.** Next to each window (Source A and Target B) in the main view, the profile editor and the setup guide. CPR hides itself and shows a crosshair. The window under the pointer gets a yellow outline and a tooltip with its title and program. Click to choose it; Esc or a right-click cancels. The pick saves the exact title and the program name, never a match-everything pattern, then shows how many windows match ("✓ Matches 1 window"). Choose from list… does the same with the keyboard; the mouse picker is optional.
- **Ask me before each paste** (On / Off switch on the Relay tab, saved in `config.json` as `run.ask_before_paste`). On gives the old Step behaviour: you confirm every paste and every Enter on the run bar.
- **Wait for me when I need to click something** (On / Off, saved per profile as `wait_for_me`, on by default). When an app doesn't show it is finished in time, CPR waits for you instead of stopping. The run bar says *Waiting for you: do the action in <window>, then press Continue (F7)*, with **Continue**, **Skip** and **Stop**.
- **Hand off to me** (profile editor, per window): *Never*, *Before CPR pastes here* or *After CPR sends here*, with a note on what to do. CPR waits for Continue at that point and never clicks for you.
- **Pause and Continue.** Pause a running Live run with the pause key (F8) or the run bar, use your windows freely, then press Continue (the confirm key, F7, or the button). F7 is registered only while CPR waits for you.
- **Bundled guides.** The release zip includes `docs\`. Help opens the local guide when it is there and the online guide on GitHub otherwise; *Open guides folder* falls back to the online docs folder.
- Smoke tests for the palette (at most 6 colours, grey values at least 40 apart, every text pair 4.5:1 and control edge 3:1, also with the Windows high contrast colours), the mouse picker match (exact title + program, no wildcard), Ask / Wait for me / hand-off / pause and Continue in the engine, the local / online Help fallback, the PNG reader and the tkinter window (keyboard focus, run bar never takes focus, Stop is the largest run bar button, Start and Stop visible at 640 × 480, no hard-coded colours). The self-test adds a hand-off run, a timeout hand-off and a mouse pick on a fake window.

### Changed
- **High contrast only.** Light, Dark and the Mica backdrop are gone. CPR uses six colours chosen to stay apart in grey, so it reads on a monochrome display, and every state also has a symbol or a word (✓ ⚠ ✗ ○, On / Off), never colour alone:

  | Colour | Hex | Grey (0–255) | Used for |
  |---|---|---|---|
  | Black | `#000000` | 0 | background, text on fills |
  | Dark grey | `#333333` | 51 | hover, disabled borders, meter track |
  | Red | `#FF3B30` | 116 | Stop only, and errors (with ✗) |
  | Light grey | `#A3A3A3` | 163 | secondary text, borders |
  | Yellow | `#FFD60A` | 203 | focus ring, selected segment, warnings (with ⚠), the waiting prompt |
  | White | `#FFFFFF` | 255 | text, the primary button, the logo |

  When Windows high contrast is on, CPR uses your Windows colours instead. The logo is the one-colour version in the text colour.
- **New icons in the palette:** the exe, window, taskbar and Desktop shortcut icon is white on a black disc, with no gradient or gold, in 16, 20, 24, 32, 40, 48, 64 and 256 px. Up to 64 px it is a simplified, pixel-aligned design (ring, compass points, clipboard and page) so it stays crisp; every size reads the same in colour, greyscale and 1-bit monochrome. The header and run bar logos use the same small design in the text colour.
- **New look in tkinter / ttk:** flat buttons with a 2 px yellow focus ring, 1 px card borders, 4 / 8 px spacing, segmented selectors, On / Off switches, Unicode symbols and the system font with a type scale. Minimum window 640 × 480.
- **Modes:** *Dry-run* (safe preview) and *Live* (the main Start). `--step` still works: it means `--live --ask`. A profile is marked tested after a Live round with Ask me before each paste on.
- **Smaller exe:** about 18 MB instead of about 106 MB. The large GUI toolkit and the image libraries are no longer used. Screen capture, the round-button check, the template match and the PNG files are done in plain Python with ctypes. The detection gives the same results as before on the test images.

### Removed
- The Light / Dark / System theme choice, Mica and rounded corners, and the themed logo variants and their files (`logo_dark.png`, `logo_light.png`, `relay_logo_header.png`; `ui.theme` and `ui.mica` in `config.json` are ignored).
- The tray icon (tkinter has none). When CPR stops with a problem or waits for you, its taskbar button flashes instead.
- Screen-reader announcements and accessible names on CPR's own drawn controls are reduced: tkinter doesn't expose them to screen readers the way the old toolkit did. Every control still has visible text and works from the keyboard.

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
- GUI: Relay / Settings / Log tabs, live status panels, loop tracker, F8 / F9, Start / Pause / Confirm / Stop.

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

[Unreleased]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.7.0
[0.6.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/667da4edd19f03fe7fdce8501835901243a091d5
[0.5.0]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/compare/a96179725f14ed618132c9afd15b04d5a7802cc2...3befbcf31df06723afa735acb595b4f7f3301c37
[0.4.1]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/a96179725f14ed618132c9afd15b04d5a7802cc2
