# Contributing

Thanks for your interest in CPR. It is a small project; bug reports, documentation fixes and focused pull requests are welcome.

## Before you start
- **Security problems:** do not open an issue. Follow [SECURITY.md](SECURITY.md).
- **Privacy:** never put logs, `logs\rounds\` texts, private profiles (`my_*.json`), or screenshots of real conversations in an issue or pull request. See [docs/PRIVACY.md](docs/PRIVACY.md).
- **Responsible use:** CPR drives other apps. Contributions that help people evade limits, bans or controls, or that make CPR act without the user's knowledge, will not be accepted. See [docs/RESPONSIBLE_USE.md](docs/RESPONSIBLE_USE.md).
- **Bugs and ideas:** use the [issue templates](https://github.com/Moosecat313/CPR-a-copy-paste-relay/issues/new/choose). For a bug, include the version, Windows build, mode, profile copy mode and done detection, and the relevant (redacted) log lines.
- **Large changes:** open an issue first so the approach can be agreed.

## Development setup
Windows 10 or 11 and Python 3.12 are required (CPR uses Windows APIs).

```powershell
git clone https://github.com/Moosecat313/CPR-a-copy-paste-relay.git
cd CPR-a-copy-paste-relay
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python relay.py            # GUI, dry-run
```

Project layout and responsibilities are described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): `relay.py` (engine and CLI), `gui.py` (main window), `dialogs.py` (window list, editor, Safety check, setup guide), `hud.py` (run bar), `picker.py` (Pick with the mouse), `pngio.py` (PNG files), `theme.py` (palette, tokens and widgets; colours live in `assets\tokens.json`, never in the GUI modules), `hotkeys.py`, `guards.py` and `messages.py`, `uia.py` (UI Automation and input), `detect.py` (windows, pixels, OCR), `profiles.py` (profile schema), `tests\`, `selftest.py` and `selftest\`.

## Checks to run
These are the same checks as CI:

```powershell
.venv\Scripts\python -m compileall -q .
.venv\Scripts\python -m pip install pyflakes==3.4.0
.venv\Scripts\python -m pyflakes relay.py gui.py theme.py hud.py dialogs.py picker.py pngio.py hotkeys.py guards.py messages.py version.py detect.py uia.py profiles.py capture_refs.py uia_probe.py selftest.py tests
.venv\Scripts\python tests\test_smoke.py
.venv\Scripts\python tests\check_links.py
```

For changes to the relay loop, UI Automation, guards or profiles, also run the live self-test. It opens three fake windows, **overwrites the clipboard** and needs an interactive desktop, so close other work first and do not touch the keyboard while it runs:

```powershell
.venv\Scripts\python selftest.py
```

Never test against real accounts or conversations. The self-test and the fake windows exist so you do not have to. If you change the GUI, check it normally and with Windows high contrast on, keep to the six palette colours, and attach a screenshot of the CPR window (example profile only). `CPR_HC=sim` (simulated high contrast colours) and `--screenshot PATH` help; see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#theme-and-look).

## Guidelines
- **Shared visual language:** follow [Windows Utility House Style v1.1](docs/WINDOWS_UTILITY_HOUSE_STYLE.md). Preserve CPR's yellow accent, shared semantic red `#FF5555`, consistent icon meanings, keyboard access and explicit safety-critical text. No new runtime icon dependencies.
- **Keep the safety posture.** Dry-run stays the default; any new action that changes another window must verify its result, halt with a clear message on failure, and be covered by *Ask me before each paste*; CPR never clicks unknown things (it waits for you instead). Do not weaken or remove a guard without discussing it first.
- **Profiles are data.** Prefer a new profile field over new special cases in code, and add defaults to `profiles.EP_DEFAULTS`, a check to `profiles.validate`, and a row to [docs/PROFILES.md](docs/PROFILES.md).
- **No network code and no telemetry.** CPR is local-only by design.
- **No product names in the repository.** Examples and tests use generic names (`Source App`, `Target App`) so the project does not depend on or imply any third party.
- **Dependencies:** pin exact versions in `requirements.txt` and say why a new one is needed. `pip-audit` must pass.
- **Style:** small functions, comments that say *why*, UTF-8 with LF line endings (see `.editorconfig`). Match the surrounding code.
- **Docs:** update `README.md` / `docs\` for any behaviour or settings change, and `CHANGELOG.md` (under *Unreleased*) for anything user-facing.
- **Commits:** a short imperative summary (for example `fix: halt when the target loses focus before Enter`), one logical change per commit.

## Pull requests
1. Fork, create a branch and make your change.
2. Run the checks above.
3. Open a pull request using the template. Describe what and why, how you tested (Dry-run / Live with Ask me before each paste / self-test) and attach a screenshot for UI changes.
4. CI (checks, secret scan, build) and CodeQL must pass.

## License
CPR is licensed under the [Apache License, Version 2.0](LICENSE). Unless you state otherwise, any contribution you intentionally submit for inclusion in CPR is licensed under the same terms, without any additional terms or conditions (section 5 of the license). Keep the copyright and license notices in files you change, and add yourself to [NOTICE](NOTICE) only if your contribution needs its own attribution.
