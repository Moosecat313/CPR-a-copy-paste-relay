<p align="center"><img src="assets/logo_mono.png" alt="CPR — Copy-Paste Relay" width="180"></p>
<h1 align="center">CPR — Copy-Paste Relay</h1>
<p align="center"><b>Hands-free copy-paste relay between two Windows apps.</b><br>Local automation, explicit targets, visible control.</p>
<p align="center">
<a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml"><img src="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
<a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/codeql.yml"><img src="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/codeql.yml/badge.svg?branch=main" alt="CodeQL"></a>
</p>
<p align="center"><a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.10.0">Download v0.10.0</a> · <a href="docs/USER_GUIDE.md">User guide</a> · <a href="docs/ARCHITECTURE.md">Architecture</a> · <a href="CHANGELOG.md">Changelog</a></p>

<p align="center"><img src="docs/demo.gif" alt="CPR demo: pick App A and App B, choose the direction, Preview, Start Live; the reply streams into App A, CPR waits, and the full reply lands in App B" width="820"></p>

CPR watches two selected Windows applications, reads a completed reply, and transfers text to the other application's chat box. A two-way profile can relay the reply back. It uses Windows UI Automation with optional pixel and OCR checks, not an AI model or a service-specific API. It is intended for authorized, user-controlled workflows.

**Current release: v0.10.0 (December 12, 2026), a simpler home screen: pick App A and App B, choose the direction, Preview, then Start Live.** A step rail and one banner always say what comes next; advanced controls stay one click away under **More options**. The Windows x64 executable is about 34 MB, most of it the optional offline OCR engine. The release page lists the exact SHA-256 checksums.

<p align="center"><img src="docs/screenshots/home.png" alt="CPR home screen: App A and App B cards, the direction choice, safety chips and the Preview button" width="540"></p>

## Quickstart

1. Download the release zip, check its SHA-256 (see [Install and use](#install-and-use)) and unzip it to a folder you can write to.
2. Open the two chat windows you want to connect, then start `CopyPasteRelay.exe`.
3. Press **Pick App A**, click the first chat window, then **Pick App B** for the second. CPR reads both windows without touching them and outlines the chat box it found in gold.
4. Check the direction (**A → B**, both ways, or **A ← B**), then press **Preview**. This is a Dry-run: you see what CPR would take and where it would paste it. Nothing is sent.
5. Press **Start Live**, check the **Safety check**, and answer the paste and Enter prompts (Ask is on for new connections). **F9** stops at any time.
6. Once a few rounds work, set **Max rounds** and step away. The [chat-box relay guide](docs/CHATBOX_GUIDE.md) explains how CPR finds the chat box and knows a reply is finished.

## What it does

- **Pick, check, Preview, Live:** pick App A and App B, confirm the direction, then choose **Preview**. A step rail and one banner say what comes next. CPR checks the windows without sending anything. You do not need to create a profile first.
- **Saved connections:** reopen one, CPR rechecks both windows and never starts by itself; saving never stores a Live permission.
- **Icons first:** one outline icon set (built in, no extra download) with tooltips (also on keyboard focus); Dry-run / Live, Preview / Start, Paste / Send, Confirm / Pause and Stop keep their words.
- **Chat-box first:** finds the chat box by name or, with no name, as the lowest edit box in the window; takes a reply only when it has stopped changing (rechecked just before it is taken, so a pause mid-reply is not mistaken for the end); never sends the same text twice in a row. Apps that don't expose their reply text can be read as an image with a fully offline OCR engine, reading only the parts that changed.
- **Dry-run by default:** inspect both windows and preview the proposed transfer without sending text.
- **Live with optional Ask:** confirm the exact windows before starting; optionally approve each paste and each Enter. Pin the selected windows for the run.
- **Visible run bar:** mode, round, actual activity, Pause, Continue and prominent Stop; F9 stops, F8 pauses, F7 confirms or continues when waiting. Hotkey registration is checked.
- **Human handoff:** wait for the user when an application needs an action; never click unknown controls. Recheck before proceeding.
- **Reusable profiles:** one-way or two-way, mouse or keyboard window selection, read-only discovery, JSON configuration, private working profiles.
- **Lean interface:** black and graphite design with gold for the next step (4.5:1 text contrast), Windows contrast support, rename the apps and the title bar, keyboard focus, text-size settings, 640 × 480 minimum window. The tkinter migration reduced screen-reader announcements/accessibility names on drawn controls; no full accessibility conformance claim.

## Install and use

Requires Windows 10/11 x64 and two compatible applications exposing the required controls or readable replies. Download the [release zip](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.10.0), compare its SHA-256 with the published release checksum (recommended), then extract it and keep the supplied configuration, profiles, references and guides next to the executable.

```powershell
Get-FileHash .\CopyPasteRelay-0.10.0.zip -Algorithm SHA256
```

The executable is unsigned; SmartScreen may warn. In CPR, choose the two windows and set the direction. Select **Preview** (a Dry-run: nothing is sent). When Preview passes, select **Start Live**, review the **Safety check**, and use the run bar to pause or stop. See the [step-by-step guide](docs/USER_GUIDE.md) and [troubleshooting](docs/TROUBLESHOOTING.md). To upgrade an existing setup, close CPR, back up your current EXE and replace just that file first. Do not overwrite your existing configuration or profiles with the ZIP's examples.

![A Live run: the run bar with Stop, Pause and Continue](docs/screenshots/live.png)

## Architecture

```mermaid
flowchart LR
    S[Source window] --> A[Read-only UIA / pixel checks]
    A --> R[Relay engine]
    R --> G{Target and text guards}
    G -->|Pass + authorization| V[Verified paste / send]
    G -->|Fail| H[Halt report]
    V --> T[Target window]
    T -. Two-way reply .-> A
```

The GUI and CLI share the same relay engine. Profiles are data, not executable code. The engine uses explicit selection, guarded transfers, confirmed action outcomes and clear halt reasons.

| Component | Purpose |
|---|---|
| `relay.py`, `guards.py`, `messages.py` | Relay lifecycle, safety checks and halt explanations |
| `uia.py`, `detect.py`, `pngio.py` | Windows UI Automation, capture, detection and clipboard/input handling |
| `gui.py`, `dialogs.py`, `hud.py`, `picker.py`, `theme.py`, `icons.py`, `hotkeys.py` | Home screen, target confirmation, run bar, icons and keyboard interaction |
| `connection.py` | Connection layer: states, next step, read-only discovery, stale-result guard; never runs anything itself |
| `profiles.py`, `config.json`, `profiles/` | Validated configuration and example profile |
| `tests/`, `selftest.py`, `selftest_connect.py`, `selftest/`, `CopyPasteRelay.spec` | Regression checks, fake-window integration tests and packaging |

See [architecture](docs/ARCHITECTURE.md) for the complete lifecycle, threading, detection, configuration and extension details.

## Security and privacy

CPR runs locally with no telemetry or network code in the relay. Help may open online documentation when local guides are missing. The applications being controlled may themselves send text to remote services. Live requires explicit target confirmation; guards check empty/busy targets, focus, repeat text, size, optional matching rules, suspected secrets and max rounds (default one). A failed check halts rather than silently retrying a send. Clipboard text is restored; images and files on the clipboard are not restored. Local round-text logging is optional and subject to retention; private profiles and logs are excluded from the repository.

Use CPR only with authorized applications and accounts, respect their terms, controls and usage limits, and do not use it to evade them. Read [Security](SECURITY.md), [Privacy](docs/PRIVACY.md), [Threat model](docs/THREAT_MODEL.md) and [Safety and responsible use](docs/SAFETY.md). Secret detection and window checks reduce risk; they do not guarantee protection from every failure or make untrusted content safe.

## Development progression

| Version | Milestone |
|---|---|
| 0.1–0.2 | Read-only detector, then guarded UI Automation copy/paste loop |
| 0.3–0.4.1 | Windows desktop, portable packaging, reusable generic profiles and read-only discovery |
| 0.5 | Target confirmation, pinned windows, run bar, halt reporting, first-run guide and privacy safeguards |
| 0.6 | Native Windows house-style and accessibility refinements |
| 0.7 | Lean tkinter release, monochrome-friendly UI, mouse picker, human handoff, bundled guides and smaller executable |
| 0.8.0 | Connection home screen, read-only discovery with one-question ambiguity, B → A, saved connections, self-drawn icons, opacity slider and stay-behind |
| 0.8.1 | Executable cut from about 19.1 MB to about 8.7 MB, shared semantic red #FF5555, folding Preview details, bigger window-select buttons and gold setup outlines round the found message boxes |
| 0.8.2 | Cable-first home, one next action, Preview before Live, advanced controls one click away |
| **0.10.0** | Simpler home screen: step rail, one banner, App A / App B cards, direction choice, safety chips; new black, graphite and gold style with an outline icon set; Safety check (was Safety check); rename the apps and the title bar |
| 0.9.1 | Optional bundled offline OCR engine and an OCR copy mode for apps that don't expose their text; spot reading (only changed parts are read again); two-way turn token fixes the fast-reply timing race; settle wait learned per window |
| 0.9.0 | Apache 2.0 license; chat-box-first detection, settle re-check for replies that pause mid-stream, duplicate and clipboard protection, DPI-aware button checks, new docs |

See [Changelog](CHANGELOG.md) for the concise version history. The original detailed history remains available in the [pre-cleanup snapshot](https://github.com/Moosecat313/CPR-a-copy-paste-relay/tree/4bf16295fd39c1c9e9c5534e2cbc5ba4dacee940).

## Build and validate

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python relay.py
.venv\Scripts\python tests\test_smoke.py
.venv\Scripts\python tests\check_links.py
.venv\Scripts\pyinstaller --noconfirm --clean CopyPasteRelay.spec
```

The interactive `python selftest.py` uses fake windows and the clipboard; run it only on a suitable Windows test desktop, not real accounts. CI compiles, lints, runs smoke and link checks, audits pinned dependencies, scans secrets and packages the executable with SHA-256 checksums. CodeQL adds static security analysis. CI does not run the live interactive self-test. See [Contributing](CONTRIBUTING.md) (it also covers releasing).

## Documentation

| For users | For engineers |
|---|---|
| [User guide](docs/USER_GUIDE.md) | [Architecture](docs/ARCHITECTURE.md) |
| [Chat-box relay guide](docs/CHATBOX_GUIDE.md) | [Configuration reference](docs/CONFIGURATION.md) |
| [Safety and responsible use](docs/SAFETY.md) | [Security report](SECURITY-REPORT.md) |
| [Profiles](docs/PROFILES.md) | [Contributing and releasing](CONTRIBUTING.md) |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | [Threat model](docs/THREAT_MODEL.md) |
| [Privacy](docs/PRIVACY.md) | [Security](SECURITY.md) |

All screenshots use example windows, not private conversations. The user guide retains the full walkthrough and current UI examples.

## License and disclaimer

Copyright © 2026 Chris Monoxide. CPR is licensed under the [Apache License, Version 2.0](LICENSE); see [NOTICE](NOTICE). Unless required by applicable law or agreed to in writing, CPR is distributed on an "AS IS" basis, without warranties or conditions of any kind. Use it at your own risk. CPR is not affiliated with or endorsed by the applications it controls.
