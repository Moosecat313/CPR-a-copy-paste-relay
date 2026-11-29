# User guide

How to install, set up and run **CPR — Copy-Paste Relay**. For a quick start see the [README](../README.md#how-to-use); for the profile file format see [PROFILES.md](PROFILES.md).

## Contents
- [What CPR does](#what-cpr-does)
- [Install](#install)
- [First run: the setup guide](#first-run-the-setup-guide)
- [The main window](#the-main-window)
- [Profiles](#profiles)
- [Pick window and Find parts](#pick-window-and-find-parts)
- [Modes: Dry-run, Step, Live](#modes-dry-run-step-live)
- [The Target check](#the-target-check)
- [The run bar](#the-run-bar)
- [When CPR stops](#when-cpr-stops)
- [Hotkeys](#hotkeys)
- [Keyboard and accessibility](#keyboard-and-accessibility)
- [Safety checks](#safety-checks)
- [Settings](#settings)
- [Command line](#command-line)
- [Logs, saved texts and privacy](#logs-saved-texts-and-privacy)
- [Responsible use](#responsible-use)

## What CPR does
CPR connects two windows that you already use:

- **Source (A):** the window whose finished output you want to forward.
- **Target (B):** the window that should receive it.

Each round, CPR (1) waits until the source has **finished**, (2) copies the source's last reply, (3) pastes it into the target's message box and presses Enter, (4) in a **two-way** profile, waits for the target to start and finish and (5) copies the target's reply back into the source. A **one-way** profile stops after step 3 and waits for new text in the source before the next round.

CPR reads windows through Windows UI Automation (the same interface screen readers use). It does not hook, inject into or modify the other apps. It does bring a window to the front, move keyboard focus to its message box, use the clipboard and send Ctrl+V and Enter, exactly as you would by hand. Your clipboard is put back afterwards.

## Install
1. Download `CopyPasteRelay-<version>.zip` from the [latest release](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases) and check its SHA-256 (see [Install](../README.md#install)).
2. Unzip it to a folder you can write to, for example `C:\Tools\CopyPasteRelay`. Keep `CopyPasteRelay.exe` next to `config.json`, `profiles\` and `refs\`.
3. Run `CopyPasteRelay.exe`. No installer, no admin rights, nothing is written outside that folder.

```text
CopyPasteRelay.exe
config.json
profiles\default_two_way.json
refs\source_idle_button.png, target_idle_button.png
README.md
```

CPR looks for `config.json` next to the exe, then one folder up, then the current folder, then the folder named by the `COPYPASTERELAY_HOME` environment variable. If the folder is read-only (for example inside `Program Files`), CPR tells you and asks you to move it.

Only one CPR runs at a time; starting it again brings the open window to the front. Windows SmartScreen may warn that the exe is from an unknown publisher; it is not code-signed. To run from source, see [Build, test and package](../README.md#build-test-and-package).

## First run: the setup guide
The first time CPR opens (and whenever you choose **⋯ › Setup guide**), a five-step guide appears:

1. **What CPR does** and the three modes.
2. **Pick the source window** from the list of open windows (type to filter, Enter to choose).
3. **Pick the target window** the same way.
4. **Find the parts:** CPR reads both windows (read-only) and suggests the message box, the Copy button and how to tell the app has finished. You can change each suggestion.
5. **Save and Dry-run:** the profile is saved (as `my_relay` if you don't have one yet) and a Dry-run starts, so you can see what CPR would send. Nothing is sent.

You can skip the guide and use **New…** on the Relay tab instead. The shipped **Two-way relay (example)** profile uses placeholder window titles (`Source App`, `Target App`), so both panels show *not found* until you edit it.

## The main window
- **Header:** the CPR logo (it follows the theme: navy in Light, gold on navy in Dark, your text colour in high contrast), the mode badge (*Dry-run* / *Step* / *Live*, each with an icon), **Help** (F1) and the **⋯** menu (open logs folder, open `config.json`, open profiles folder, setup guide, About CPR). If the stop key isn't available a warning bar appears here.
- **Relay tab:** the profile row (**New…**, **Edit…**, **Manage ▾**), the profile's *Tested* tag and description, the halt report (when CPR has stopped), one panel per window (state, the window title, whether its message box is empty, and the time it was last looked at), the Dry-run result, **Run** (mode, start with, max rounds) and **Loop** (the four steps, the current step, the checks in force, and the last text sent with **Open** and **Folder**).
- **Settings tab:** see [Settings](#settings). A dot on the tab means there are unsaved changes.
- **Log tab:** everything CPR did. Window titles and text are hidden unless you switch on *Show window titles and text*; **Copy log for sharing** always copies the hidden version.
- **Control dock (always visible):** the *Rounds* and *Current wait* meters, **Start …** (the label names the mode, for example *Start Step run*), **Stop**, **Pause** and **Confirm**, with a status line and the current keys. Start is the highlighted button while CPR is idle; while a run is active, Stop is the red one (in high contrast it has the Highlight fill instead).

![The Relay tab with the example profile](screenshots/relay.png)

The window remembers its size and position and the last profile you used (in `config.json`). It works down to 640×480 (also at 150 % display scaling): the panels stack, the tabs scroll, and the control dock and the dialog buttons stay visible.

## Profiles
A profile describes one pairing: which window is the source and which the target, how to read each reply, how to tell each window has finished, the direction (one-way or two-way) and the optional checks per direction. Profiles are JSON files in `profiles\` (format: [PROFILES.md](PROFILES.md)).

- **New…** / **Edit…** open the profile editor with the profile name, the direction (**Two-way** or **One-way**) and three tabs: **Source window (A)**, **Target window (B)** and **Checks**. Basic fields come first; *Show advanced options* reveals the rest. Hover a field for a short explanation. **Save** and **Cancel** stay visible at the bottom.
- Under each window pattern a line says how many windows match **right now** ("Matches 1 window: …", or *Matches no open window right now*). A pattern that would match every window is refused unless a program is also set.
- **Test this profile** looks at both windows (read-only) and shows what would be sent and which checks pass.
- **Manage ▾** has **Duplicate**, **Rename**, **Delete** (moved to `profiles\.deleted\`, so it can be restored), **Import…**, **Export…** and **Restore the example profile**.
- **Tested** is set by CPR, not by you: after a full Step round the profile is marked *Tested* with the date. Changing the windows or how they are read clears it.
- `profiles\my_relay.json` is your private working profile (gitignored). Without `--profile`, CPR opens the profile you used last, else `my_relay`, else the example.

## Pick window and Find parts
- **Pick window…** lists visible windows with their icon, title, program and size. Type to filter, then Enter or double-click. It fills in an exact title pattern and the program.
- **Find parts automatically…** reads one window through UI Automation (read-only) and lists candidates in plain words: *message box*, *copy button*, *send/stop button*, *message text*. Select a row to outline it on screen, then use it: *Use as message box*, *Use as Copy button*, *Use as Stop button*, *Read the last message text*, or *Finished = text stops changing*.

## Modes: Dry-run, Step, Live
| Mode | What happens |
|---|---|
| **Dry-run** (default) | Read-only. CPR watches both windows and shows the *Dry-run result*: the text it would take (first 300 characters), its size, the target, and whether each check passes. Nothing is clicked, copied, pasted or typed. |
| **Step** | Real actions, but every paste and every Enter waits for you on the run bar. Use it for the first real rounds of a new profile. |
| **Live** | Runs on its own until *Max rounds*, a check stops it, or you press Stop. Waits while you are using the keyboard or mouse. |

After CPR stops for any reason other than you pressing Stop, the mode goes back to Dry-run so the next Start is safe.

## The Target check
Before every Step or Live run (also from a shortcut with `--autostart`), the Target check shows:

- each side's **full window title and program**, with **Show on screen** to outline it;
- if more than one window matches a side, a list to **choose the right one** (CPR won't guess);
- the message box it will use, and whether it is empty;
- a **preview of the next text** and the checks that apply to it;
- the mode, rounds, saving and clipboard settings, the stop key, and whether Live waits for you;
- switches you must turn on to start a Live run with an untested profile, or when the stop key isn't available. They sit just above the buttons, next to the *To start: …* line that asks for them, so they are visible even in a small window.

**Cancel** is the default button. **Check again** looks at both windows once more. The start button names the action: **Start Step run** or **Start Live**. CPR then sticks to the windows you confirmed: if one closes, its title stops matching, or it belongs to another program, the run stops with *The window changed* or *The window was closed*.

A Live run started from a shortcut counts down for 5 seconds (Settings › Safety) on the run bar with a **Cancel** button before the first action.

![The Target check before a Live run, with two example windows](screenshots/target_check.png)

## The run bar
While a run is active a small bar floats at the top of the screen, above other windows. It shows the mode, the round, the current action and **Pause**, **Stop** and **Details** (brings the main window back). It never takes keyboard focus, so the app CPR is typing into keeps it. Drag it to move it; click the CPR mark to bring the main window back.

In **Step** mode it asks before each action:

- *Paste N characters into ‹target›?* with the target's full window title and message box, the first lines of the text, and **Paste**, **Skip** (don't paste this text) and **Stop**;
- *Press Enter (send) in ‹target›?* with **Send** and **Stop**.

The confirm key (F7) and the dock's **Confirm** do the same as **Paste** / **Send**; the pause key never does.

![The run bar asking before a paste](screenshots/run_bar.png)

The taskbar button flashes and a tray message appears when CPR stops or needs you.

## When CPR stops
The halt report on the Relay tab says, in plain words:

- **what happened** (for example *Message box isn't empty* or *More than one window matches*);
- **what CPR did and didn't do:** ✓ took the text, ✓ pasted it, ✗ didn't press Enter; or *?* when it can't be sure (for example you pressed Stop just as it pasted);
- **what to do next**, with buttons such as *Open the text*, *Allow this text once*, *Choose the window*, *Edit profile*, *Copy details*.

When you press Stop, the report says whether anything was pasted or sent before it stopped. See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for every message.

## Hotkeys
| Key (default) | Works | Action |
|---|---|---|
| **F9** | while a run is active | Stop |
| **F8** | while a run is active | Pause / resume (never confirms) |
| **F7** | while a Step prompt is waiting | Confirm the paste or Enter |
| *(off)* | while idle, if you set one | Start: opens the Target check |

Keys are registered only while they are needed, so they don't steal F7–F9 from other programs the rest of the time. CPR checks that Windows really gave it each key. If another program already uses the stop key, CPR shows a warning, the Target check asks you to acknowledge it, and the run bar's Stop button is your stop. Change keys in **Settings › Hotkeys** (for example `Ctrl+Alt+F9`; a letter or digit needs Ctrl, Alt or Win) and press **Test the stop key**.

## Keyboard and accessibility
- Switches show **On** or **Off** beside them, like Windows settings.
- Every button, switch and field is reachable with **Tab** and shows a focus ring (a 2-pixel ring in the text colour with a thin inner ring). Mode buttons move with the arrow keys.
- **Alt + underlined letter** activates a control (for example Alt+P for the profile list); **Ctrl+Enter** starts; **Ctrl+1**, **Ctrl+2**, **Ctrl+3** (or Ctrl+Tab) switch tabs; **Esc** cancels a dialog; **F1** opens help.
- Controls have names and descriptions for screen readers, and status changes (stopped, waiting for you, finished) are announced.
- **Settings › Display › Text size** makes all text larger (100–150%). Dialogs can be resized and always fit on the screen.
- **High contrast:** when Windows high contrast is on, CPR uses your Windows high-contrast colours everywhere, including the run bar, and switches as soon as you turn it on or off. States are always shown with an icon and a word, never by colour alone. **Stop** has the Highlight fill so it stands out from Pause and Details, and unavailable buttons have a dashed edge so they don't look clickable.
- **Reduce animations** (Settings › Display) turns off CPR's short fades; they are also off when *Animation effects* is off in Windows.

## Safety checks
Every run checks, before taking or pasting text:

| Check | What it stops |
|---|---|
| Empty text | Nothing to send |
| Largest text | Text over `safety.max_chars` (60,000) |
| Same text | The same text as last time on that side (*Allow this text once* lets it through) |
| Looks like a secret | Text that looks like a private key, password or token assignment, access key, or card number (Settings › Safety) |
| Must match | Optional pattern per direction, A → B and B → A (Settings › Safety or the editor's Checks tab) |
| Message box empty | CPR never pastes over a draft |
| Target busy | The target must have finished before CPR pastes |
| Right window | Exactly one matching window, the one you confirmed, in front, with focus in its message box |
| Stop text | An optional pattern (for example a usage-limit banner) that ends the run |
| Max rounds | Stops after N rounds (default 1) |
| You're using the PC | Live waits until you've left the keyboard and mouse alone for a moment |

## Settings
Each setting is a card with a short description. Changes apply to the next Start. **Save as defaults** writes them to `config.json` (and the direction checks to the selected profile); **Revert…** undoes unsaved changes. Each section has **Reset to defaults…** (asks first; nothing is saved until you press Save as defaults). The Display settings *App theme* and *Reduce animations* apply and save right away.

| Section | Settings |
|---|---|
| Timing | Check every (seconds), how long the source and target may take (minutes), time for the app to start working, quiet checks before "finished" |
| Safety | Must-match patterns A → B and B → A, largest text, countdown before an auto-started Live run, the secret check, Live waits while you use the PC |
| Hotkeys | Stop, pause, confirm and optional start key, with live status; **Test the stop key** |
| Privacy | Save each relayed text, delete saved texts after N days, write the first line of each text to the log, put the clipboard back, keep relayed text out of clipboard history; **Delete saved texts now** |
| Display | App theme (System, Light or Dark; high contrast follows Windows), reduce animations, text size (next start) |
| Advanced | The round send/stop button pixel check, click Copy with the mouse as a fallback, fill the message box directly as a fallback |

## Command line
```text
CopyPasteRelay.exe [--dry-run | --step | --live] [--profile NAME] [--start-at SIDE] [--max-rounds N]
                   [--autostart] [--seconds N] [--config PATH] [--cli] [--screenshot PATH] [--version]
```

| Flag | Meaning |
|---|---|
| `--dry-run` / `--step` / `--live` | Preselect the mode (default `--dry-run`) |
| `--profile NAME` | Profile name in `profiles\`, or a path to a `.json` file (default: last used, else `my_relay`, else the example) |
| `--start-at` | `a`, `b`, `source`, `target`, or a side's display name |
| `--max-rounds N` | Override `safety.max_rounds` |
| `--autostart` | Start without pressing Start. Step and Live still open the Target check; Live then counts down |
| `--seconds N` | Dry-run only: stop watching after N seconds |
| `--config PATH` | Use another `config.json` |
| `--cli` | Run in a console (text mode) instead of the GUI; Live counts down there too |
| `--screenshot PATH` | Development aid: open the GUI, save a PNG of the window after `--seconds` (default 6) and exit |
| `--version` | Print the version and exit |

Example shortcut targets:

```text
CopyPasteRelay.exe --step --autostart --max-rounds 1
CopyPasteRelay.exe --live --autostart --max-rounds 10
```

## Logs, saved texts and privacy
All paths are relative to the folder that holds `config.json`.

| File | Content |
|---|---|
| `logs\relay.log` | Every look, state change, copy, paste, Enter and halt reason with timestamps and window titles; the first line of each text only if *Write the first line of each text to relay.log* is on. Rotated at 2 MB, three old files kept |
| `logs\rounds\<yyyymmdd-hhmmss>_r<round>_to_<target>.txt` | The full text of each relayed message, if *Save each relayed text* is on; deleted after `privacy.keep_days` (30) |
| `logs\state.json` | SHA-1 digests used by the same-text check (not the text) |

Treat these files as private. More in [PRIVACY.md](PRIVACY.md).

## Responsible use
CPR sends keystrokes and text on your behalf. Use it only with your own apps and accounts, watch the first runs in Step mode, start with *Max rounds* 1, and respect each app's terms of service and usage limits; some services forbid automation. Read [RESPONSIBLE_USE.md](RESPONSIBLE_USE.md) and the [disclaimer](../README.md#disclaimer).
