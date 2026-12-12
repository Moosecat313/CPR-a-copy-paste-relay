# CPR threat model

Method: STRIDE per element. Reviewed 2026-12 and still applies to v0.10.0 (0.10.0 changes only the interface; review notes from 0.7.0: tkinter UI, Step merged into Live as *Ask me before each paste*, *Wait for me* / *Hand off to me* waits for the user instead of halting on a time-out, and Pick with the mouse reads the window under the pointer; no network, no new permissions, CPR still never clicks unknown controls).

## 1. System overview
CPR is a single-user Windows desktop app. It reads two chosen windows through UI Automation, and when the source window is finished it copies the source's last reply and pastes it into the target window's message box, pressing Enter (and, in a two-way profile, does the same in the other direction). It has no server component and makes no network connections. It runs with the signed-in user's normal rights.

```mermaid
flowchart LR
    subgraph User["Windows user session (medium integrity)"]
        UI[CPR window<br/>tkinter] --> Eng[Relay engine<br/>look, guard, transfer]
        Eng --> UIA[UI Automation reads<br/>names, text, rectangles]
        Eng --> Pix[PrintWindow pixels<br/>+ Windows OCR, in memory]
        Eng --> Clip[(Clipboard)]
        Eng -- Ctrl+V, Enter, optional click --> Tgt[[Target window]]
        UIA -. reads .-> Src[[Source window]]
        Eng <--> Files[(App folder<br/>config.json, profiles/*.json)]
        Eng --> Out[(logs/relay.log<br/>logs/rounds/*.txt<br/>logs/state.json)]
        Hot[[RegisterHotKey<br/>stop / pause / confirm, verified]] --> Eng
    end
    Repo[(GitHub repo + CI)] -. build .-> Exe[CopyPasteRelay.exe<br/>release zip]
```

## 2. Assets
| Asset | Why it matters |
|---|---|
| A1. The user's PC and Windows account | CPR runs as the user; a bug that runs code or leaks credentials affects everything they own. |
| A2. Keyboard and clipboard input to other windows | Wrong or runaway input can act in the wrong window (chat, browser, terminal, documents). |
| A3. Privacy: relayed text, window titles, logs | The relayed text can be anything the user's apps show; logs and round files are often shared when asking for help. |
| A4. The user's accounts in the paired apps | Heavy or unattended automation can breach an app's terms or limits. |
| A5. Build pipeline and dependencies | A compromised dependency or workflow ships malware to every user. |

## 3. Trust boundaries
| # | Boundary | Data crossing it | Trust |
|---|---|---|---|
| TB1 | Files in the app folder → CPR | `config.json`, `profiles\*.json`, `refs\*.png`, `logs\state.json` | **Untrusted**: any process running as the user, or someone with access to the folder, can edit them. |
| TB2 | Other apps' windows → CPR (UI Automation, pixels, clipboard) | Control names, text, rectangles, window titles, image data, the clipboard text | **Untrusted**: the text is whatever the other app (or the person or service behind it) shows. It is only ever treated as data: matched against regexes, hashed, saved and pasted. |
| TB3 | CPR → target window (keyboard focus, Ctrl+V, Enter, click) | The relayed text and two key presses | Output to an app CPR does not control. Whatever the target does with it is outside CPR. |
| TB4 | Other processes on the PC → clipboard and foreground window | Clipboard contents, focus changes | **Untrusted**: another program can change the clipboard or steal focus between CPR's checks. |
| TB5 | GitHub repo and CI → released exe | Source, dependencies, workflows, artifacts | Trusted only as far as pinning, review and checksums allow. |

## 4. Threats and mitigations (STRIDE)
### Spoofing
| Threat | Mitigation |
|---|---|
| A different window matches the profile's title (a look-alike, or a second copy of the app) and receives the text | Title regexes plus a program-path filter (*must contain* / *must NOT contain*); a profile with no pattern, or one that matches every title without a program filter, is refused; **in Live, more than one match halts** instead of guessing; the **Safety check** shows the full title and program of each window (with an on-screen outline) and the next text before any Live run; confirmed windows are **pinned by handle** and a closed, retitled or re-owned window halts the run; CPR's own windows are never matched; *Ask me before each paste* prompts name the target window; Pick with the mouse saves the exact title and program. |
| A tampered exe in a download | Release SHA-256 sums in the notes and in `SHA256SUMS.txt`; per-user, no installer, nothing is registered with Windows. The exe is not code-signed (see residual risks). |

### Tampering
| Threat | Mitigation |
|---|---|
| Edited `config.json` or profile makes CPR send more or to the wrong place | Files are parsed as JSON (no code execution); `profiles.validate` rejects unknown modes, a bad direction, empty or match-everything window patterns and regexes that do not compile; *Tested* is computed from a fingerprint of the window and message-box settings, so an edited profile shows as untested and a Live run needs an extra acknowledgement; the guards (size cap, repeat text, must-match, empty/idle target) run regardless of the profile. Anyone who can edit those files already acts as the user. |
| The clipboard is changed by another program between copy and paste | `paste_text` writes the relay text to the clipboard only after the *Ask me before each paste* confirmation (when on), immediately before Ctrl+V; the paste is verified in the target box. Text pasted by another program would normally differ in its first 25 normalised characters and fail the verification (see residual risks for the limits of that check). |
| Text from one app injects instructions or oversized data into the other | The text is length-capped (60,000 characters), optionally restricted by a *must match* regex per direction, checked for things that look like secrets, never executed by CPR, and the repeat guard stops loops. What the target does with it is outside CPR. |
| Focus is stolen between the checks and the key press | After a confirmation or a *Continue* the window is brought to the front and the message box re-checked; the foreground is checked immediately before Ctrl+V and again before Enter; a mismatch halts. Live waits until the user has stopped typing or using the mouse, so their input doesn't collide with CPR's; the run bar never takes focus. A very short race remains (residual risks). |

### Repudiation
| Threat | Mitigation |
|---|---|
| "What did CPR send, and when?" | `logs\relay.log` records every look, action and halt with timestamps; `logs\rounds\` keeps the full text of each relayed message. |

### Information disclosure
| Threat | Mitigation |
|---|---|
| Relayed text or window titles leak through logs, round files, profiles or screenshots | Everything stays local; `logs\`, round files, `state.json`, `*.log`, private `my_*.json` profiles and the exe are git-ignored; issue templates, SECURITY.md and the docs say never to post them; repository screenshots show only CPR windows with the example profile and empty example windows; CI runs a gitleaks scan over the full history. |
| Sending text to the wrong app | See Spoofing; the Safety check, window pinning and the ambiguity halt; the must-match patterns and the stop-text hard stop. |
| Secrets in the relayed text are forwarded | The secret check stops text that looks like a private key, password or token assignment, access key or card number; *Allow this text once* is a deliberate per-text exception. |
| The clipboard retains or syncs the last relayed text | The user's clipboard text is remembered and **restored** after each transfer (otherwise the clipboard is emptied); relayed text carries the formats that exclude it from clipboard history, cloud clipboard and clipboard monitors. Images and files on the clipboard are not restored (residual risks). |
| Network exfiltration | There is no network code. The only exfiltration path is the target app itself. |

### Denial of service
| Threat | Mitigation |
|---|---|
| A runaway loop floods the target app or burns usage limits | *Max rounds* (default 1; shortcuts use 10 and 1), the repeat-text guard, the target-busy guard, a stop-text hard stop (for example limit banners), timeouts on every wait, a countdown before an auto-started Live run, and a stop key that is **verified** at start (a missing stop key is shown and must be acknowledged for Live) plus an always-on-top Stop button. |
| While CPR waits for you (hand-off, time-out, pause) you click in the target and leave a draft, or switch windows | *Continue* only resumes the normal checks: the confirmed window must still match, its message box must be empty and focused, the target must have finished; any failure halts. CPR never clicks on your behalf. |
| Pick with the mouse chooses a look-alike window | The pick saves the exact title and program; the main view and the Safety check show the match count and the full title, and a pick of the other side's window is refused. |
| A keypress meant for another program confirms a paste | The confirm key is separate from pause and registered only while CPR waits for you (a prompt, a hand-off or a pause); keys are not held while idle. |
| CPR hangs on an unresponsive window | UI Automation reads happen in a worker thread; Stop and Pause are checked every 200 ms between steps; closing the window sets the stop event and waits up to 3 seconds. A single blocked UI Automation call can still delay a stop (residual risks). |
| A huge log or round folder | `relay.log` rotates at 2 MB with three old files; saved texts are deleted after `keep_days` (30); the size cap limits each round file. |

### Elevation of privilege
| Threat | Mitigation |
|---|---|
| CPR is used to push input into a more privileged window | Windows blocks input from a normal process to an elevated window (UIPI); CPR does not request elevation, does not install a service or driver, and writes only inside its own folder. |
| Malicious profile or config loads code | Data files are JSON only; there is no `eval`, plugin loading or import from data. |
| Malicious regexes (catastrophic backtracking) | Regexes come from the user's own profile; a bad one can slow the app but cannot run code. Titles and text are bounded in size. |

### Supply chain (cross-cutting, A5)
| Threat | Mitigation |
|---|---|
| A vulnerable or swapped dependency | Exact versions pinned in `requirements.txt`; **pip-audit** fails CI on known vulnerabilities; Dependabot updates pip packages and Actions weekly (grouped). |
| A tampered or compromised Action | All Actions are pinned to commit SHAs; workflow tokens are read-only except the CodeQL `security-events` permission; `persist-credentials: false` on checkout. |
| Secrets committed | gitleaks over the **full** history in CI; GitHub secret scanning and push protection; the app handles no secrets. |
| Malicious files in a release zip | CI fails the build if the zip contains logs, round files, state, private profiles or debug files. Checksums are published. |
| Code-level flaws | CodeQL (Python, `security-extended`) on every push and pull request and weekly; pyflakes in CI. |

## 5. Residual risks and follow-ups
- **Wrong window or box, short race.** Between the last check and the key press another window could take focus. The checks make this unlikely, not impossible; use Dry-run and *Ask me before each paste* for new profiles.
- **Weak paste verification.** The paste is accepted when the first 25 normalised characters of the text appear in the box (or the box is non-empty and the blue-button check agrees). A box that already held the same first characters is excluded by the "composer must be empty" rule, but a partial paste would not be noticed.
- **UI Automation is a best-effort reader.** Apps can expose wrong or stale text; "done" detection is a heuristic. The guards turn most failures into halts, not into wrong sends.
- **No isolation from the target app.** Anything CPR pastes is treated by the target as typed by the user.
- **Unsigned exe.** SmartScreen shows an unknown-publisher warning; verify the SHA-256. Code signing would need a paid certificate.
- **Logs are plain text.** Anyone with access to the folder can read saved texts and window titles. Turn off *Save each relayed text* if you don't need it, use disk encryption, and keep the retention short.
- **Clipboard restore covers text only.** If you had an image or files on the clipboard, CPR empties it instead of restoring them.
- **Secret check is a heuristic.** It catches common shapes of keys, tokens and card numbers, not every secret.
- **Same-text memory is a hash.** `logs\state.json` stores SHA-1 digests for the repeat guard only; SHA-1 is adequate here (no adversary model) but not collision-resistant.
- **Follow-ups:** optional code signing; storing settings and logs under the user profile instead of the app folder.
