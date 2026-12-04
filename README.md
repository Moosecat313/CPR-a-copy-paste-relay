<p align="center">
  <img src="assets/logo_mono.png" alt="CPR - Copy-Paste Relay" width="180">
</p>

<h1 align="center">CPR — Copy-Paste Relay</h1>

<p align="center"><b>Hands-free copy-paste relay between two Windows apps.</b><br>
Watches one window, copies its finished output, pastes it into another window, and can send the reply back.</p>

<p align="center">
  <a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml"><img src="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/codeql.yml"><img src="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/codeql.yml/badge.svg?branch=main" alt="CodeQL"></a>
</p>

<p align="center">
  <a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.7.0">Download v0.7.0</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#security">Security</a> ·
  <a href="#how-to-use">How to use</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

CPR is a small Windows desktop app (Python / tkinter, one exe). It watches a **source** window and a **target** window through Windows
UI Automation. When the source finishes a reply, CPR copies the text, pastes it into the target's message box and presses Enter.
In a two-way profile it then waits for the target to finish and sends that reply back. The pipeline is generic: any two
windows that expose a message box and a readable reply can be paired with a **profile**.

**Typical use:** one app drafts an instruction, another app carries it out, and the result goes back to the first, with nobody
copying and pasting by hand. CPR starts in **dry-run** (read-only) so you can check what it sees before it types anything, and
before any Live run it shows a **Target check**: exactly which two windows will get text and what the next text is.

<p align="center"><img src="docs/screenshots/relay.png" alt="CPR main window with the example two-way profile" width="560"></p>
<p align="center"><sub>The Relay tab with the shipped example profile, idle: profile row, a panel per window with Pick with mouse and Choose from list, run settings, and the control dock with Start Dry-run / Stop / Pause / Continue.</sub></p>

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
- **Two modes:** *Dry-run* (the default) is a safe preview: it only reads and reports, and shows the text it *would* send. *Live* copies, pastes and presses Enter by itself until max rounds or **Stop**. Turn on **Ask me before each paste** to confirm every paste and every Enter on the run bar (the old *Step* mode; `--step` still works).
- **Waits for you instead of failing:** with **Wait for me when I need to click something** (on by default), a window that doesn't finish in time makes CPR wait for you, and a profile can **hand off to you** before CPR pastes or after it sends. The run bar says *Waiting for you: do the action in ‹window›, then press Continue (F7)* with **Continue**, **Skip** and **Stop**. Pause a Live run with **F8**, click what you need, then Continue. CPR never clicks unknown things for you.
- **Pick with mouse:** click the window you mean; CPR outlines the window under the pointer, saves its exact title and program (never a match-everything pattern) and shows *Matches 1 window*. **Choose from list…** does the same with the keyboard.
- **Target check before every Live run:** full window titles and programs, other windows that match (you must choose one), the message boxes, a preview of the next text, the checks that apply, and whether the stop key works. Nothing is sent until you press *Start Live*. CPR then sticks to the windows you confirmed and stops if one closes or changes.
- **Floating run bar:** an always-on-top bar shows the mode (*Dry-run* / *Live* / *Live · Ask*), the round and the current action, with **Pause**, **Stop** (the largest button) and **Details**. With *Ask me before each paste* on it names the target window and shows the text before anything happens: *Paste N characters into …?* (**Paste**, **Skip**) and then *Press Enter (send) in …?* (**Send**). It never takes keyboard focus from the window CPR is typing into.
- **Verified hotkeys:** the stop key (**F9**) and pause key (**F8**) are registered only while a run is active, and CPR checks that Windows actually gave them to it. If another program holds the stop key, CPR says so and asks you to rely on the run bar's Stop button. The confirm / continue key (**F7**) is registered only while CPR waits for you (an Ask prompt, a hand-off or a pause) and is separate from pause, so pausing can never confirm a paste. An optional start key (off by default) opens the Target check. All keys are configurable in Settings › Hotkeys.
- **Profiles:** a JSON file in `profiles\` per pairing: which two windows, how to read each reply, how to tell a window is done, one-way or two-way. The GUI has a profile dropdown with **New**, **Edit** and **Manage** (duplicate, rename, delete, import, export, restore the example). A profile with no window chosen, or a title pattern that matches every window, is refused.
- **First-run guide:** five short steps: what CPR does, pick the source window (with the mouse or from a list), pick the target window, let CPR find the message box and Copy buttons (read-only), save and run a Dry-run.
- **Profile editor in plain language:** Source / Target / Checks tabs, basic fields first and advanced ones behind a switch, a live "Matches 1 window" line under the window pattern, and **Test this profile** (read-only) to see what would be sent.
- **Find parts automatically:** reads a window through UI Automation (read-only) and lists message boxes, Copy and Send/Stop buttons and message text. Select a row to outline it on screen, then use it.
- **Halt report:** when CPR stops, the Relay tab says what happened, what it did and didn't do (took the text / pasted / pressed Enter) and what to do next, with buttons such as *Open the text*, *Allow this text once* and *Copy details*.
- **Safety checks on every run:** no empty text, a size cap, never the same text twice in a row, a check for text that looks like a password, key or card number, target message box must be empty, target must not be busy, optional "must match" patterns per direction, max rounds, and Live waits while you are using the keyboard or mouse.
- **Clipboard care:** the text you had on the clipboard is put back after each transfer, and relayed text is marked to stay out of Windows clipboard history and cloud clipboard.
- **Keyboard friendly:** every control is reachable with Tab and has a visible yellow focus ring; Alt+letter shortcuts, Ctrl+Enter to start, Ctrl+1–3 for the tabs, F1 for help. The window works down to 640×480 and has a text-size setting.
- **Log:** the Log tab and `logs\relay.log` record every look, copy, paste and halt reason (titles and text hidden in the Log tab unless you show them); relayed texts can be saved under `logs\rounds\` and are deleted after 30 days by default.
- **High contrast only:** six colours that stay apart in grey, so CPR reads on a monochrome display, and every state has a symbol or a word too (✓ ⚠ ✗ ○, On / Off). When Windows high contrast is on, CPR uses your Windows colours. Flat buttons, 1 px card borders, segmented choices and On / Off switches; the logo is one colour.

  | Colour | Hex | Grey (0–255) | Used for |
  |---|---|---|---|
  | Black | `#000000` | 0 | background, text on fills |
  | Dark grey | `#333333` | 51 | hover, disabled borders, meter track |
  | Red | `#FF3B30` | 116 | Stop only, and errors (with ✗) |
  | Light grey | `#A3A3A3` | 163 | secondary text, borders |
  | Yellow | `#FFD60A` | 203 | focus ring, selected choice, warnings (with ⚠), the waiting prompt |
  | White | `#FFFFFF` | 255 | text, the main button, the logo |
- **Small:** one exe of about 18 MB (0.6 was about 106 MB). No large GUI toolkit or image libraries: the window is tkinter (part of Python) and the screen capture and button check are plain Python with Windows calls.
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
| `relay.py` | Entry point and CLI flags; the `Relay` loop (locate and pin windows, look, wait, guard, transfer, ask before each paste, hand off to you, pause and continue, rehearse, watch); logging; project-folder lookup. |
| `gui.py` | tkinter main window: Relay / Settings / Log tabs, control dock, halt report, profile management. Runs the relay in a worker thread. |
| `dialogs.py` | Window list, *Find parts* probe, profile editor, Target check, first-run guide, About. All read-only toward other apps. |
| `hud.py` | The always-on-top run bar (mode, round, action, Pause / Stop, the Ask prompt, *Waiting for you* with Continue / Skip, Live countdown). It never takes focus. |
| `picker.py` | Pick with mouse: crosshair, outline and title tooltip over the window under the pointer; exact title + program match. |
| `theme.py` | The six-colour palette and roles (`assets/tokens.json`), Windows high contrast colours, the type scale and spacing, the one-colour logo, and the widgets (flat focusable buttons, On / Off switches, segmented choices, cards, number boxes, meters, scroll areas, dialogs). |
| `hotkeys.py` | Global hotkeys with checked registration and status (`RegisterHotKey`). |
| `guards.py`, `messages.py` | Text checks (secrets, previews, match-everything patterns) and the plain-language halt explanations. |
| `uia.py` | UI Automation element snapshots and lookups (composer, Copy buttons, last text, Stop button, banner), clipboard helpers, foreground handling, paste and Enter with verification. |
| `detect.py` | Window listing and matching, the window under a point, `PrintWindow` capture, blue send/stop button detection and glyph test, template match (plain Python), Windows OCR for the banner strip. |
| `pngio.py` | A small PNG reader and writer (reference images, the logo, screenshots). |
| `profiles.py` | Profile defaults, normalisation, validation, load / save, and compiling a profile into the run configuration. |
| `version.py` | App name and version (shown in About and `--version`). |
| `capture_refs.py`, `uia_probe.py` | Helpers: save reference crops of the send button; dump the UI tree of a profile's windows (read-only). |
| `selftest.py`, `selftest/` | End-to-end test against fake windows (never a real app). |
| `assets/`, `tools/` | The one-colour logo `logo_mono.png` (made from the original artwork `relay_logo.jpg` by `tools/make_logo_mono.py`), the black and white icons `relay_icon.ico`, `icon_<n>.png` and `logo_small_<n>.png` (made by `tools/make_icons.py`; `tools/icon_sheet.py` draws them in colour, greyscale and 1-bit), and `tokens.json`. The tools need an extra imaging package (see `requirements.txt`); CPR doesn't. |

More detail, the loop phases and the thread model are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Design decisions
- **UI Automation first, pixels as a cross-check.** UIA gives exact names, buttons and text; the blue-button pixel test is a second opinion on "busy or done" for apps that draw their own controls.
- **Dry-run is the default.** Every launch is read-only unless you ask for `--live`. Even a Live shortcut opens the Target check first and then counts down for 5 seconds with a Cancel button.
- **Confirm the windows, then pin them.** CPR never guesses between two matching windows in Live. The windows you confirm are remembered by handle; if one closes, changes title so it no longer matches, or belongs to another program, the run stops.
- **Pause and confirm are different actions.** An Ask prompt is answered only by Confirm (run bar, dock or the confirm key), never by the pause key.
- **Wait, don't click.** When an app needs you, CPR waits and tells you where; it never clicks anything it doesn't know. Continue re-checks the window and every guard still runs.
- **Verify, don't assume.** A copy must change the clipboard; a paste must show up in the target message box; Enter must clear it. If any check fails the relay halts with a reason instead of carrying on.
- **Halt on doubt.** Missing window, empty or oversized text, a repeated message, a busy or non-empty target, a stop-text banner, a lost foreground window: all stop the loop. Nothing retries a failed send. (A window that is only slow makes CPR wait for you when *Wait for me* is on.)
- **Profiles are data, not code.** Adding a new pairing means editing JSON (or using the GUI), not changing Python. Missing keys fall back to documented defaults.
- **A working profile stays private.** A local `profiles\my_relay.json` is gitignored and used automatically when you start without `--profile`; the shipped example uses placeholder titles.
- **Local files only.** Text is saved to `logs\rounds\` so you can see exactly what was sent; the repository ignores `logs\`, round files and state.
- **Thin GUI, same engine.** The GUI and `--cli` run the same `Relay` class; the GUI only starts it, shows `last_look` and writes settings.

## Security
A short summary; details are in [SECURITY.md](SECURITY.md) and the STRIDE threat model in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

- **No network:** CPR makes no network calls and has no telemetry. Window text, clipboard contents and screenshots stay on the PC.
- **Safe by default:** dry-run is the default mode; *Ask me before each paste* shows the target window and text before every paste and Enter; Live is opt-in and goes through the Target check; max rounds defaults to 1 in `config.json`; the stop key is verified and the run bar always has Stop.
- **Right window, right box:** before pasting, CPR checks the target window is in front, the message box is empty and has keyboard focus, and the target is not busy; after pasting it verifies the text arrived. If a check fails it halts.
- **Guards against runaway loops:** size cap (60,000 characters), no repeated text, optional must-match regex per direction, stop-text banner, max rounds.
- **Untrusted input is validated:** profiles are parsed as JSON and normalised against defaults; `profiles.validate` rejects an unknown direction, copy mode or done-detection method, and any regex that does not compile, before a run starts.
- **Privacy of logs:** `logs\relay.log` holds window titles (and, only if you turn it on, the first line of each message); `logs\rounds\` holds full texts if saving is on, deleted after `keep_days`. Both are local and gitignored. The clipboard is restored and relayed text is kept out of clipboard history. See [docs/PRIVACY.md](docs/PRIVACY.md).
- **Supply chain:** pinned `requirements.txt`, Dependabot for pip and Actions, all Actions pinned to commit SHAs, least-privilege workflow tokens, a gitleaks scan over the full git history, and CodeQL (`security-extended`).

## Screenshots
| Relay tab | Windows high contrast on |
|---|---|
| ![Relay tab with the example profile](docs/screenshots/relay.png) | ![Relay tab using the Windows high contrast colours](docs/screenshots/relay_high_contrast.png) |

| Pick with mouse | After the pick |
|---|---|
| ![The window under the pointer is outlined with its title and program](docs/screenshots/lw_pick_hover.png) | ![The window is saved and matches exactly one window](docs/screenshots/lw_pick_done.png) |

| Waiting for you (hand-off) | Waiting for you (time-out) | Paused |
|---|---|---|
| ![Run bar: Waiting for you, do the action, then press Continue](docs/screenshots/lw_wait.png) | ![Run bar after a time-out](docs/screenshots/lw_wait_timeout.png) | ![Run bar while paused](docs/screenshots/lw_paused.png) |

The icon at every size, in colour, greyscale and 1-bit:

![CPR icon sizes 16 to 256 px in colour, greyscale and 1-bit](docs/screenshots/lw_icons.png)

| Target check (before a Live run) | Run bar (Ask me before each paste) |
|---|---|
| ![Target check showing both example windows and the next text](docs/screenshots/target_check.png) | ![Run bar asking to paste into the target window](docs/screenshots/run_bar.png) |

| Settings | Profile editor |
|---|---|
| ![Settings tab with setting cards](docs/screenshots/settings.png) | ![Profile editor, Source window tab](docs/screenshots/profile_editor.png) |

The screenshots are from v0.7.0 at 100 % scaling. They show only CPR windows with the shipped example profile and empty example windows titled *Source App* and *Target App*; the run bar shows its built-in example prompts. They contain no text from other apps and no personal paths.

## Requirements
- Windows 10 or 11, **x64**
- The release zip needs nothing else: `CopyPasteRelay.exe` is a single file with Python and its libraries built in
- To run from source: **Python 3.12** with tkinter (included in the python.org installer; see [Build, test and package](#build-test-and-package))
- Two apps whose message box and reply are visible to Windows UI Automation (most desktop and browser apps are; some custom-drawn apps are not)

## Install
1. Download **CopyPasteRelay-0.7.0.zip** from the [v0.7.0 release](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.7.0).
2. Verify the download (optional but recommended). In PowerShell:
   ```powershell
   Get-FileHash .\CopyPasteRelay-0.7.0.zip -Algorithm SHA256
   ```
   It must match the SHA-256 listed for that file in the [release notes](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases/tag/v0.7.0).
3. Unzip anywhere, for example `C:\Tools\CopyPasteRelay`, and keep `config.json`, `profiles\`, `refs\` and `docs\` next to `CopyPasteRelay.exe`. **Help** opens the guides in `docs\`, or the online guide when they are missing.
4. Run `CopyPasteRelay.exe`. It opens in **Dry-run**. Pick or edit a profile, press **Start**, and read what it reports.

The exe is not code-signed, so Windows SmartScreen may warn about an unknown publisher.

## How to use
The full guide, with every setting, is in [docs/USER_GUIDE.md](docs/USER_GUIDE.md). In short:

**1. Open both apps.** Put the source and the target windows on screen (not minimised).

**2. Make a profile.** The first time CPR opens, the **setup guide** walks you through it: pick the source window, pick the target window, and CPR reads both (read-only) to find the message box and Copy buttons. On the Relay tab you can also press **Pick with mouse** next to each window and click it, or use **New…** / **Edit…**:
- **Pick with mouse** (optional) hides CPR, outlines the window under the pointer with its title, and saves its exact title and program when you click. Esc cancels. **Choose from list…** lists visible windows instead (keyboard friendly). The line under it says how many windows match right now.
- **Find parts automatically…** lists message boxes, Copy and Stop buttons and message text; select one to outline it on screen, then *Use as message box*, *Use as Copy button*, and so on.
- **Test this profile** looks at both windows and shows the text that would be sent, without sending anything.

**3. Dry-run first.** Press **Start Dry-run** (Ctrl+Enter). CPR watches both windows and shows a *Dry-run result* with the text it would take and which checks pass. Nothing is clicked, copied, pasted or typed.

**4. Live with Ask me before each paste.** Switch to **Live**, turn **Ask me before each paste** on and press **Start Live (ask)**. The **Target check** shows both windows and the next text; choose the window if more than one matches, then start. Before each paste and each Enter, the floating run bar shows the target window title and the text: **Paste** / **Send** (or **F7**, or **Confirm** in the dock), **Skip** or **Stop**. After a full round the profile is marked *Tested*.

**5. Live when you trust it.** Turn *Ask me before each paste* off. After the Target check, CPR runs on its own until *Max rounds*, a check halts it, or you press **Stop** (run bar, dock, or **F9**). Live waits while you are typing or using the mouse. If an app needs a click, CPR waits for you: do it, then press **Continue** (F7). Press **F8** to pause any time.

**6. When it stops.** The halt report on the Relay tab says what happened, whether the text was taken, pasted and sent, and what to do next. After a halt the mode goes back to Dry-run.

**7. Hotkeys.** While a run is active: **F9** stop, **F8** pause / resume, **F7** confirm a paste or continue when CPR waits for you. Nothing is registered while idle unless you set an optional start key. Change them in Settings › Hotkeys; *Test the stop key* checks that CPR receives it.

**8. Settings.** Timing, safety checks for both directions, hotkeys, privacy (saving texts, retention, clipboard), display (reduce animations, text size) and advanced fallbacks. Changes apply to the next Start; **Save as defaults** writes `config.json` (and the direction checks into the selected profile). A dot on the Settings tab shows unsaved changes.

**9. Command line.** Flags preselect the GUI: `--dry-run | --live`, `--ask` (Ask me before each paste; `--step` = `--live --ask`), `--profile NAME`, `--start-at a|b|source|target|NAME`, `--max-rounds N`, `--autostart` (Live: opens the Target check, then counts down), `--seconds N`, `--config PATH`, `--version`. `--cli` runs the text mode in a console. `--screenshot PATH` (a development aid) saves a PNG of the window and exits. Details: [user guide](docs/USER_GUIDE.md#command-line).

## Settings and log files
| What | Where |
|---|---|
| General settings (written by **Save as defaults**; *Ask me before each paste*, window position and last profile are saved automatically) | `config.json` next to the exe (or in the project folder) |
| Profiles | `profiles\<name>.json`; `default_two_way.json` is the shipped example, `my_relay.json` is your private working profile (gitignored) |
| Button reference images (optional, for the pixel check) | `refs\*.png`; capture your own with `capture_refs.py` |
| Log | `logs\relay.log` (rotated at 2 MB, 3 old files kept; **⋯ › Open logs folder**) |
| Relayed texts (if *Save each relayed text* is on) | `logs\rounds\<timestamp>_r<round>_to_<target>.txt`, deleted after `privacy.keep_days` (30) |
| Deleted profiles | `profiles\.deleted\` (move one back to restore it) |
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
The self-test starts three fake windows, runs the real relay against them (it uses the clipboard while it runs) and checks two-way, one-way, text-stable, stop-text, same-text, must-match, clipboard restore, refusing an ambiguous window, a Live run with Ask me before each paste whose prompts must name the target window and preview the text, a hand-off before pasting, a time-out that waits for you, pause and Continue, and Pick with mouse on a fake window. CI compiles every Python file, runs pyflakes, the smoke tests (including tkinter GUI checks for keyboard access, the palette and the run bar) and a documentation link check, audits the pinned dependencies, builds the exe, checks the release zip and publishes it with `SHA256SUMS.txt` as a build artifact; it does not run the live self-test (that needs an interactive desktop). Contribution guidelines are in [CONTRIBUTING.md](CONTRIBUTING.md). Releasing is described in [docs/RELEASING.md](docs/RELEASING.md).

## FAQ / Troubleshooting
**A window shows "not found".**
Open the window and keep it on screen (not minimised). The title must match one of the profile's title patterns, and the program filter must match. Use **Pick with mouse** or **Choose from list…** to fill them in. Some browser windows are titled with the active tab only, so the pattern matches only while that tab is in front.

**It stops with "Message box not found" or "Message box isn't empty".**
The message box name in the profile doesn't match, or the target already holds a draft. Use **Find parts automatically…** and *Use as message box*; CPR never pastes over a draft.

**It stops with "More than one window matches".**
Two open windows fit the profile's pattern. Choose the right one in the Target check, or make the pattern more specific (add the program, or more of the title).

**It stops with "Same text as last time".**
That is the repeat guard. Wait for a new reply, or press **Allow this text once** in the halt report.

**It stops with "Looks like a secret".**
The text matched the password / key / card-number check. Check the text (**Open the text**), then **Allow this text once** if it is fine, or turn the check off in Settings › Safety.

**"Finished" is never detected.**
Set *How CPR knows it has finished* to **The text stops changing for a few checks** and raise *Quiet checks*; add a *Stop button name (pattern)* such as `^Stop` (advanced) if the app shows one while working.

**An app needs me to click something and CPR waits.**
That is *Wait for me* (or a *Hand off to me* step). Do the action in the window named on the run bar, then press **Continue** (F7). **Skip** goes on without waiting; **Stop** stops.

**The stop key isn't available.**
Another program registered it. Pick another key in Settings › Hotkeys (for example `Ctrl+Alt+F9`) and use **Test the stop key**. The run bar's Stop button always works.

More answers are in [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Documentation
| Document | What it covers |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Install, setup guide, profiles, Target check, run bar, modes, hotkeys, keyboard use, safety checks, privacy, logs |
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
