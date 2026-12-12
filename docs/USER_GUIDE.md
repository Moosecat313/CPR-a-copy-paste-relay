# User guide

How to install, set up and run **CPR — Copy-Paste Relay**. For a quick start see the [README](../README.md#how-to-use); for the profile file format see [PROFILES.md](PROFILES.md).

## Contents
- [What CPR does](#what-cpr-does)
- [Install](#install)
- [First run: connect two windows](#first-run-connect-two-windows)
- [The home screen](#the-home-screen)
- [Saved connections and profiles](#saved-connections-and-profiles)
- [Choosing a window: Pick with the mouse or from a list](#choosing-a-window-pick-with-the-mouse-or-from-a-list)
- [Modes: Dry-run and Live](#modes-dry-run-and-live)
- [When CPR needs you: Wait for me, Hand off and Continue](#when-cpr-needs-you-wait-for-me-hand-off-and-continue)
- [The Safety check](#the-safety-check)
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

Each round, CPR (1) waits until the source has **finished**, (2) copies the source's last reply, (3) pastes it into the target's chat box and presses Enter, (4) in a **two-way** profile, waits for the target to start and finish and (5) copies the target's reply back into the source. A **one-way** profile stops after step 3 and waits for new text in the source before the next round.

CPR reads windows through Windows UI Automation (the same interface screen readers use). It does not hook, inject into or modify the other apps. It does bring a window to the front, move keyboard focus to its chat box, use the clipboard and send Ctrl+V and Enter, exactly as you would by hand. Your clipboard is put back afterwards.

## Install
1. Download `CopyPasteRelay-<version>.zip` from the [latest release](https://github.com/Moosecat313/CPR-a-copy-paste-relay/releases) and check its SHA-256 (see [Install](../README.md#install)).
2. Unzip it to a folder you can write to, for example `C:\Tools\CopyPasteRelay`. Keep `CopyPasteRelay.exe` next to `config.json`, `profiles\` and `refs\`.
3. Run `CopyPasteRelay.exe`. No installer, no admin rights, nothing is written outside that folder.

```text
CopyPasteRelay.exe
config.json
profiles\default_two_way.json
refs\source_idle_button.png, target_idle_button.png
docs\  (the guides that Help opens)
README.md, CHANGELOG.md
```

CPR looks for `config.json` next to the exe, then one folder up, then the current folder, then the folder named by the `COPYPASTERELAY_HOME` environment variable. If the folder is read-only (for example inside `Program Files`), CPR tells you and asks you to move it.

Only one CPR runs at a time; starting it again brings the open window to the front. Windows SmartScreen may warn that the exe is from an unknown publisher; it is not code-signed. To run from source, see [Build, test and package](../README.md#build-test-and-package).

## First run: connect two windows
Pick two windows. Preview the connection. Start the relay. You don't need a profile first. The step rail at the top (**Pick › Check › Preview › Live**) shows where you are, and the banner under it says the one next step.

1. Open both chat windows, then press **Pick App A** and click the first one. Do the same for **Pick App B**. CPR looks at each window read-only; nothing is typed, clicked or sent while it looks. The card you need next has a gold outline and says *Start here*. Each card's **⋮** menu offers **Pick with the mouse** and **Choose from a list**; **Look again** checks the window again.
2. **Which way?** starts as **A → B**: App A copies, App B pastes. The middle button makes it two-way, the last one reverses it (**A ← B**). The sentence under the cards spells out where the text goes.
3. **Preview (Dry-run)** shows what CPR would take and where it would go. Nothing is sent. Any unresolved choice stays visible.
4. **Start Live** opens the Safety check. New or changed connections ask before each paste and each Enter. You answer on the run bar.
5. **More options › Save connection** (or Ctrl+S) saves the setup, never permanent permission to run Live.

Gold outlines show the chat boxes found while setting up. Dashed outlines show candidates. They never take focus and go away when a run starts. Turn them off in **Settings › Display**. The older setup guide is still under **⋮ › Setup guide**.

## The home screen
- **Step rail and banner:** **Pick › Check › Preview › Live**, with ✓ on the steps that are done and *next* on the one to do. The banner repeats it in words, for example *Ready. Press Preview to try it.* A stop with a problem turns it red with ✗.
- **App A and App B cards:** each shows the app name, the window title and its state (*Not picked yet*, *Looking…*, *Ready*, or what to fix). Give them your own names in **Settings › Names**; that changes the label only, not how CPR finds the window.
- **Which way?:** three buttons, **A → B**, **A ⇄ B** (two-way) and **A ← B**, one Tab stop (move with ← / →), with the direction also spelled out in words. On a narrow window the cards stack.
- **Safety chips:** *Ask before each paste*, how many rounds, the stop key and *Local only, stays on this PC*. Click the first chip to switch Ask, the others to change rounds or keys.
- **Main button and Stop:** one gold button names the next step (Pick App A, Pick App B, Preview, Start Live). **Stop** is always in the same place, next to it, and is greyed out while nothing runs. Active runs show the current phase, round and labelled Stop, Pause and Continue.
- **Preview details:** the outcome and **Dry-run: nothing sent** come first, with what CPR would copy from App A and where it would paste it. Expand **Details** for every check; unresolved items are always shown.
- **More options:** the mode, rounds, first sender, Ask, Wait for me, technical window details and connection actions (Save, New, Edit details, Manage). **Saved connections** (the folder icon, Ctrl+O) is one click away.
- **Header:** the opacity slider (◐), **Settings** (gear), **Help** and **⋮** (Log, Setup guide, About). **Esc** returns to the home screen and restores keyboard focus to the control that opened the page.

Changing a window or the direction drops the preview and turns *Ask* back on. Discovery results for a window you have since replaced are thrown away.

### Icons
CPR uses one outline icon set (from the open-source Lucide set, ISC License, built into CPR; see [NOTICE](../NOTICE)) with gold for the next step. Hover or Tab to an icon to see its name and shortcut. Controls where a mix-up matters keep their words: *Dry-run* / *Live*, *Preview* / *Start*, *Paste* / *Send*, *Confirm* / *Pause*, *Stop*, *Tested* / *Ready*, and every warning.

| Icon | Meaning | Icon | Meaning |
|---|---|---|---|
| pointer clicking | Pick a window with the mouse | app window | Open both chat windows / show CPR |
| circular arrows | Look at the window again (read-only) | magnifier | Preview (Dry-run) |
| play | Start / Continue | pause | Pause |
| square | Stop | open folder | Saved connections |
| plus | New connection | disk | Save the connection |
| three dots | More / Manage | gear | Settings |
| arrow right / left / both | A → B, A ← B, two-way | document | Log |
| question mark | Help | check / warning / cross | Ready / needs you / problem |

![The home screen: App A and App B, the direction, and the next step](screenshots/home.png)

### Opacity and staying out of the way
- **Opacity:** the slider at the top of the main window (◐ 30–100 %, also under **Settings › Display**) makes the CPR window and the run bar see-through, so you can watch the windows behind them. It applies right away and is remembered. Below 70%, text may be harder to read. Use **Settings > Display > Reset to 100%** to restore a fully opaque window and run bar. With the keyboard: Tab to it, then ← / → (5 % a step), Page Up / Page Down (10 %), Home / End (30 % / 100 %). Anything that needs you is always fully opaque: the paste and Enter prompts, *Waiting for you*, the report after a stop with a problem, and all dialogs.
- **Behind your apps while CPR works:** when you start a run (Dry-run or Live), the CPR window moves behind all your other windows, without taking the focus, so it never covers the Source or Target window. The run bar stays behind your apps too. When the run ends the CPR window comes back in front. To reach CPR during a run, click its taskbar button, or use the keys (F9 stop, F8 pause, F7 continue).
- **Forward when CPR needs you:** an Ask prompt or *Waiting for you* puts the run bar on top of everything, fully opaque, and flashes the taskbar button (still without taking the focus); after you answer it goes back behind. A stop with a problem brings the CPR window forward with the report.
- Prefer the run bar always visible? Turn on **Settings › Display › Keep the run bar on top**.
- Don't want the gold setup outlines? Turn off **Settings › Display › Outline chat boxes while setting up** (on by default).

![The CPR window at 60 % opacity, with the example window showing through](screenshots/lw_opacity.png)

![During a Dry-run CPR stays behind the example window](screenshots/lw_behind.png)

The window remembers its size and position and the last profile you used (in `config.json`). It works down to 640×480 (also at 150 % display scaling): the panels stack, the tabs scroll, and the control dock and the dialog buttons stay visible.

## Saved connections and profiles
**Saved connections** (the folder icon, Ctrl+O) lists each connection with its name, apps, direction, last use, tested scope and whether both windows are open right now. **Open** loads it and rechecks both windows (read-only); nothing starts by itself, and a Live run still needs the Safety check. The list also has New, Duplicate, Rename, Remove, Import and Export.

A connection is stored as a profile. A profile describes one pairing: which window is the source and which the target, how to read each reply, how to tell each window has finished, the direction (one-way or two-way) and the optional checks per direction. Profiles are JSON files in `profiles\` (format: [PROFILES.md](PROFILES.md)).

- **Edit** (pencil) opens the profile editor with the profile name, the direction (**Two-way** or **One-way**) and three tabs: **Source window (A)**, **Target window (B)** and **Checks**. Basic fields come first; *Show advanced options* reveals the rest. Hover a field for a short explanation. **Save** and **Cancel** stay visible at the bottom.
- Under each window pattern a line says how many windows match **right now** ("Matches 1 window: …", or *Matches no open window right now*). A pattern that would match every window is refused unless a program is also set.
- **Test this profile** looks at both windows (read-only) and shows what would be sent and which checks pass.
- **Manage ▾** has **Duplicate**, **Rename**, **Delete** (moved to `profiles\.deleted\`, so it can be restored), **Import…**, **Export…** and **Restore the example profile**.
- **Wait for me when I need to click something** (on by default) and **Hand off to me** are saved in the profile; see [When CPR needs you](#when-cpr-needs-you-wait-for-me-hand-off-and-continue).
- **Tested** is set by CPR, not by you: after a full Live round with *Ask me before each paste* on, the profile is marked *Tested* with the date. Changing the windows or how they are read clears it.
- `profiles\my_relay.json` is your private working profile (gitignored). Without `--profile`, CPR opens the profile you used last, else `my_relay`, else the example.

![The profile editor: profile name, direction, and the Source window (A), Target window (B) and Checks tabs](screenshots/profile_editor.png)

## Choosing a window: Pick with the mouse or from a list
On the App A and App B cards (the **⋮** menu), in the profile editor and in the setup guide:

- **Pick with the mouse** (optional). CPR hides its own windows and shows a crosshair. The window under the pointer gets a yellow outline and a tooltip with its title and program. Click it to choose it. **Esc** or a right-click cancels; the click never reaches the other app. CPR saves the window's **exact title and program** to the profile (never a pattern that matches every window) and shows the check, for example *✓ Matches 1 window* or *⚠ Matches 2 windows* (then the Safety check asks which one).
- **Choose from a list** does the same from the keyboard: it lists visible windows with their title, program and size. Type to filter, then Enter or double-click. In the profile editor the list fills in a title pattern that ignores changing parts such as counters; you can edit it.
- On the Relay tab, a pick in the example profile is saved to your own profile, `my_relay`, so the example stays as shipped. The same window can't be both the source and the target.
- **Find parts automatically…** (profile editor) reads one window through UI Automation (read-only) and lists candidates in plain words: *chat box*, *copy button*, *send/stop button*, *message text*. Select a row to outline it on screen, then use it: *Use as chat box*, *Use as Copy button*, *Use as Stop button*, *Read the last message text*, or *Finished = text stops changing*.

![Pick with the mouse: the window under the pointer is outlined, with its title and program](screenshots/lw_pick_hover.png)

![After the pick: the window is saved and matches exactly one window](screenshots/lw_pick_done.png)

## Modes: Dry-run and Live
| Mode | What happens |
|---|---|
| **Dry-run** (default) | A safe preview. CPR watches both windows and shows the *Dry-run result*: the text it would take (first 300 characters), its size, the target, and whether each check passes. Nothing is clicked, copied, pasted or typed. |
| **Live** | The main run. CPR copies and pastes by itself until *Max rounds*, a check stops it, or you press Stop. It waits while you are using the keyboard or mouse. |
| **Live** with **Ask me before each paste** on | Real actions, but every paste and every Enter waits for you on the run bar (this was *Step* mode before 0.7). Use it for the first real rounds of a new profile. |

*Ask me before each paste* is an On / Off switch on the home screen and is remembered (`run.ask_before_paste` in `config.json`). On the command line, `--step` is the same as `--live --ask`.

After CPR stops for any reason other than you pressing Stop, the mode goes back to Dry-run so the next Start is safe.

## When CPR needs you: Wait for me, Hand off and Continue
Some apps need a click from you now and then, for example to approve something. CPR never clicks unknown things for you. Instead it waits:

- **Wait for me when I need to click something** (home screen, More options, saved in the profile, on by default). If a window doesn't show it has finished within its time limit (Settings › Timing), CPR **waits for you instead of stopping**. With it off, a time-out stops the run as before.
- **Hand off to me** (profile editor, per window): *Never* (default), *Before CPR pastes here* or *After CPR sends here*, with an optional note on what to do. At that point CPR always waits for you.
- **Pause** (F8 or the run bar) a running Live run at any time, click what you need in your windows, then press **Continue**.

While CPR waits, the run bar says **Waiting for you: do the action in ‹window›, then press Continue (F7)**, with the reason and your note, and three buttons:

- **Continue** (or F7): CPR looks at the window again and goes on. All checks still run: the Safety check windows, the chat box must be empty, the target must have finished.
- **Skip**: go on without waiting (for a hand-off before pasting, that text is not pasted).
- **Stop**: stop the run.

The run bar never takes the keyboard focus, so you can work in the other window while it shows. F7 is registered only while CPR waits for you.

![Waiting for you: a hand-off before CPR pastes](screenshots/lw_wait.png)

![Waiting for you after a time-out](screenshots/lw_wait_timeout.png)

![Paused: use your windows, then Continue](screenshots/lw_paused.png)

## The Safety check
Before every Live run (also from a shortcut with `--autostart`), the Safety check shows:

- each side's **full window title and program**, with **Show on screen** to outline it;
- if more than one window matches a side, a list to **choose the right one** (CPR won't guess);
- the chat box it will use, and whether it is empty;
- a **preview of the next text** and the checks that apply to it;
- the mode, rounds, saving and clipboard settings, the stop key, whether CPR waits for you when an app needs a click, and how to pause and continue;
- switches you must turn on to start a Live run without *Ask me before each paste* on an untested profile, or when the stop key isn't available. They sit just above the buttons, next to the *To start: …* line that asks for them, so they are visible even in a small window.

**Cancel** is the default button. **Check again** looks at both windows once more. The start button names the action: **Start Live** or **Start Live (ask before each paste)**. CPR then sticks to the windows you confirmed: if one closes, its title stops matching, or it belongs to another program, the run stops with *The window changed* or *The window was closed*.

A Live run started from a shortcut counts down for 5 seconds (Settings › Safety) on the run bar with a **Cancel** button before the first action.


## The run bar
While a Live run is active a small bar sits at the top of the screen. It stays behind your other apps (unless *Keep the run bar on top* is on) and comes on top, fully opaque, when CPR needs you. It shows the mode, the round, the current action and **Pause**, **Stop** and **Details** (brings the main window back). It never takes keyboard focus, so the app CPR is typing into keeps it. Drag it to move it; click the CPR mark to bring the main window back.

With **Ask me before each paste** on, it asks before each action:

- *Paste N characters into ‹target›?* with the target's full window title and chat box, the first lines of the text, and **Paste**, **Skip** (don't paste this text) and **Stop**;
- *Press Enter (send) in ‹target›?* with **Send** and **Stop**.

The confirm key (F7) and the dock's **Confirm** do the same as **Paste** / **Send**; the pause key never does. When CPR waits for you (a hand-off, a time-out or a pause) the bar shows **Continue**, **Skip** and **Stop**; see [When CPR needs you](#when-cpr-needs-you-wait-for-me-hand-off-and-continue).

![The run bar asking before a paste](screenshots/run_bar.png)

The taskbar button flashes when CPR stops with a problem or needs you.

## When CPR stops
The halt report on the home screen says, in plain words:

- **what happened** (for example *Message box isn't empty* or *More than one window matches*);
- **what CPR did and didn't do:** ✓ took the text, ✓ pasted it, ✗ didn't press Enter; or *?* when it can't be sure (for example you pressed Stop just as it pasted);
- **what to do next**, with buttons such as *Open the text*, *Allow this text once*, *Choose the window*, *Edit profile*, *Copy details*.

When you press Stop, the report says whether anything was pasted or sent before it stopped. See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for every message.

![A stop with a problem: the red card says what was and wasn't done, with the next step](screenshots/stopped.png)

## Hotkeys
| Key (default) | Works | Action |
|---|---|---|
| **F9** | while a run is active | Stop |
| **F8** | while a run is active | Pause / resume (never confirms) |
| **F7** | while CPR waits for you | Confirm the paste or Enter (Ask me before each paste), or Continue after a hand-off, a time-out or a pause |
| *(off)* | while idle, if you set one | Start: opens the Safety check |

Keys are registered only while they are needed, so they don't steal F7–F9 from other programs the rest of the time. CPR checks that Windows really gave it each key. If another program already uses the stop key, CPR shows a warning, the Safety check asks you to acknowledge it, and the run bar's Stop button is your stop. Change keys in **Settings › Hotkeys** (for example `Ctrl+Alt+F9`; a letter or digit needs Ctrl, Alt or Win) and press **Test the stop key**.

## Keyboard and accessibility
- Switches show **On** or **Off** beside them, like Windows settings.
- Every button, switch and field is reachable with **Tab** and shows a 2-pixel yellow focus ring. Segmented choices (Mode, Start with, Direction) are one Tab stop; move with the Left / Right arrow keys.
- **Pick with the mouse** is optional: **Choose from a list** does the same with the keyboard.
- **Alt + underlined letter** activates a control (for example Alt+P for the profile list); **Ctrl+Enter** starts; **Ctrl+1**, **Ctrl+2**, **Ctrl+3** (or Ctrl+Tab) switch tabs; **Esc** cancels a dialog; **F1** opens help.
- Icon-only controls provide tooltips and keyboard focus; consequential controls retain explicit text, and states use a symbol and a word (✓ ⚠ ✗ ○, On / Off), never colour alone. CPR's own drawn controls are not fully exposed to screen readers (a tkinter limit); the profile list, text fields, lists and the log are standard controls.
- **Settings › Display › Text size** makes all text larger (100–150%). Dialogs can be resized and always fit on the screen.
- **High contrast, always.** Black background, graphite cards and white text. Gold marks the next step, the focus ring and the selected choice; green means ready; red is only for Stop and problems. Every state also has a symbol and a word (✓ ⚠ ✗ ○), never colour alone:

  | Colour | Hex | Used for |
  |---|---|---|
  | Black | `#000000` | background, text on gold and red |
  | Graphite | `#1C1C1C` / `#2B2B2B` | cards; hover |
  | Grey | `#909090` / `#B8B8B8` | control edges; secondary text |
  | Gold | `#FFD60A` | the next step, focus ring, selected choice, warnings (with ⚠) |
  | Green | `#5BE49B` | ready and done (with ✓) |
  | Red | `#FF5555` | Stop, errors and failure (with ✗) |
  | White | `#FFFFFF` | text |

  Text is at least 4.5:1 against its background and control edges at least 3:1. When Windows high contrast is on, CPR uses your Windows colours instead (it checks when it starts).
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
| Right window | Exactly one matching window, the one you confirmed, in front, with focus in its chat box |
| Stop text | An optional pattern (for example a usage-limit banner) that ends the run |
| Max rounds | Stops after N rounds (default 1) |
| You're using the PC | Live waits until you've left the keyboard and mouse alone for a moment |

## Settings
Each setting is a card with a short description. Changes apply to the next Start. **Save as defaults** writes them to `config.json` (and the direction checks to the selected profile); **Revert…** undoes unsaved changes. Each section has **Reset to defaults…** (asks first; nothing is saved until you press Save as defaults). The Display settings *Reduce animations* and *Keep the run bar on top*, and the opacity slider, apply and save right away.

| Section | Settings |
|---|---|
| Timing | Check every (seconds), how long the source and target may take (minutes; then CPR waits for you, or stops if *Wait for me* is off), time for the app to start working, quiet checks before "finished" |
| Safety | Must-match patterns A → B and B → A, largest text, countdown before an auto-started Live run, the secret check, Live waits while you use the PC |
| Hotkeys | Stop, pause, confirm / continue and optional start key, with live status; **Test the stop key** |
| Privacy | Save each relayed text, delete saved texts after N days, write the first line of each text to the log, put the clipboard back, keep relayed text out of clipboard history; **Delete saved texts now** |
| Names | Your own names for App A and App B (label only, saved with the connection) and CPR's title bar text (the status is added after it) |
| Display | Colours (always high contrast; Windows high contrast colours when that is on), reduce animations, keep the run bar on top (off: it stays behind your apps and comes forward when CPR needs you), text size (next start); the opacity slider is also at the top of the main window |
| Advanced | The round send/stop button pixel check, click Copy with the mouse as a fallback, fill the chat box directly as a fallback |

## Command line
```text
CopyPasteRelay.exe [--dry-run | --live [--ask] | --step] [--profile NAME] [--start-at SIDE] [--max-rounds N]
                   [--autostart] [--seconds N] [--config PATH] [--cli] [--screenshot PATH] [--version]
```

| Flag | Meaning |
|---|---|
| `--dry-run` / `--live` | Preselect the mode (default `--dry-run`) |
| `--ask` | With `--live`: turn on *Ask me before each paste* for this run |
| `--step` | The same as `--live --ask` (kept so old shortcuts and scripts keep working) |
| `--profile NAME` | Profile name in `profiles\`, or a path to a `.json` file (default: last used, else `my_relay`, else the example) |
| `--start-at` | `a`, `b`, `source`, `target`, or a side's display name |
| `--max-rounds N` | Override `safety.max_rounds` |
| `--autostart` | Start without pressing Start. Live still opens the Safety check, then counts down (not with `--ask`) |
| `--seconds N` | Dry-run only: stop watching after N seconds |
| `--config PATH` | Use another `config.json` |
| `--cli` | Run in a console (text mode) instead of the GUI; Live counts down there too |
| `--screenshot PATH` | Development aid: open the GUI, save a PNG of the window after `--seconds` (default 6) and exit |
| `--version` | Print the version and exit |

Example shortcut targets:

```text
CopyPasteRelay.exe --profile my_relay
CopyPasteRelay.exe --live --ask --autostart --max-rounds 1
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
CPR sends keystrokes and text on your behalf. Use it only with your own apps and accounts, watch the first Live runs with *Ask me before each paste* on, start with *Max rounds* 1, and respect each app's terms of service and usage limits; some services forbid automation. Read [RESPONSIBLE_USE.md](RESPONSIBLE_USE.md) and the [disclaimer](../README.md#disclaimer).
