# Responsible use

CPR types, copies and pastes on your behalf, so it is only as safe as the pairing you point it at. Please read this before using it with real apps and accounts.

## Do
- **Use your own apps and accounts.** Only automate software and services you are entitled to use, and only with your own data.
- **Read each app's terms.** Some services forbid automation, scripted input or unattended use, and may limit or suspend accounts that break those rules. Staying within the terms is your responsibility.
- **Respect usage limits.** CPR can run for hours. Set a sensible *Max rounds*, and use a *stop text* pattern for limit or error banners so the relay stops instead of hammering a service.
- **Start small.** Dry-run first, then Live with *Ask me before each paste* on and *Max rounds* 1, then Live on its own. Watch the first runs.
- **Stay in control.** Know where **Stop** is (the run bar, the dock, or **F9** if Settings › Hotkeys shows it's available). Do not leave a Live run unattended until you trust the profile, and do not run it on a PC that others can use.
- **Check what is sent.** CPR copies the *last reply* of the source into the target. Make sure neither window can contain text you would not want forwarded (passwords, personal data, other people's messages). Use the *must match* patterns to restrict what may be sent, and keep the secret check on.
- **Keep logs private.** `logs\relay.log` contains window titles and `logs\rounds\` contains message text. Do not publish or attach them (see [PRIVACY.md](PRIVACY.md)).

## Don't
- Don't use CPR to evade rate limits, bans, paywalls or other controls, to spam or harass, or to impersonate a person.
- Don't use it to send other people's private messages somewhere they did not agree to.
- Don't use it against software you do not own or have no permission to automate.
- Don't ship a profile that contains private window titles or file paths in a public repository (`profiles\my_relay.json` is ignored by git for that reason).

## What CPR does to protect you
CPR is built to stop rather than guess: dry-run by default, a Target check that shows both windows and the next text before any Live run, a refusal to choose between two matching windows, confirmation with the target title and a preview with *Ask me before each paste*, a countdown before an auto-started Live run, a size cap, a repeat-text guard, a secret check, empty-box and idle-target checks, waiting while you use the PC, verification after every paste and send, a stop-text hard stop, a verified stop key and a Stop button that is always on screen. When an app needs a click, CPR waits for you instead of clicking anything itself. These reduce risk; they do not replace your judgement. See the [user guide](USER_GUIDE.md#safety-checks).

## Disclaimer
You use CPR entirely at your own risk. The author accepts no liability for consequences of its use, including account actions taken by third-party services. CPR is not affiliated with or endorsed by the makers of any app you point it at.
