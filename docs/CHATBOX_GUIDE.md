# Relaying between two chat windows

CPR (Copy-Paste Relay) is a Windows desktop tool for home coders. You set up two chat-style app windows — call them A and B — and step away. CPR copies each finished reply from one window and pastes it into the other's chat box, keeping the two conversations in sync while you do something else.

## Before you start

- Open both chat windows you want to connect. Each should show a visible chat box where you normally type.
- Decide which window sends first. CPR can relay A → B, B → A, or two-way (taking turns).
- Know your limits. Set a **max rounds** value so CPR stops after a sensible number of exchanges. You can also set a **max characters** limit.
- If you have a usage-limit banner or similar stop text, note it. CPR watches for **stop text** and halts when it appears.
- CPR pauses automatically while you use the keyboard or mouse, so it will not fight you for focus.

## Set up a connection

1. Start CPR. The home screen shows an App A card, an App B card and the direction arrows between them.
2. Select **App A** and **App B**. Pick each with the mouse or choose from the list.
3. CPR reads each window read-only using UI Automation. It reports what it found: the chat box, how it reads replies, and how it tells a reply is finished.
4. If anything is unclear, CPR asks one question — for example, which box to type into. Answer it.
5. A **gold outline** marks the chat box CPR found in each window. Check that it is correct.
6. Choose the **direction**: A → B, B → A, or two-way.
7. Press **Preview**. It runs a Dry-run (the default mode): CPR shows what it would take and where it would paste it. Nothing is sent.
8. Press **Start Live**. The **Safety check** shows exactly where text will go before anything is sent.
9. For new connections, CPR starts in **Ask** mode — it asks before each paste and each Enter press. Use hotkeys to control the run: **F9** to Stop, **F8** to Pause, **F7** to Continue.

## How CPR finds the chat box

CPR uses the chat box name from your profile if one is set. If the name is empty, CPR picks the **lowest visible edit box** in the window. A search box at the top of the window is never chosen.

## How CPR knows a reply is finished

CPR needs to know when a reply has stopped streaming before it copies it. It checks three things:

- **Text stability.** The reply text must stay unchanged for `text_stable_s` seconds (or `text_stable_polls` checks).
- **No Stop/cancel button.** If a Stop or cancel button is showing near the chat box, CPR waits.
- **Optional pixel check.** CPR can check the send button's state as an extra signal.

Just before taking the reply, CPR reads it again after `settle_s` seconds. If the text changed — a pause mid-reply — CPR waits again. CPR also learns how long each window pauses inside its replies and waits a little longer than the longest pause it has seen (never less than `settle_s`, never more than `settle_max_s`).

**Two-way turns.** CPR relays one turn at a time. After it sends a message it leaves that window alone for `turn_cooldown_s` so the app can show the message, then waits for the answer: the app shows it is working, or its newest message is new and is not the one CPR just sent. A very fast answer is picked up too, and CPR never sends a window's copy of its own message back.

**Reading the reply.** CPR uses one of two methods:

- The app's **Copy button** for the latest reply. CPR copies via the clipboard, checks that the clipboard content really changed, and puts your previous clipboard back afterwards — unless you copied something new in the meantime.
- The **last message text** above the chat box, read directly without the clipboard.
- The **reply area as an image** (copy mode `ocr`), for apps that don't expose their reply text. CPR reads only the parts of the area that changed. Choose the OCR engine with `ocr.engine` in `config.json`.

## Duplicates and safety

CPR never sends the same text twice in a row to the same window. Line endings and extra spaces are not counted as a difference. A send CPR could not confirm is also remembered, so the same text is never sent again by accident. If you really want to send it again, use **Allow this text once**.

CPR also:

- **Never pastes over text** already in the chat box.
- **Stops on stop text**, such as a usage-limit banner.
- Enforces **max rounds** and **max characters** limits.
- Runs a **looks-like-a-secret** check on content before relaying.
- **Pauses while you use the keyboard or mouse**, so you can take over at any time.

## Leaving it running

1. Set **max rounds** before you start. This is your safety net.
2. Keep **Ask** mode on until a few rounds work correctly. Watch the first few exchanges to confirm CPR picks the right text and pastes it cleanly.
3. Once you trust the connection, turn **Ask** off for that connection. CPR will paste and press Enter without asking.
4. Enable **Wait for me** if you want CPR to hand off to you on a timeout instead of stopping entirely. This lets you step back in and resume.
5. Walk away. CPR will keep relaying until it hits max rounds, stop text, or a limit.

## When something goes wrong

- See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for common issues: chat box not found, reply not detected, duplicate sends, or unexpected stops.
- See [CONFIGURATION.md](CONFIGURATION.md) for all settings: `text_stable_s`, `text_stable_polls`, `settle_s`, stop text, max rounds, max characters, and direction options.
