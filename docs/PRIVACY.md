# Privacy and data handling

**CPR is a local-only app.** It has no server, no account, no telemetry, no update check and no network code. This page lists exactly what it reads, what it stores and where.

## Summary
| Question | Answer |
|---|---|
| Does CPR send data anywhere? | No. It makes no network connections. |
| Does it need an account or sign-in? | No. |
| Does it collect analytics or crash reports? | No. |
| What does it read? | Titles, UI Automation names and text of the two windows you choose; optional pixels of those windows for the blue-button check and OCR; the clipboard while copying and pasting. |
| What does it store? | Settings, profiles, a log, a copy of every relayed text, and a small state file, all in its own folder. |
| Who can read those files? | Anyone with access to that folder on your PC. They are not encrypted. |
| How do I delete everything? | Close CPR and delete the `logs\` folder (and any profiles you no longer want). CPR writes nothing outside its folder and nothing to the registry. |

## What CPR reads
- **Window list:** top-level window titles and program paths, to find the windows named by the profile and to fill the window picker. Nothing in the list is saved unless you save a profile.
- **UI Automation tree of the two chosen windows:** control types, names, positions and text, to find the message box, Copy and Stop buttons and the last reply. The probe shows the same data on screen.
- **Screen pixels of the two chosen windows** (`PrintWindow`, in memory only) when the profile uses the blue-button check or OCR. Images are not saved, except the reference crops that you deliberately capture with `capture_refs.py` into `refs\`.
- **Text recognition:** if enabled, the Windows OCR engine on this PC reads a strip of the window image. It runs locally.
- **The clipboard:** after pressing a Copy button, CPR reads the clipboard to get the text. When pasting, it writes the relay text to the clipboard. **The previous clipboard contents are not restored.**

## What CPR writes (all under the folder that holds `config.json`)
| File | Content | Sensitive? |
|---|---|---|
| `config.json` | General settings only | No |
| `profiles\*.json` | Window title patterns, program names, message-box names, regexes | Possibly: titles can name documents or conversations |
| `logs\relay.log` | Timestamped actions, window titles, state changes, character counts, and **the first line (up to 100 characters) of each relayed message** | Yes |
| `logs\rounds\*.txt` | The **full text** of each relayed message | Yes |
| `logs\state.json` | SHA-1 digests of the last text sent to each side (not the text) | Low |
| `refs\*.png` | Reference crops of the send button that you captured | Low (a small button image) |

The log is appended and never rotated, and round files accumulate until you delete them.

## What leaves the PC
Only what CPR types and pastes into the **target window you chose**: the relayed text. What that app then does with it (including sending it over a network) is governed by that app, not CPR. Choose your pairing accordingly.

## Repository and releases
The repository ignores `logs\`, round files, `state.json`, `*.log`, `my_*.json` profiles, screenshots folders and the built exe, and CI scans the full git history for secrets. The screenshots in `docs\screenshots\` show only the CPR window with the example profile. If you contribute, never commit logs, round texts, private profiles or screenshots of real conversations.

## Sharing logs for support
Before attaching a log to an issue, open it and remove window titles and message lines that you do not want public. Never attach `logs\rounds\*.txt` or `my_relay.json`.

## Third-party components
CPR is built from open-source Python libraries (PySide6, pywinauto, comtypes, pywin32, OpenCV, NumPy, Pillow and Windows Runtime projections for OCR; PyInstaller for packaging). None of them is configured to transmit data. See [`requirements.txt`](../requirements.txt) for the pinned versions.
