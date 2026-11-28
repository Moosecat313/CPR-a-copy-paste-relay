# User guide

How to install, set up and run **CPR — Copy-Paste Relay**. For a quick start see the [README](../README.md#how-to-use); for the profile file format see [PROFILES.md](PROFILES.md).

## Contents
- [What CPR does](#what-cpr-does)
- [Install](#install)
- [First run](#first-run)
- [The main window](#the-main-window)
- [Profiles](#profiles)
- [Window picker](#window-picker)
- [Probe](#probe)
- [Modes: dry-run, step, live](#modes-dry-run-step-live)
- [Hotkeys](#hotkeys)
- [Safety guards](#safety-guards)
- [Settings](#settings)
- [Command line](#command-line)
- [Logs and saved texts](#logs-and-saved-texts)
- [Responsible use](#responsible-use)

## What CPR does
CPR connects two windows that you already use:

- **Source (A):** the window whose finished output you want to forward.
- **Target (B):** the window that should receive it.

Each round, CPR (1) waits until the source is **done**, (2) copies the source's last reply, (3) pastes it into the target's message box and presses Enter, (4) in a **two-way** profile, waits for the target to start and finish and (5) copies the target's reply back into the source. A **one-way** profile stops after step 3 and waits for new text in the source before the next round.

CPR reads windows through Windows UI Automation (the same interface screen readers use). It does not hook, inject into or modify the other apps. It does bring a window to the front, move keyboard focus to its message box, use the clipboard and send Ctrl+V and Enter, exactly as you would by hand.

## Install
1. Download `CopyPasteRelay-<version>.zip` from the [latest release](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases) and check its SHA-256 (see [Install](../README.md#install)).
2. Unzip it to a folder you can write to, for example `C:\Tools\CopyPasteRelay`. Do not move `CopyPasteRelay.exe` away from `config.json`, `profiles\` and `refs\`.
3. Run `CopyPasteRelay.exe`. No installer, no admin rights, nothing is written outside that folder.

The folder after unzipping:

```text
CopyPasteRelay.exe
config.json
profiles\default_two_way.json
refs\source_idle_button.png, target_idle_button.png
LICENSE, README.md
```

CPR looks for `config.json` next to the exe, then one folder up, then the current folder, then the folder named by the `COPYPASTERELAY_HOME` environment variable. Optional: create your own shortcuts to the exe with flags (see [Command line](#command-line)), for example a *Step* shortcut with `--step --max-rounds 1`.

Windows SmartScreen may warn that the exe is from an unknown publisher; it is not code-signed. To run from source instead, see [Build, test and package](../README.md#build-test-and-package).

## First run
1. Open the two apps you want to connect and keep both windows visible (not minimised).
2. Start `CopyPasteRelay.exe`. The window opens on the **Relay** tab, mode **Dry-run**, profile **Two-way relay (example)**. That profile uses placeholder window titles (`Source App`, `Target App`), so both panels show **not found**.
3. Click **Edit** next to the profile. For each side use **Pick window…** to choose the real window, then **Probe…** to pick its message box and Copy / Stop buttons (see below). Click **Save profile**. A saved profile that you want to keep private can be named `my_relay`; CPR prefers `profiles\my_relay.json` automatically at startup.
4. Click **Start**. In Dry-run the panels update every poll with each window's state and the log lists what CPR *would* do. Nothing is pressed, copied or typed.
5. When the states look right (idle when the app is idle, busy while it works), move on to **Step** mode with *Max rounds* 1.

## The main window
- **Header:** logo, title, **Open logs** (opens the `logs` folder) and **Open config** (opens `config.json`).
- **Tabs:** **Relay**, **Settings**, **Log**.
- **Relay tab:**
  - *Profile* dropdown with **New** and **Edit**. A profile that has not been marked tested shows an **untested** tag.
  - Two **status panels** (Source and Target): window title, state pill (*done*, *busy*, *not found*), the blue-button check, whether a Stop button was seen, whether the message box is empty, and whether a stop-text banner is detected.
  - The **Loop** strip: *Source finishes → Copy to target → Target works → Copy back to source* (three steps for a one-way profile). The current step is highlighted.
  - **Run settings:** *Mode* (Dry-run / Step / Live), *Start with* (Source or Target), *Max rounds*, and *Last text sent* with an **Open rounds folder** button.
- **Bottom dock:** *Round progress* and *Current wait* meters, then **Start**, **Pause / Resume**, **Confirm**, **Stop**, **Save settings** and a status line with the hotkey reminder.

<p align="center"><img src="screenshots/relay.png" alt="Relay tab" width="540"></p>

## Profiles
A profile says which two windows to watch and how to read and send. Profiles live in `profiles\*.json`.

- **Choose** one in the dropdown (not possible while running).
- **New** opens the editor with a blank two-way profile; **Edit** changes the selected one. The editor has one card per side (A · Source, B · Target) with:
  - *Display name* and a short description
  - *Window*: title regexes (one per line) and a program filter (*must contain* / *must NOT contain*)
  - *Composer*: the UI Automation name of the message box (blank = the last edit box; `re:<regex>` allowed)
  - *Take text from*: **Box with a label + Copy button**, **Last Copy button after your message**, or **Last message text, read via UI Automation** (no Copy button needed)
  - *Done detection*: **Blue send/stop button + Stop button**, or **Text stable (no change for N polls)**
  - Optional button reference images for the pixel check
  - *Hard stop text*: a regex for a banner that must stop the relay, with an optional OCR of the strip above the message box
- The top of the editor sets **Two-way A ⇄ B** or **One-way A → B**, and the **Tested** flag.
- **Save profile** validates the profile (known modes, regexes that compile) and writes `profiles\<name>.json`.

The shipped `default_two_way.json` is only an example. Keep your working version as `my_relay.json`; it is gitignored if you clone the repository. The full field list is in [PROFILES.md](PROFILES.md).

## Window picker
**Pick window…** in the editor lists every visible top-level window (title, program, size). **Refresh** re-reads the list; **Select** fills in:

- a title regex (for titles of the form `page - app` it uses the page part plus the app name, so it survives small changes),
- the program filter (the exe file name), and
- the display name if it is blank.

Some browser windows use only the active tab as their title. The pattern then matches only while that tab is in front, so use the app name part of the title where possible.

## Probe
**Probe…** reads the selected side's window through UI Automation and never clicks, types or changes anything. It lists:

- **Message boxes** (Edit controls) with their names,
- **Buttons** such as Copy, Send and Stop,
- the **message text** it can read,
- a preview of what *Last message text* would return.

Select a row to outline it on screen, then use one of: **Use as composer**, **Use as Copy button**, **Use as Stop button**, **Read last message text**, or **Done = text stable**. The choice is written into the editor; **Save profile** keeps it. If the probe cannot read the window it says so; try keeping the window on screen and un-minimised, or use *text stable*.

The `uia_probe.py` script (`python uia_probe.py`) does the same from the command line for a profile's windows and prints the buttons, message boxes and key text it finds.

## Modes: dry-run, step, live
| Mode | Reads windows | Copies, pastes, presses Enter | Waits for you |
|---|---|---|---|
| **Dry-run** (default) | yes | **no** | no |
| **Step** | yes | yes | before every paste and every Enter (**Confirm** or **F8**) |
| **Live** | yes | yes | never (until max rounds, a halt or **F9**) |

- **Dry-run** shows what each window looks like and what the relay would do. It logs what it *would* take from each window and where it *would* paste. Use it every time you change a profile.
- **Step** performs the real actions but asks first. Use it with *Max rounds* 1 until you trust a profile. **F9** at a confirmation stops the run.
- **Live** asks for a confirmation when you press **Start** by hand ("Start live relay?"; the default answer is Cancel). It then runs without prompting.
- **Start with** chooses whether the first round begins by waiting for the source (**Source**) or for the target (**Target**; two-way profiles only, useful when the target already holds the next text to send back).
- **Max rounds** limits how many rounds a run does (a round is source → target, plus target → source in a two-way profile).

## Hotkeys
Global hotkeys work from any window, even while another app has focus.

| Key | Action |
|---|---|
| **F8** | Start (when idle); pause or resume (while running); confirm the pending paste or Enter (Step mode) |
| **F9** | Stop immediately (also from a Step confirmation) |

If another program already owns a hotkey, Windows does not register it for CPR; use the **Pause** / **Stop** buttons instead.

## Safety guards
CPR halts, logs the reason and does nothing further when any of these happens:

| Guard | Halts when |
|---|---|
| Window present | a watched window is not found (in Step or Live; Dry-run keeps watching and picks it up when it appears) |
| Stop text | the profile's stop-text regex matches the *current* banner (a hard stop checked in every wait) |
| Timeouts | the source or target does not reach the expected state in time (defaults: source 30 min, target step 4 h, 90 s to start working) |
| Empty text | the copied text is blank |
| Size cap | the text is longer than `safety.max_chars` (60,000 characters) |
| Must match | the first 300 characters do not match the profile's A → B or B → A regex |
| Same text twice | the identical text would be sent to the same side twice in a row (remembered across runs in `logs\state.json`) |
| Copy check | the clipboard did not change, or is empty, after pressing Copy |
| Target busy | the target is busy when CPR is about to paste |
| Composer | the target's message box is missing, not empty (it would overwrite a draft), or does not take keyboard focus |
| Foreground | the window cannot be brought to the front, or loses focus before the paste or the Enter |
| Paste check | the pasted text does not appear in the message box |
| Send check | the message box still holds text after Enter |
| Max rounds | the round limit is reached (a normal stop) |
| **F9** | you press it |

CPR never retries a failed paste or send. Fix the cause and start again.

## Settings
The **Settings** tab changes how CPR waits. Values apply the next time you press **Start**; **Save settings** writes them to `config.json`.

| Setting | Meaning | Default |
|---|---|---|
| Poll interval | Seconds between looks at each window | 2 s |
| Source / A reply timeout | How long to wait for the source to finish | 30 min |
| Target / B step timeout | How long to wait for the target to finish | 4 h |
| Wait for 'busy' after sending | How long to wait for the target to start working after a paste | 90 s |
| Stable polls before 'done' | Consecutive identical looks that count as done | 3 |
| Safety regex | Text sent source → target must match this (blank = anything); saved into the selected profile | blank |
| Pixel cross-check | Use the blue send/stop button test in profiles that enable it | on |
| Real mouse click fallback | If the Copy button's Invoke does not reach the clipboard, click it with the mouse | on |
| UIA SetValue fallback | If Ctrl+V cannot be verified, set the message box text through UI Automation | on |

Other keys in `config.json` (`waits.copy_wait_s`, `uia.paste_wait_s`, `uia.sent_wait_s`, `button.*`, `ocr.*`, `paths.*`) are for advanced use; edit the file with CPR closed.

## Command line
```text
CopyPasteRelay.exe [--dry-run | --step | --live] [--profile NAME] [--start-at source|target]
                   [--max-rounds N] [--autostart] [--seconds N] [--config PATH] [--cli]
```

| Flag | Meaning |
|---|---|
| `--dry-run` / `--step` / `--live` | Preselect the mode (default `--dry-run`) |
| `--profile NAME` | Profile name in `profiles\`, or a path to a `.json` file (default: `my_relay` if present, else `default_two_way`) |
| `--start-at` | `a`, `b`, `source`, `target`, or a side's display name |
| `--max-rounds N` | Override `safety.max_rounds` |
| `--autostart` | Start immediately instead of waiting for you to press Start or F8 |
| `--seconds N` | Dry-run only: stop watching after N seconds |
| `--config PATH` | Use another `config.json` |
| `--cli` | Run in a console (text mode) instead of the GUI |

Example shortcut targets:

```text
CopyPasteRelay.exe --step --autostart --max-rounds 1
CopyPasteRelay.exe --live --autostart --max-rounds 10
```

## Logs and saved texts
All paths are relative to the folder that holds `config.json`.

| File | Content |
|---|---|
| `logs\relay.log` | Every look, state change, copy, paste, Enter and halt reason, with timestamps; also shown on the **Log** tab |
| `logs\rounds\<yyyymmdd-hhmmss>_r<round>_to_<target>.txt` | The full text of each relayed message |
| `logs\state.json` | SHA-1 digests used by the same-text guard |

The log does not rotate; delete old files when you like. They contain window titles and the first line of each relayed message, and the rounds folder holds full texts, so treat them as private (see [PRIVACY.md](PRIVACY.md)).

## Responsible use
CPR sends keystrokes and text on your behalf. Use it only with your own apps and accounts, keep an eye on the first runs, start with *Max rounds* 1, and respect each app's terms of service and usage limits; some services forbid automation. Read the [disclaimer](../README.md#disclaimer).
