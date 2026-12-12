# Safety model

CPR (Copy-Paste Relay) is a local Windows tool that copies finished replies between two chat windows. It reads windows through UI Automation, checks each reply against a set of guards, and pastes it into the target window's message box. This document summarises the safety guards that protect you from wrong, runaway, or unwanted sends.

## Defaults

Dry-run is the default mode. In dry-run CPR reads only — it never clicks, copies, pastes, or types. New or changed connections ask before each paste and each Enter. Saving a connection never stores a permanent Live permission. Live always opens a Target check first, showing you the full title and program of each window and the next text before any run begins.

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
