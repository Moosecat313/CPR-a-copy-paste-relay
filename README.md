<p align="center">
  <img src="assets/relay_logo_header.png" width="168" alt="CPR logo: a gold sunburst ring around a clipboard and document">
</p>

<h1 align="center">CPR — Copy-Paste Relay</h1>

<p align="center">
  Hands-free text relay between two Windows apps, using UI Automation.<br>
  <a href="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml"><img src="https://github.com/Moosecat313/CPR-a-copy-paste-relay/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Windows-10%2F11-08183A?logo=windows" alt="Windows">
  <img src="https://img.shields.io/badge/Python-3.12-C9A259" alt="Python 3.12">
  <img src="https://img.shields.io/badge/license-MIT-C9A259" alt="MIT license">
</p>

CPR watches a **source** window and a **target** window. When the source finishes a reply, CPR copies the text, pastes it into the target's composer, and presses Enter. In a two-way profile it waits for the target to finish and sends that reply back. A built-in GUI (navy and gold, with the logo above) lets you pick windows, probe their controls, and run the loop in a safe dry-run before anything is typed.

It is a **Windows** app. It never talks to an API; it drives the windows you already have open, the same way you would copy and paste by hand.

## Screenshots

<p align="center">
  <img src="docs/images/gui_main.png" width="720" alt="CPR main window, Relay tab, example two-way profile">
</p>

<p align="center">
  <img src="docs/images/gui_settings.png" width="350" alt="Settings tab">
  &nbsp;
  <img src="docs/images/gui_profile_editor.png" width="350" alt="Profile editor">
</p>

The screenshots show only the CPR window, with no conversation text from other apps.

## Features

- **Dry-run, Step, and Live** modes (see [Usage](#usage))
- **Profiles** in `profiles\` — one-way or two-way, any two visible windows
- **Window picker** lists visible top-level windows (title + program)
- **Probe** reads a window through UI Automation (read-only): list candidate composers, Copy / Send / Stop buttons, and message text, outline an element on screen, and assign it
- **Copy modes**: a labelled box plus Copy button, the last Copy button after your message, or the last message text read directly
- **Done detection**: the blue send/stop button plus a Stop button, or “text stable for N polls”
- Optional **stop text** (regex) as a hard stop, with an OCR fallback
- **F8** start / pause / confirm, **F9** always stops
- Safety guards on every profile (empty text, size cap, same text twice, busy target, “must match” regexes, max rounds)
- Single-file **`.exe`** built with PyInstaller, logo used as the window and taskbar icon

The shipped example profile is `profiles/default_two_way.json` (**Two-way relay (example)**). It uses placeholder window titles, not a real setup. Point it at your own windows with **Pick window…** and **Probe…**, or keep a private `profiles/my_relay.json` (gitignored) as your working profile. If `my_relay.json` is present, CPR uses it when you do not pass `--profile`.

## Install from source

You need **Windows 10/11** and **Python 3.12**.

```bat
git clone https://github.com/Moosecat313/CPR-a-copy-paste-relay.git
cd CPR-a-copy-paste-relay
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -U pip
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python relay.py
```

`config.json` and `profiles\` are read from the project folder. Logs go to `logs\relay.log` (created on first run).

## Build the exe

```bat
.venv\Scripts\pyinstaller --noconfirm --clean CopyPasteRelay.spec
copy dist\CopyPasteRelay.exe .
```

The theme assets (logo, header, icon) are bundled inside the exe. `config.json`, `profiles\`, and `refs\` are still read from the folder next to the exe, so you can edit profiles without rebuilding. You can also download a pre-built exe from [Releases](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases) when one is published.

## Usage

```bat
# GUI (default) — flags preselect the mode
CopyPasteRelay.exe
CopyPasteRelay.exe --dry-run
CopyPasteRelay.exe --step --max-rounds 1
CopyPasteRelay.exe --live --max-rounds 10
CopyPasteRelay.exe --profile default_two_way
CopyPasteRelay.exe --profile path\to\my_profile.json

# From source
.venv\Scripts\python relay.py --step --profile default_two_way

# Text-only console (no GUI)
.venv\Scripts\python relay.py --cli --dry-run --seconds 10
```

| Mode | What it does |
| --- | --- |
| **Dry-run** (default) | Read-only. Finds windows, reports state, and logs what it *would* copy or paste. Nothing is clicked, copied, pasted, or typed. |
| **Step** | Real copy / paste / Enter, but it waits for you to confirm every paste and every Enter (**F8** or **Confirm**). |
| **Live** | Fully automatic. The GUI asks once if you start Live by hand. **F9** stops it at any time. |

Other useful flags: `--autostart` (start as soon as the window opens), `--max-rounds N`, `--start-at source` or `--start-at target` (also `a` / `b`, or an endpoint display name), `--seconds N` (dry-run auto-close), `--config path`, `--cli`.

### Hotkeys

| Key | Action |
| --- | --- |
| **F8** | Start, or pause / resume, or confirm the pending Step-mode action |
| **F9** | Stop immediately |

### Profiles, window picker, and probe

A profile is a JSON file in `profiles\` that names the two windows (A = source, B = target), how to read a reply, how to tell a window is done, and whether the relay is one-way (A → B) or two-way (A ⇄ B).

**To create one in the GUI:**

1. On the Relay tab, click **New** (or **Edit** for the selected profile).
2. For A and for B, click **Pick window…** and choose a visible window. That fills the title pattern and the program filter.
3. Click **Probe…**. CPR reads the window through UI Automation (it does not click or type). Click a row to outline that element on screen, then **Use as composer**, **Use as Copy button**, **Use as Stop button**, **Read last message text**, or **Done = text stable**.
4. Choose **Take text from** and **Done detection**, set the direction and optional safety regexes, and **Save profile**.
5. Run **Dry-run**, then **Step**, and only then **Live**. Leave **Tested** unchecked until you have proven it.

The schema, every field, and a full example are in [docs/profiles.md](docs/profiles.md). Use `--profile NAME` (a file stem in `profiles\`, or a path to a `.json`) from the command line.

### Safety guards

These always apply, on every profile:

- No empty text, and nothing longer than `safety.max_chars` (default 60,000)
- The same text is never sent twice in a row to the same side of the same profile (`logs/state.json`)
- The target composer must be empty, and the target must not already be busy
- Optional A → B and B → A “must match” regexes
- Optional stop-text banner (for example a usage-limit message) is a hard stop
- `safety.max_rounds` caps how many times the loop can run
- **F9** always stops; a missing window is retried until it reappears or you stop

Sent text is saved under `logs/rounds/` so you can see what went out. Those files stay on your machine and are gitignored.

## Limitations

- **Windows only.** UI Automation, the exe, and the hotkeys are Windows-specific.
- Some browser windows only expose the **active tab** as the window title. A title pattern will not match if another tab is in front.
- Some apps expose a tiny accessibility tree on the first query; CPR retries once. A few windows can fail accessibility entirely; the picker lists every visible window so you can try another.
- The shipped example profile is a starting point with placeholder titles. Prove a profile in Dry-run and Step before Live.
- Pixel-button references in `refs\` are examples of a round blue send/stop button. Use **text stable** if that does not apply, or capture new references with `capture_refs.py`.
- CPR can only automate what the UI exposes. If an app has no accessible composer or no way to read the last reply, a profile will not be reliable.

## Responsible use

Only automate **your own** apps and accounts. CPR is a local helper that types into windows you already control; it is not a way to drive someone else’s session, bypass a service, or evade rate limits. Respect each app’s terms of service and usage limits. A usage-limit banner can be configured as a hard stop — use that rather than retrying against a block. Review Dry-run and Step output before you leave anything in Live, and do not commit logs, round files, or screenshots of other people’s (or your own) conversations.

## License

[MIT](LICENSE) — copyright Chris Monoxide, 2026.
