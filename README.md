<p align="center">
  <img src="assets/relay_logo_header.png" alt="CPR - Copy-Paste Relay" width="200">
</p>

<h1 align="center">CPR — Copy-Paste Relay</h1>

<p align="center"><b>Hands-free copy-paste relay between two Windows apps.</b><br>
Watches one window, copies its finished output, pastes it into another window, and can send the reply back.</p>

<p align="center">
  <a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml"><img src="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/codeql.yml"><img src="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/codeql.yml/badge.svg?branch=main" alt="CodeQL"></a>
</p>

<p align="center">
  <a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.4.1">Download v0.4.1</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#security">Security</a> ·
  <a href="#how-to-use">How to use</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

CPR is a small Windows desktop app (Python / PySide6). It watches a **source** window and a **target** window through Windows
UI Automation. When the source finishes a reply, CPR copies the text, pastes it into the target's message box and presses Enter.
In a two-way profile it then waits for the target to finish and sends that reply back. The pipeline is generic: any two
windows that expose a message box and a readable reply can be paired with a **profile**.

**Typical use:** one app drafts an instruction, another app carries it out, and the result goes back to the first, with nobody
copying and pasting by hand. CPR starts in **dry-run** (read-only) so you can check what it sees before it types anything.

<p align="center"><img src="docs/screenshots/relay.png" alt="CPR main window with the example two-way profile" width="560"></p>
<p align="center"><sub>The Relay tab with the shipped example profile, idle: status panels for the source and target windows, the four-step loop, mode and run settings.</sub></p>

## Contents
- [Features](#features)
- [Architecture](#architecture)
- [Design decisions](#design-decisions)
- [Security](#security)
- [Screenshots](#screenshots)
- [Requirements](#requirements)
- [Install](#install)
- [How to use](#how-to-use)
- [Settings and log files](#settings-and-log-files)
- [Build, test and package](#build-test-and-package)
- [FAQ / Troubleshooting](#faq--troubleshooting)
- [Documentation](#documentation)
- [Disclaimer](#disclaimer)
- [License](#license)

## Features
- **Three modes:** *Dry-run* (the default) only reads and reports. *Step* does real copy, paste and Enter but waits for you to confirm each paste and each Enter. *Live* runs on its own until max rounds or **F9**.
- **Profiles:** a JSON file in `profiles\` per pairing: which two windows, how to read each reply, how to tell a window is done, one-way or two-way. The GUI has a profile dropdown with **New** and **Edit**.
- **Window picker:** lists the visible top-level windows (title, program, size) and fills in the title pattern and program filter for you.
- **Probe:** reads a window through UI Automation (read-only) and lists candidate message boxes, Copy / Send / Stop buttons and message text. Click a row to outline it on screen, then use it as the composer, Copy button, Stop button or last-message text.
- **Three ways to read a reply:** a labelled box with a Copy button, the last Copy button after your message, or the last message text read directly (no Copy button needed).
- **Two ways to tell a window is done:** the round blue send/stop button plus a Stop button (pixel and UI Automation), or *text stable* (the text above the message box has not changed for N polls).
- **Stop text:** an optional regex (for example a usage-limit banner) is a hard stop, with an OCR fallback for text that is not exposed as UI.
- **Safety guards on every profile:** no empty text, a size cap, never the same text twice in a row, target message box must be empty, target must not be busy, optional "must match" regexes, max rounds, and **F9** always stops.
- **Hotkeys:** **F8** starts, pauses, resumes and confirms; **F9** stops. Both work from any window.
- **Log:** the Log tab and `logs\relay.log` record every look, copy, paste and halt reason; every relayed text is saved under `logs\rounds\`.
- **Look:** a navy and gold interface with a subtle glass finish and the CPR logo as the window, taskbar and exe icon.
- **Local only:** no network calls, no telemetry, no account. See [docs/PRIVACY.md](docs/PRIVACY.md).

## Architecture
```mermaid
flowchart LR
    subgraph Windows["Your two windows"]
        S[Source window]
        T[Target window]
    end
    subgraph Look["Look (detect + uia)"]
        U[UI Automation snapshot<br/>message box, Copy / Stop buttons, text]
        P[Pixel check<br/>blue send/stop button]
        O[Windows OCR<br/>banner strip, optional]
    end
    S --> U
    T --> U
    S --> P
    T --> P
    T --> O
    U --> D{State per window<br/>busy / done / not found}
    P --> D
    O --> B{Stop text<br/>banner?}
    D --> R[Relay loop<br/>wait for source done]
    R --> G{Guards pass?<br/>non-empty, size cap, must-match,<br/>not same text, target idle + empty}
    B -- yes --> H[HALT]
    G -- no --> H
    G -- yes --> C[Copy from source<br/>Copy button or UIA text]
    C --> Z[(logs/rounds/*.txt)]
    C --> V[Focus target, Ctrl+V,<br/>verify, Enter, verify sent]
    V --> T
    T -. two-way: wait for target done, copy back .-> R
```

The code is split so that the decisions are separate from the Windows plumbing:

| Module | Contents |
|---|---|
| `relay.py` | Entry point and CLI flags; the `Relay` loop (look, wait, guard, transfer, rehearse, watch); global F8 / F9 hotkeys; logging; project-folder lookup. |
| `gui.py` | PySide6 window, theme widgets, profile dropdown, window picker, probe dialog with on-screen highlight, profile editor. Runs the relay in a worker thread. |
| `uia.py` | UI Automation element snapshots and lookups (composer, Copy buttons, last text, Stop button, banner), clipboard helpers, foreground handling, paste and Enter with verification. |
| `detect.py` | Window listing and matching, `PrintWindow` capture, blue send/stop button detection and glyph test, template match, Windows OCR for the banner strip. |
| `profiles.py` | Profile defaults, normalisation, validation, load / save, and compiling a profile into the run configuration. |
| `capture_refs.py`, `uia_probe.py` | Helpers: save reference crops of the send button; dump the UI tree of a profile's windows (read-only). |
| `selftest.py`, `selftest/` | End-to-end test against fake windows (never a real app). |

More detail, the loop phases and the thread model are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Design decisions
- **UI Automation first, pixels as a cross-check.** UIA gives exact names, buttons and text; the blue-button pixel test is a second opinion on "busy or done" for apps that draw their own controls.
- **Dry-run is the default.** Every launch is read-only unless you ask for `--step` or `--live`. The Live desktop shortcut passes `--live` explicitly.
- **Verify, don't assume.** A copy must change the clipboard; a paste must show up in the target message box; Enter must clear it. If any check fails the relay halts with a reason instead of carrying on.
- **Halt on doubt.** Missing window, empty or oversized text, a repeated message, a busy or non-empty target, a stop-text banner, a lost foreground window: all stop the loop. Nothing retries a failed send.
- **Profiles are data, not code.** Adding a new pairing means editing JSON (or using the GUI), not changing Python. Missing keys fall back to documented defaults.
- **A working profile stays private.** A local `profiles\my_relay.json` is gitignored and used automatically when you start without `--profile`; the shipped example uses placeholder titles.
- **Local files only.** Text is saved to `logs\rounds\` so you can see exactly what was sent; the repository ignores `logs\`, round files and state.
- **Thin GUI, same engine.** The GUI and `--cli` run the same `Relay` class; the GUI only starts it, shows `last_look` and writes settings.

## Security
A short summary; details are in [SECURITY.md](SECURITY.md) and the STRIDE threat model in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

- **No network:** CPR makes no network calls and has no telemetry. Window text, clipboard contents and screenshots stay on the PC.
- **Safe by default:** dry-run is the default mode; Step mode asks before every paste and Enter; Live is opt-in; max rounds defaults to 1 in `config.json`; **F9** stops from anywhere.
- **Right window, right box:** before pasting, CPR checks the target window is in front, the message box is empty and has keyboard focus, and the target is not busy; after pasting it verifies the text arrived. If a check fails it halts.
- **Guards against runaway loops:** size cap (60,000 characters), no repeated text, optional must-match regex per direction, stop-text banner, max rounds.
- **Untrusted input is validated:** profiles are parsed as JSON and normalised against defaults; `profiles.validate` rejects an unknown direction, copy mode or done-detection method, and any regex that does not compile, before a run starts.
- **Privacy of logs:** `logs\relay.log` holds window titles and the first line of each relayed message; `logs\rounds\` holds full texts. Both are local and gitignored. See [docs/PRIVACY.md](docs/PRIVACY.md).
- **Supply chain:** pinned `requirements.txt`, Dependabot for pip and Actions, all Actions pinned to commit SHAs, least-privilege workflow tokens, a gitleaks scan over the full git history, and CodeQL (`security-extended`).

## Screenshots
| Relay | Settings |
|---|---|
| ![Relay tab](docs/screenshots/relay.png) | ![Settings tab](docs/screenshots/settings.png) |

<details><summary>Profile editor</summary>

![Profile editor](docs/screenshots/profile_editor.png)
</details>

The screenshots show only the CPR window with the shipped example profile; they contain no text from other apps.

## Requirements
- Windows 10 or 11, **x64**
- The release zip needs nothing else: `CopyPasteRelay.exe` is a single file with Python and its libraries built in
- To run from source: **Python 3.12** (see [Build, test and package](#build-test-and-package))
- Two apps whose message box and reply are visible to Windows UI Automation (most desktop and browser apps are; some custom-drawn apps are not)

## Install
1. Download **CopyPasteRelay-0.4.1.zip** from the [v0.4.1 release](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.4.1).
2. Verify the download (optional but recommended). In PowerShell:
   ```powershell
   Get-FileHash .\CopyPasteRelay-0.4.1.zip -Algorithm SHA256
   ```
   It must match the SHA-256 listed for that file in the [release notes](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.4.1).
3. Unzip anywhere, for example `C:\Tools\CopyPasteRelay`, and keep `config.json`, `profiles\` and `refs\` next to `CopyPasteRelay.exe`.
4. Run `CopyPasteRelay.exe`. It opens in **Dry-run**. Pick or edit a profile, press **Start**, and read what it reports.

The exe is not code-signed, so Windows SmartScreen may warn about an unknown publisher.

## How to use
The full guide, with every setting, is in [docs/USER_GUIDE.md](docs/USER_GUIDE.md). In short:

**1. Open both apps.** Put the source and the target windows on screen (not minimised). Some browser windows are titled with the active tab only, so keep the right tab in front.

**2. Pick or create a profile.** On the Relay tab, choose a profile in the dropdown. The shipped **Two-way relay (example)** uses placeholder titles, so use **Edit** (or **New**) to point it at your own windows:
- **Pick window…** lists visible windows and fills in the title pattern and program filter.
- **Probe…** lists the message boxes, Copy and Stop buttons and message text it finds; select one to outline it on screen, then *Use as composer*, *Use as Copy button*, *Use as Stop button*, *Read last message text* or *Done = text stable*.
- Choose **Take text from** and **Done detection**, set the direction (one-way or two-way) and optional "must match" regexes, then **Save profile**.

**3. Dry-run first.** Mode **Dry-run** is selected when CPR opens. Press **Start**: CPR watches both windows and the log says what it *would* copy and paste. Nothing is clicked, copied, pasted or typed.

**4. Step next.** Switch to **Step**. CPR does the real actions, but each paste and each Enter waits for **Confirm** (or **F8**). Use *Max rounds* 1 for the first run.

**5. Live when you trust it.** Switch to **Live** (the GUI asks once if you start it by hand). CPR then runs on its own until *Max rounds* is reached, a guard halts it, or you press **F9**.

**6. Watch the loop.** The four steps are *Source finishes → Copy to target → Target works → Copy back to source*. The panels show each window's state (done, busy, not found), the send-button check, the Stop button, whether the message box is empty and whether a stop-text banner is present. The bottom bar shows round progress and the current wait.

**7. Hotkeys.** **F8** starts when idle, pauses and resumes when running, and confirms a pending Step action. **F9** stops.

**8. Settings.** The Settings tab holds the poll interval, timeouts, stable polls, the A → B "must match" regex and the pixel, click and SetValue fallbacks. **Save settings** writes `config.json` (and the regex into the selected profile). Settings are not saved automatically.

**9. Command line.** Flags preselect the GUI: `--dry-run | --step | --live`, `--profile NAME`, `--start-at source|target`, `--max-rounds N`, `--autostart`, `--seconds N`, `--config PATH`. `--cli` runs the text mode in a console.

## Settings and log files
| What | Where |
|---|---|
| General settings (written by **Save settings**) | `config.json` next to the exe (or in the project folder) |
| Profiles | `profiles\<name>.json`; `default_two_way.json` is the shipped example, `my_relay.json` is your private working profile (gitignored) |
| Button reference images (optional, for the pixel check) | `refs\*.png`; capture your own with `capture_refs.py` |
| Log | `logs\relay.log` (appended; the Log tab's **Open logs** button opens the folder) |
| Every relayed text | `logs\rounds\<timestamp>_r<round>_to_<target>.txt` |
| Same-text guard memory | `logs\state.json` (SHA-1 digests per profile and side, not the text) |

To reset to defaults, close CPR and delete the files you want reset (`config.json` must exist; restore it from the release zip). Nothing is stored outside the project folder, and nothing is written to the registry.

## Build, test and package
Requires **Windows 10/11** and **Python 3.12**.
```powershell
git clone https://github.com/Moosecat313/CPR-a-copy-paste-relay.git
cd CPR-a-copy-paste-relay
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python relay.py                         # opens the GUI in dry-run
.venv\Scripts\python tests\test_smoke.py                # smoke tests: imports, profile validation, config (no other app needed)
.venv\Scripts\python selftest.py                      # end-to-end test against fake windows (never a real app)
.venv\Scripts\pyinstaller --noconfirm --clean CopyPasteRelay.spec   # dist\CopyPasteRelay.exe
```
The self-test starts three fake windows, runs the real relay against them in live mode (it overwrites the clipboard while it runs) and checks two-way, one-way, text-stable, stop-text, same-text and must-match behaviour. CI compiles every Python file, runs pyflakes and the smoke tests, audits the pinned dependencies, builds the exe, checks the release zip and publishes it with `SHA256SUMS.txt` as a build artifact; it does not run the live self-test (that needs an interactive desktop). Contribution guidelines are in [CONTRIBUTING.md](CONTRIBUTING.md). Releasing is described in [docs/RELEASING.md](docs/RELEASING.md).

## FAQ / Troubleshooting
**A window shows "not found".**
Open the window and keep it on screen (not minimised). The title must match one of the profile's title patterns, and the program filter must match. Use **Pick window…** to fill them in. Some browser windows are titled with the active tab only, so the pattern matches only while that tab is in front.

**The relay halts with "composer not found" or "not empty".**
The message box name in the profile does not match, or the target already holds a draft. Use **Probe…** and *Use as composer*; CPR never overwrites a draft.

**It halts with "same text would be sent twice".**
That is the repeat guard. Wait for a new reply or delete `logs\state.json` to clear it.

**It halts with "does not match /…/".**
The A → B or B → A "must match" regex did not match the first 300 characters of the text. Fix the regex (Settings tab or profile editor) or leave it blank.

**Done is never detected.**
Switch the window's Done detection to **Text stable** and raise *Text stable for N polls*; add a Stop button regex such as `^Stop` if the app shows one while working.

**Paste could not be verified.**
Check that the target window stays in front and its message box has keyboard focus. The *SetValue* fallback in Settings can help for boxes that ignore Ctrl+V.

More answers are in [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Documentation
| Document | What it covers |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Install, first run, profiles, window picker and probe, modes, hotkeys, safety guards, logs |
| [docs/PROFILES.md](docs/PROFILES.md) | Profile JSON schema, every field and a full example |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Halt messages and what to do about each |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Modules, loop phases, threading, detection |
| [docs/PRIVACY.md](docs/PRIVACY.md) | What is read, stored and never sent |
| [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) | STRIDE analysis, trust boundaries, residual risks |
| [docs/RESPONSIBLE_USE.md](docs/RESPONSIBLE_USE.md) | Do and don't, usage limits, what CPR does to protect you |
| [docs/RELEASING.md](docs/RELEASING.md) | Version bump, CI artifacts, GitHub release |
| [SECURITY.md](SECURITY.md) | Supported versions and private vulnerability reporting |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development setup, checks and pull requests |
| [CHANGELOG.md](CHANGELOG.md) | Release history |

## Disclaimer
CPR automates keyboard and clipboard input in other apps. Automating an app you do not own, or one whose terms forbid automation, may violate those terms and can lead to account penalties. Only use CPR with your own apps and accounts, and respect each app's terms of service and usage limits. **You use CPR entirely at your own risk.** The author accepts no liability for any consequences of its use. CPR is not affiliated with or endorsed by the makers of any app you point it at.

## License
Copyright © 2026 Chris Monoxide. **All rights reserved.** CPR is proprietary software. No permission is granted to copy, modify or redistribute this code or the binaries without the author's written consent.
