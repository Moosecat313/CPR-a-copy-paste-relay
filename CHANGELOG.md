# Changelog

All notable changes to CPR — Copy-Paste Relay are documented here. Only the latest release (0.4.1) is published; older entries are kept as history. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Documentation set:** [user guide](docs/USER_GUIDE.md), [troubleshooting](docs/TROUBLESHOOTING.md), [architecture](docs/ARCHITECTURE.md), [privacy and data handling](docs/PRIVACY.md), [responsible use](docs/RESPONSIBLE_USE.md), [STRIDE threat model](docs/THREAT_MODEL.md), [releasing](docs/RELEASING.md), [contributing](CONTRIBUTING.md) and a [security policy](SECURITY.md). The README now follows the same layout as the author's other apps (architecture diagram, design decisions, security summary, install with SHA-256 check, FAQ).
- **Smoke tests** (`tests/test_smoke.py`): imports, profile validation and normalisation, preferred-profile lookup and config compilation. They need no other app and run in CI.
- **CI:** secret scan over the full git history (gitleaks, checksum-verified), compile + pyflakes + smoke tests, dependency audit (pip-audit), PyInstaller build, release-layout zip check and `SHA256SUMS.txt` uploaded as a build artifact. All Actions are pinned to commit SHAs and workflows use least-privilege tokens.
- **CodeQL** (Python, `security-extended`) on push, pull requests and weekly; **Dependabot** for pip and GitHub Actions.
- Pull request template; bug-report and feature-request templates with environment, log and "never post conversation text" guidance; `.editorconfig`.
- Release zip (`CopyPasteRelay-<version>.zip`: exe, `config.json`, example profile, `refs\`, readme) so the download runs as unpacked.

### Changed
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

[Unreleased]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/compare/v0.4.1...HEAD
[0.4.1]: https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.4.1
