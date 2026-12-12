# Safety model

CPR (Copy-Paste Relay) is a local Windows tool that copies finished replies between two chat windows. It reads windows through UI Automation, checks each reply against a set of guards, and pastes it into the target window's message box. This document summarises the safety guards that protect you from wrong, runaway, or unwanted sends.

## Defaults

Dry-run is the default mode. In dry-run CPR reads only — it never clicks, copies, pastes, or types. New or changed connections ask before each paste and each Enter. Saving a connection never stores a permanent Live permission. Live always opens a Safety check first, showing you the full title and program of each window and the next text before any run begins.

## Before CPR takes a reply

CPR waits until the reply is finished: the text must be stable, the Stop button must be gone, and a settle re-check must confirm it. Before taking the text it checks:

- The text is not empty.
- The text is under the configured maximum character limit.
- The text matches the optional *must_match* pattern set for that direction.
- The text is not the same as the last text sent to that window. This check is whitespace-insensitive. Unconfirmed sends are remembered too. You can override this once with "Allow this text once".
- A looks-like-a-secret check (*sensitive_guard*) stops text that resembles keys, passwords, tokens, or card numbers.

## Before CPR pastes

- The target window must be the one you confirmed — same window, same program.
- The target must not be busy.
- The chat box must be found and empty (CPR never pastes over a draft).
- The window must be in front and the chat box focused.
- The paste is verified after it happens.
- Enter is verified by the chat box clearing.

## While it runs

- Stop text (such as a usage-limit banner) stops the run immediately.
- *Max rounds* limits how many relay cycles occur.
- CPR pauses while you use the keyboard or mouse so your input does not collide with its actions.
- F9 stops, F8 pauses, F7 continues.
- Timeouts stop the run or hand off to you (*Wait for me*) instead of guessing.

## Clipboard and privacy

CPR restores whatever you had on the clipboard before the transfer. It never overwrites something you copied in the meantime. Relayed text is marked to stay out of clipboard history.

CPR is local only. There is no network code, no accounts, no telemetry. Logs and saved texts stay on your PC. You control retention with *save_full_text* and *keep_days*.

## What CPR does not protect against

- CPR cannot judge whether the content is wise to send.
- Apps can change their layout, making window and control detection less reliable.
- A person with access to your PC can read logs and saved texts.

## Reporting a problem

If you find a safety issue or want to report unexpected behaviour, see [SECURITY.md](../SECURITY.md) for how to report it privately.

## Responsible use
CPR types, copies and pastes on your behalf, so it is only as safe as the pairing you point it at. Please read this before using it with real apps and accounts.

### Do
- **Use your own apps and accounts.** Only automate software and services you are entitled to use, and only with your own data.
- **Read each app's terms.** Some services forbid automation, scripted input or unattended use, and may limit or suspend accounts that break those rules. Staying within the terms is your responsibility.
- **Respect usage limits.** CPR can run for hours. Set a sensible *Max rounds*, and use a *stop text* pattern for limit or error banners so the relay stops instead of hammering a service.
- **Start small.** Dry-run first, then Live with *Ask me before each paste* on and *Max rounds* 1, then Live on its own. Watch the first runs.
- **Stay in control.** Know where **Stop** is (the run bar, the dock, or **F9** if Settings › Hotkeys shows it's available). Do not leave a Live run unattended until you trust the profile, and do not run it on a PC that others can use.
- **Check what is sent.** CPR copies the *last reply* of the source into the target. Make sure neither window can contain text you would not want forwarded (passwords, personal data, other people's messages). Use the *must match* patterns to restrict what may be sent, and keep the secret check on.
- **Keep logs private.** `logs\relay.log` contains window titles and `logs\rounds\` contains message text. Do not publish or attach them (see [PRIVACY.md](PRIVACY.md)).

### Don't
- Don't use CPR to evade rate limits, bans, paywalls or other controls, to spam or harass, or to impersonate a person.
- Don't use it to send other people's private messages somewhere they did not agree to.
- Don't use it against software you do not own or have no permission to automate.
- Don't ship a profile that contains private window titles or file paths in a public repository (`profiles\my_relay.json` is ignored by git for that reason).

### Disclaimer
You use CPR entirely at your own risk. The author accepts no liability for consequences of its use, including account actions taken by third-party services. CPR is not affiliated with or endorsed by the makers of any app you point it at.
