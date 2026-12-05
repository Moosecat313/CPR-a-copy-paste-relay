# Releasing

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

## Release notes template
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

## Local build
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python tests\test_smoke.py
.venv\Scripts\pyinstaller --noconfirm --clean CopyPasteRelay.spec     # dist\CopyPasteRelay.exe
Get-FileHash dist\CopyPasteRelay.exe -Algorithm SHA256
```
`config.json`, `profiles\` and `refs\` are read from the folder next to the exe at run time, so keep them together (as in the zip).

## Code signing (not enabled)
The exe is not signed, so SmartScreen shows an unknown-publisher warning and users should verify the SHA-256 sums. Signing needs an Authenticode certificate, which costs money. If one is obtained later, add a signing step to `ci.yml` after the PyInstaller build and before the zip step, using repository secrets for the certificate (never commit a certificate or password), then verify with `Get-AuthenticodeSignature .\CopyPasteRelay.exe`.
