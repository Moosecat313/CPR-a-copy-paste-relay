# Contributing

Thanks for your interest in CPR. It is a small project; bug reports, documentation fixes and focused pull requests are welcome.

## Before you start
- **Security problems:** do not open an issue. Follow [SECURITY.md](SECURITY.md).
- **Privacy:** never put logs, `logs\rounds\` texts, private profiles (`my_*.json`), or screenshots of real conversations in an issue or pull request. See [docs/PRIVACY.md](docs/PRIVACY.md).
- **Responsible use:** CPR drives other apps. Contributions that help people evade limits, bans or controls, or that make CPR act without the user's knowledge, will not be accepted. See [Safety and responsible use](docs/SAFETY.md#responsible-use).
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

Never test against real accounts or conversations. The self-test and the fake windows exist so you do not have to. If you change the GUI, check it normally and with Windows high contrast on, use only the palette colours, and attach a screenshot of the CPR window (example profile only). `CPR_HC=sim` (simulated high contrast colours) and `--screenshot PATH` help; see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#theme-and-look).

## Guidelines
- **Visual language:** colours come only from `assets/tokens.json` (see [Theme and look](docs/ARCHITECTURE.md#theme-and-look)): gold for the next step and focus, green for ready, red only for Stop and errors, always with a symbol and a word. Keep icon meanings, keyboard access and explicit safety-critical text. New icons go in `assets/icons/` (outline SVG) and through `tools/gen_icon_masks.py`; no new runtime icon dependencies.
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

## Releasing
1. Update `CHANGELOG.md`: move the *Unreleased* entries under a new `## [x.y.z] - YYYY-MM-DD` heading and add the compare links at the bottom. CI reads the version for the zip name from the first numbered heading. Set the same version in `version.py` (shown in About and `--version`); the smoke tests fail if the two differ.
2. Update the download links in `README.md` (the release tag and the `CopyPasteRelay-x.y.z.zip` name), the supported version in `SECURITY.md`, and the screenshots in `docs\screenshots\` if the look changed (CPR windows and example windows only).
3. Push to `main` and wait for **CI** and **CodeQL** to pass.
4. Download the `CopyPasteRelay-win-x64` artifact from the CI run. It contains:
   - `CopyPasteRelay-<version>.zip` – the exe plus `config.json`, `profiles\default_two_way.json`, `refs\*.png`, `README.md`, `CHANGELOG.md` and the guides in `docs\`,
   - `CopyPasteRelay.exe` – the same exe on its own,
   - `SHA256SUMS.txt`.

   CI fails the build if the zip contains a `logs` or `rounds` folder, `state.json`, a private `my_*.json` profile, a `.log` or a `.pdb`.
5. Optionally unzip it on a Windows PC, run `CopyPasteRelay.exe` (it must open in **Dry-run** with the example profile), optionally run it once with `CPR_SELFCHECK=selfcheck.json` set (every result must be `ok`) and run the live self-test from source (`python selftest.py`) with fake windows only.
6. Create the tag and GitHub release, attach the files and paste the SHA-256 sums into the release notes using the template below.
   Only the latest release is published: after the new release is verified, delete the previous release and its tag (`gh release delete <old> --cleanup-tag`), point README links at the new version, and change the old version's link at the bottom of `CHANGELOG.md` from the release page to a commit link (a `compare/<sha>...<sha>` or `tree/<sha>` URL), so it doesn't 404.

### Release notes template
````markdown
## CPR — Copy-Paste Relay vX.Y.Z

One-line summary of the release.

### Highlights
- ...

### Downloads
| File | Contents |
|---|---|
| `CopyPasteRelay-X.Y.Z.zip` | Windows x64: the exe with `config.json`, example profile, `refs\` and the guides in `docs\` (unzip, then run the exe) |
| `CopyPasteRelay.exe` | The exe alone (needs `config.json` next to it) |
| `SHA256SUMS.txt` | SHA-256 of the files above |

### SHA-256
```
<hash>  CopyPasteRelay-X.Y.Z.zip
<hash>  CopyPasteRelay.exe
```

> CPR automates input in other apps. Use it only with your own apps and accounts and respect their terms. Use at your own risk. The exe is not code-signed, so SmartScreen may warn.
````

### Local build
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python tests\test_smoke.py
.venv\Scripts\pyinstaller --noconfirm --clean CopyPasteRelay.spec     # dist\CopyPasteRelay.exe
Get-FileHash dist\CopyPasteRelay.exe -Algorithm SHA256
```
`config.json`, `profiles\` and `refs\` are read from the folder next to the exe at run time, so keep them together (as in the zip).

### Code signing (not enabled)
The exe is not signed, so SmartScreen shows an unknown-publisher warning and users should verify the SHA-256 sums. Signing needs an Authenticode certificate, which costs money. If one is obtained later, add a signing step to `ci.yml` after the PyInstaller build and before the zip step, using repository secrets for the certificate (never commit a certificate or password), then verify with `Get-AuthenticodeSignature .\CopyPasteRelay.exe`.

## License
CPR is licensed under the [Apache License, Version 2.0](LICENSE). Unless you state otherwise, any contribution you intentionally submit for inclusion in CPR is licensed under the same terms, without any additional terms or conditions (section 5 of the license). Keep the copyright and license notices in files you change, and add yourself to [NOTICE](NOTICE) only if your contribution needs its own attribution.
