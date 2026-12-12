# Privacy and data handling

**CPR is a local-only app.** It has no server, no account, no telemetry, no update check and no network code. This page lists exactly what it reads, what it stores and where.

## Summary
| Question | Answer |
|---|---|
| Does CPR send data anywhere? | No. It makes no network connections. |
| Does it need an account or sign-in? | No. |
| Does it collect analytics or crash reports? | No. |
| What does it read? | Titles, UI Automation names and text of the two windows you choose; optional pixels of those windows for the blue-button check and OCR; the clipboard while copying and pasting. |
| What does it store? | Settings, profiles, a log, a copy of each relayed text (on by default, deleted after 30 days, can be turned off), and a small state file, all in its own folder. |
| Who can read those files? | Anyone with access to that folder on your PC. They are not encrypted. |
| How do I delete everything? | **Settings › Privacy › Delete saved texts now** removes the relayed texts. To remove everything, close CPR and delete the `logs\` folder (and any profiles you no longer want, including `profiles\.deleted\`). CPR writes nothing outside its folder and nothing to the registry. |
| Does it change my clipboard? | Only while it copies and pastes. Afterwards it **puts your previous clipboard text back** (or empties the clipboard if it held no text), and relayed text is marked so it stays out of Windows clipboard history, cloud clipboard and clipboard-monitoring tools. |

## What CPR reads
- **Window list:** top-level window titles and program paths, to find the windows named by the profile and to fill the window picker. Nothing in the list is saved unless you save a profile.
- **UI Automation tree of the two chosen windows:** control types, names, positions and text, to find the message box, Copy and Stop buttons and the last reply. The probe shows the same data on screen.
- **Screen pixels of the two chosen windows** (`PrintWindow`, in memory only) when the profile uses the blue-button check or OCR. Images are not saved, except the reference crops that you deliberately capture with `capture_refs.py` into `refs\`.
- **Text recognition:** if enabled, an OCR engine on this PC reads a strip of the window image, or the reply area with copy mode `ocr`: the Windows OCR engine, or the small engine bundled in CPR. Both run locally and offline.
- **The clipboard:** before a transfer CPR remembers the text on the clipboard. After pressing a Copy button it reads the clipboard to get the text; when pasting, it writes the relay text to the clipboard together with the Windows formats that exclude it from **clipboard history**, **cloud clipboard** sync and **clipboard monitors** (`hide_from_clipboard_history`). When the transfer ends, successfully or not, your earlier text is put back (`restore_clipboard`); if the clipboard held no text (nothing, or an image or files, which CPR can't put back) it is emptied so the relayed text doesn't linger. The remembered text stays in memory only.
- **Windows appearance settings:** whether high contrast is on and its colours, and the animation setting. These are only read, never changed.
- **The window under the pointer** (only while you use **Pick with the mouse**): its title, program and position, to outline it. Nothing is saved unless you click to choose it.
- **Keyboard and mouse idle time:** in Live mode CPR asks Windows how long ago you last used the keyboard or mouse (`GetLastInputInfo`), only to wait until you're done. Nothing about your input is recorded.

## What CPR writes (all under the folder that holds `config.json`)
| File | Content | Sensitive? |
|---|---|---|
| `config.json` | General settings, *Ask me before each paste*, the window position and the last profile used | No |
| `profiles\*.json` | Window title patterns, program names, message-box names, regexes | Possibly: titles can name documents or conversations |
| `logs\relay.log` (+ up to 3 rotated files) | Timestamped actions, window titles, state changes, character counts; **the first line (up to 100 characters) of each relayed message only if `log_text_preview` is on** (off by default) | Yes (titles) |
| `logs\rounds\*.txt` | The **full text** of each relayed message, if `save_full_text` is on (default on, so you can check what was sent) | Yes |
| `logs\state.json` | SHA-1 digests of the last text sent to each side (not the text) | Low |
| `refs\*.png` | Reference crops of the send button that you captured | Low (a small button image) |

### Privacy settings (Settings › Privacy, `config.json` → `privacy`)
| Setting | Default | Effect |
|---|---|---|
| `save_full_text` | on | Save each relayed text in `logs\rounds\` |
| `keep_days` | 30 | Delete saved texts older than this at start-up and after each run (0 = keep) |
| `log_text_preview` | off | Write the first line of each text to `relay.log` |
| `restore_clipboard` | on | Put your clipboard back after each transfer |
| `hide_from_clipboard_history` | on | Keep relayed text out of clipboard history, cloud clipboard and clipboard monitors |

`relay.log` rotates at 2 MB and keeps three old files. The Log tab hides window titles and text unless you switch on *Show window titles and text*.

## What leaves the PC
Only what CPR types and pastes into the **target window you chose**: the relayed text. What that app then does with it (including sending it over a network) is governed by that app, not CPR. Choose your pairing accordingly.

## Repository and releases
The repository ignores `logs\`, round files, `state.json`, `*.log`, `my_*.json` profiles, screenshots folders and the built exe, and CI scans the full git history for secrets. The screenshots in `docs\screenshots\` show only CPR windows with the example profile (the Safety check is pointed at two empty example windows); they contain no text from other apps and no personal paths. If you contribute, never commit logs, round texts, private profiles or screenshots of real conversations.

## Sharing logs for support
Use **Copy log for sharing** on the Log tab: it copies the log with window titles and quoted text replaced by placeholders. Read it before posting. Never attach `logs\rounds\*.txt` or `my_relay.json`.

## Third-party components
CPR is built from open-source Python libraries (Python with tkinter, comtypes and Windows Runtime projections for OCR, an optional bundled offline OCR engine; PyInstaller for packaging). None of them is configured to transmit data. See [`requirements.txt`](../requirements.txt) for the pinned versions.
