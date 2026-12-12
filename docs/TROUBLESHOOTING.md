# Troubleshooting

When CPR stops, the **halt report** on the home screen says what happened, what CPR did and didn't do (took the text, pasted it, pressed Enter), and what to do next. The same reason is in the Log tab and `logs\relay.log` (*Details* in the halt report shows the technical wording). Find the title below. Nothing is retried automatically; fix the cause and press **Start** again. After a halt the mode goes back to **Dry-run**, so the next Start is read-only unless you choose Live again.

If the answer is not here, see [USER_GUIDE.md](USER_GUIDE.md) or open an [issue](https://github.com/Moosecat313/CPR-a-copy-paste-relay/issues/new/choose) (never post conversation text or private window titles).

## Contents
- [Windows](#windows)
- [Copying](#copying)
- [Pasting and sending](#pasting-and-sending)
- [Checks that stopped the relay](#checks-that-stopped-the-relay)
- [Normal ends](#normal-ends)
- [Detection](#detection)
- [Install and start-up](#install-and-start-up)
- [Hotkeys](#hotkeys)
- [Collecting information for a bug report](#collecting-information-for-a-bug-report)

## Windows
| Halt report title | Cause | What to do |
|---|---|---|
| **Window not found** (panel shows *not found*) | No visible window matches the profile's window pattern and program | Open the window and keep it on screen, not minimised. **Pick with the mouse** (or **Choose from list…**) next to the window refills the pattern; the line under it must say *Matches 1 window*. Some browser windows use only the active tab as title, so bring that tab to the front. |
| **More than one window matches** | Two or more open windows fit the pattern, and Live never guesses | Choose the right window in the Safety check (**Choose the window**), or make the pattern more specific (more of the title, or set the program). |
| **The window changed** | The window you confirmed now has a title that no longer matches, or belongs to another program | Check the window, then Start again; the Safety check lets you confirm it anew. |
| **The window was closed** | A confirmed window closed during the run | Open it again and press Start. |
| **Couldn't bring the window to the front** | Windows refused to switch focus | Click the window once and press Start. Close dialogs on top of it; run CPR at the same privilege level as the other app (see below). |
| **CPR disappears when a run starts** | By design: while it works, CPR's window and the run bar stay behind your other apps so they never cover the Source or Target window | Click CPR's taskbar button to look at it, or use F9 (stop), F8 (pause) and F7 (continue). It comes forward by itself when it needs you and when the run ends. To keep the run bar visible, turn on **Settings › Display › Keep the run bar on top**. |
| **CPR is hard to read / see-through** | The opacity slider at the bottom right of the window is set low | Drag it to the right, or Tab to it and press End for 100 %. Prompts that need you are always fully opaque. |
| **Another window came to the front** | A different window took focus just before CPR would have typed | Don't click or type elsewhere while a paste is due. Live waits while you use the PC; with *Ask me before each paste* it pastes only when you press Confirm. |
| **App card says *Needs your choice*** | Discovery found more than one possible message box (or two identical ones) | Choose the one CPR should type into on the card; the chosen box is outlined. |
| **App card says *Not open* or *Couldn't read this window*** | The window has no readable message box, or it was closed | Open the window, press the recheck icon; for an unusual app use the pencil (profile editor) and *Find parts*. |
| **Preview gone / Ask turned on again** | You changed a window or the direction | By design: press Preview again. |
| **Profile needs attention** — *no window chosen yet* | A side of the profile has no window pattern | Use **Pick with the mouse** or **Choose from list…** next to the window, or run the **Setup guide** (⋯ menu). |
| **Profile needs attention** — *matches every window* | A pattern such as `.*` without a program filter | Use an exact title, or add the program. |

## Copying
| Halt report title | Cause | What to do |
|---|---|---|
| **No reply to take** | The profile can't find the label, the Copy button or the reply text | **Find parts automatically…** and *Use as Copy button*, or choose another *Where to read the reply* option (*Read the last message text directly* needs no Copy button). |
| **Copy didn't work** | The Copy button didn't put text on the clipboard | Keep the source window in front. The mouse-click fallback (Settings › Advanced) is on by default; check it wasn't turned off. |
| **Clipboard busy** | Another program holds the clipboard open | Close clipboard managers or remote-desktop clipboard sync and press Start. |
| Text is cut off or empty with *Read the last message text directly* | The reply is split into several text elements | Raise *Join paragraphs closer than*, lower *Ignore texts shorter than* (advanced), or use a Copy button. |

## Pasting and sending
| Halt report title | Cause | What to do |
|---|---|---|
| **Message box not found** | The message box name in the profile doesn't match | **Find parts automatically…** and *Use as message box*, or leave the name blank to use the last edit box. **Test this profile** shows what CPR finds. |
| **Message box isn't empty** | The target already holds a draft | Clear it yourself; CPR never pastes over a draft. |
| **Couldn't place the cursor** | The message box didn't take keyboard focus. Nothing was pasted | Click the box once and press Start. |
| **Paste not confirmed** | CPR pasted but couldn't see the text arrive | Look at the target's message box before pressing Start. The *fill the message box directly* fallback (Settings › Advanced) is on by default. |
| **Not sure it was sent** | Enter was pressed but the box still has text (some apps need another shortcut, or a dialog appeared) | Look at the target window. Sending is never retried. *Open the text* shows what was relayed (if saving is on). |
| **Window still working** | The target hadn't finished | Wait; CPR never pastes into a busy target. |

## Checks that stopped the relay
| Halt report title | Meaning | What to do |
|---|---|---|
| **Nothing to send** | The copied text was empty | Check *Where to read the reply*; use **Find parts automatically…**. |
| **Text too long** | Above *Largest text to send* (60,000 characters) | Raise it in Settings › Safety only if you mean to send that much. |
| **Text didn't pass your check** | The first 300 characters didn't match that direction's *must match* pattern | Fix the pattern (Settings › Safety or the editor's Checks tab) or clear it. |
| **Same text as last time** | The repeat check (it remembers across runs) | Wait for a new reply, or **Allow this text once**. |
| **Looks like a secret** | The text looks like a private key, password or token assignment, access key or card number | **Open the text** to check it, then **Allow this text once** if it's fine. Turn the check off in Settings › Safety if it gets in your way. |
| **Stop message on screen** | The profile's stop-text pattern matched (for example a limit notice) | This is the hard stop working. Clear the cause, or remove the pattern if it was a false match. |
| **Waited too long** | A window didn't finish (or start working) in time | Raise the times in Settings › Timing, or check the window. |
| **Something went wrong inside CPR** | An unexpected error. Nothing more was sent | **Copy details** and include them (without private text) in a bug report. |

## Normal ends
- **Stopped by you** — you pressed Stop (dock, run bar or stop key). The report says whether the text had already been pasted or sent; *?* means it may have been, so look at the target.
- **Finished: all rounds done** — *Max rounds* reached. Raise it for a longer run.
- **Dry-run finished. Nothing was sent.** — the `--seconds` limit or Stop ended a Dry-run.

## Detection

**CPR took a reply before it was finished.** Some apps pause in the middle of a reply. CPR rechecks the text `waits.settle_s` seconds before taking it (default 1 s); if the app pauses longer than that, raise `busy.text_stable_s` for that window (for example 3) or `waits.settle_s`. See the [configuration reference](CONFIGURATION.md).

**CPR typed into the wrong box (for example a search box).** With no chat-box name set, CPR uses the lowest visible edit box in the window. If the app has another box below the chat box, set `composer.edit_name` to the chat box's name (shown in the window card or by **Find parts…**).

**The same reply was not sent again.** That is the same-text check: CPR never sends the same text twice in a row to the same window, even with different line endings or spaces. Use **Allow this text once** if you really want to send it again.

- **State is always *busy*.** A Stop button pattern or the round-button pixel check matches while the app is idle. Use **Find parts automatically…** to check the Stop button, or set *How CPR knows it has finished* to **The text stops changing for a few checks**.
- **State is never *finished*.** The app keeps changing text, or its finished signal isn't exposed. Use **The text stops changing for a few checks** and raise *Quiet checks*; raise the times in Settings › Timing.
- **Find parts lists almost nothing.** Some apps build their accessibility tree only after it is first queried. Run it again with the window visible; try *Read the last message text directly* or *The text stops changing for a few checks*.
- **The first look never counts as finished.** By design: a window must be seen *finished* on two looks in a row before CPR acts, so a window that was mid-reply when you pressed Start isn't copied half-done.

## Install and start-up
- **The exe does nothing or closes at once.** `config.json` must sit next to the exe (or one folder up). CPR also checks the current folder and the `COPYPASTERELAY_HOME` folder. Re-extract the release zip rather than copying only the exe.
- **"CPR can't save" / read-only folder.** CPR keeps its settings, profiles and logs next to the exe. Move the folder somewhere you can write to (for example Documents), not `Program Files`.
- **Starting CPR again just shows the open window.** Only one CPR runs at a time, so two copies can't fight over the clipboard and keys.
- **SmartScreen warning.** The exe is not code-signed. Check the SHA-256 against the release notes, then choose *More info → Run anyway*.
- **Antivirus flags the exe.** Packaged Python apps are sometimes flagged heuristically. Compare the SHA-256 with the release notes, or build it yourself from source.
- **The other app is "run as administrator".** A normal CPR cannot read or send input to an elevated window. Run CPR the same way, or run the other app normally.
- **A profile can't be read.** That file is not valid JSON. Fix it in a text editor, or use **Manage › Restore the example profile**. Deleted profiles are in `profiles\.deleted\`.

## Hotkeys
- **"The stop key isn't available".** Another program already registered it (Windows gives a global key to one program only). Pick another key in Settings › Hotkeys, for example `Ctrl+Alt+F9`, and press **Test the stop key**. Until then use the run bar's **Stop**; a Live run asks you to acknowledge this first.
- **F7 does nothing.** The confirm / continue key works only while CPR waits for you: an *Ask me before each paste* prompt, a hand-off, a time-out with *Wait for me* on, or a pause. F8 (pause) never confirms a paste.
- **CPR says "Waiting for you".** An app didn't show it was finished in time (*Wait for me when I need to click something* is on), or the profile hands off to you at this point. Do what the run bar says in that window, then press **Continue** (F7). **Skip** goes on without waiting; **Stop** stops. Turn *Wait for me* off on the home screen to stop on a time-out instead.
- **Pick with the mouse picks the wrong window or nothing.** Move the pointer over the window's title bar or body until it is outlined, then click. CPR's own windows are ignored. Esc cancels. On a locked-down PC use **Choose from list…** instead.
- **Help opens a web page instead of a file.** The `docs\` folder isn't next to `CopyPasteRelay.exe`; CPR opens the online guide instead. Unzip the whole release to restore it.
- **F7–F9 don't work in other programs while CPR is open.** They shouldn't be affected: CPR registers them only during a run (and the confirm key only during a prompt).
- **Stop pressed but the target already received text.** The halt report says what had happened (✓ / ✗ / ?). A paste already under way can't be undone; check the target window.

## Collecting information for a bug report
Please include, without private text:
1. CPR version (**⋯ › About CPR**) and Windows version.
2. The mode, the *Where to read the reply* option and the finished-detection method of the profile.
3. The output of **Copy log for sharing** (Log tab), which hides window titles and text. Read it before posting.
4. What you expected and what happened.

Never attach `logs\rounds\*.txt`, your `my_relay.json` (it can contain window titles), or screenshots of your conversations. For security problems, follow [SECURITY.md](../SECURITY.md) instead of opening a public issue.
