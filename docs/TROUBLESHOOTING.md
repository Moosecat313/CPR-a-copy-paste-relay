# Troubleshooting

When CPR halts, the status line and the Log tab (`logs\relay.log`) show the reason. Find it below. Nothing is retried automatically; fix the cause and press **Start** again. If the answer is not here, see [USER_GUIDE.md](USER_GUIDE.md) or open an [issue](https://github.com/Moosecat313/CPR-a-copy-paste-relay/issues/new/choose) (never post conversation text or private window titles).

## Contents
- [Windows and detection](#windows-and-detection)
- [Copying](#copying)
- [Pasting and sending](#pasting-and-sending)
- [Guards that halted the relay](#guards-that-halted-the-relay)
- [Install and start-up](#install-and-start-up)
- [Hotkeys](#hotkeys)
- [Collecting information for a bug report](#collecting-information-for-a-bug-report)

## Windows and detection
| Message or symptom | Cause | What to do |
|---|---|---|
| `<name> not found` / panel shows *not found* | No visible window matches the profile's title regexes and program filter | Open the window and keep it on screen, not minimised. Use **Edit → Pick window…** to refill the title and program. Some browser windows use only the active tab as title, so bring that tab to the front. |
| The wrong window is picked | A title pattern is too broad (for example `.*`) | Make the pattern specific and use the program filter (*must contain* / *must NOT contain*). CPR uses the largest matching visible window. |
| State is always **busy** | A Stop button or the blue-button test matches while the app is idle | **Probe…** the window: check the Stop button regex, or switch *Done detection* to **Text stable**. |
| State is never **done** / `timeout waiting for … to become done` | The app keeps changing text, or the done signal is not exposed | Use **Text stable** and raise *Text stable for N polls*; raise the timeouts in Settings. |
| The probe lists almost nothing | Some apps expose their accessibility tree only after it is queried | Close the probe and open it again; keep the window visible; try *Last message text* or *Text stable*. |
| `<name> stop text: '…'` | The profile's stop-text regex matched the current banner (for example a limit notice) | This is the hard stop working. Clear the cause, or remove the pattern if it was a false match. |

## Copying
| Message or symptom | Cause | What to do |
|---|---|---|
| `<name>: no … Copy button …` / `nothing now` | The profile cannot find the label or Copy button in the window | **Probe…** and *Use as Copy button*, or choose another *Take text from* mode (**Last message text** needs no Copy button). |
| `clipboard did not change / is empty after Copy` | The Copy button did not put text on the clipboard | Keep the source window in front. The *real mouse click* fallback (Settings) is on by default; check it was not turned off. Make sure nothing else is writing the clipboard. |
| `could not bring the source window to the foreground` | Windows refused to switch focus | Close dialogs on top of the window and try again; run CPR at the same privilege level as the other app (see below). |
| `could not write the clipboard` | Another program holds the clipboard open | Close clipboard managers or remote-desktop sync and retry. |
| Text is cut off or empty in *Last message text* mode | The reply is split into several text elements | Raise *Join paragraphs within*; lower *Min. characters*; or use a Copy button. |

## Pasting and sending
| Message or symptom | Cause | What to do |
|---|---|---|
| `destination composer (Edit) not found` | The message box name in the profile does not match | **Probe…** and *Use as composer*, or leave the name blank to use the last edit box. |
| `destination composer is not empty (would clobber a draft)` | The target already holds text | Clear it yourself; CPR never overwrites a draft. |
| `composer did not take keyboard focus` / `destination window lost the foreground before paste` | Another window grabbed focus | Do not click or type elsewhere while a paste is due; in Step mode confirm only when the target is in front. |
| `paste could not be verified in the composer` | Ctrl+V did not put the text in the box | Keep the target in front and the box focused. The *SetValue* fallback (Settings) is on by default; check it is. |
| `composer still has text after Enter (not sent?)` | Enter did not send (some apps need another shortcut, or a dialog appeared) | Look at the target window. Sending is not retried; the text is saved in `logs\rounds\`. |
| `<name> is busy; refusing to paste` | The target is still working | Wait; CPR refuses to paste into a busy target by design. |

## Guards that halted the relay
| Message | Meaning | What to do |
|---|---|---|
| `text to send is empty` | Nothing readable was copied | Check *Take text from*; probe the window. |
| `text too long (N chars)` | The text is above `safety.max_chars` (60,000) | Raise `safety.max_chars` in `config.json` only if you intend to send that much. |
| `text for <name> does not match /…/` | The first 300 characters failed the profile's *must match* regex | Fix the regex (Settings tab or profile editor) or clear it. |
| `same text would be sent to <name> twice in a row` | The repeat guard (it remembers across runs) | Wait for a new reply. To clear the memory deliberately, delete `logs\state.json`. |
| `timeout waiting for new text in <name>` | One-way profile: the source produced nothing new in time | Raise *Source reply timeout* or stop the run. |
| `F9 pressed` / `F9 pressed at step prompt` | You stopped it | Normal. |
| `max_rounds (N) reached - stopping.` | Normal end of a run | Raise *Max rounds* for a longer run. |
| `config/profile problem: …` | `config.json` or the profile is invalid (bad JSON, bad regex, unknown mode) | The message names the problem. Edit the profile in the GUI, or fix the JSON by hand (see [PROFILES.md](PROFILES.md)). |

## Install and start-up
- **The exe does nothing or closes at once.** `config.json` must sit next to the exe (or one folder up). CPR also checks the current folder and the `COPYPASTERELAY_HOME` folder. Re-extract the release zip rather than copying only the exe.
- **SmartScreen warning.** The exe is not code-signed. Check the SHA-256 against the release notes, then choose *More info → Run anyway*.
- **Antivirus flags the exe.** Packaged Python apps are sometimes flagged heuristically. Compare the SHA-256 with the release notes, or build it yourself from source.
- **The other app is "run as administrator".** A normal CPR cannot read or send input to an elevated window. Run CPR the same way (elevated), or run the other app normally.
- **Blurry or oddly scaled window.** CPR is DPI aware; if it looks wrong, check the exe's compatibility properties are not overriding high-DPI scaling.
- **A profile shows "(unreadable)".** That file is not valid JSON. Open it in a text editor and fix it, or delete it (the example profile is recreated if missing).

## Hotkeys
- **F8 or F9 does nothing.** Another program may already own the key; Windows registers a global hotkey for one program only. Close that program or use the **Pause** / **Stop** buttons.
- **F9 stops but the target already received text.** A paste in progress finishes its current step; Enter is checked afterwards. Check the target window and `logs\rounds\`.

## Collecting information for a bug report
Please include, without private text:
1. CPR version (release tag) and Windows version.
2. The mode, the copy mode and the done-detection method of the profile.
3. The relevant lines of `logs\relay.log` (check them first; they contain window titles and the first line of relayed messages, so remove anything private).
4. What you expected and what happened.

Never attach `logs\rounds\*.txt`, your `my_relay.json` (it can contain window titles), or screenshots of your conversations. For security problems, follow [SECURITY.md](../SECURITY.md) instead of opening a public issue.
