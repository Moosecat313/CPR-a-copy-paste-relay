# Security Policy

## Supported versions
| Version | Supported |
|---|---|
| 0.10.x (latest: 0.10.0) | Yes |
| 0.9.x (no longer published) | No |
| 0.8.x and older (no longer published) | No |
| 0.7.x and older (no longer published) | No |

## Reporting a vulnerability
Please report security issues **privately**. Do not open a public issue.

- Use GitHub's **private vulnerability reporting** (Security tab → *Report a vulnerability*) where it is enabled for this repository, or
- contact the maintainer, Chris Monoxide, through GitHub ([@Moosecat313](https://github.com/Moosecat313)).

Include the version, Windows build, steps to reproduce and the impact you expect. Never include log files, `logs\rounds\` texts, private profiles or screenshots of real conversations in a report; describe the problem or use made-up text.

What to expect: an acknowledgement within 7 days, an assessment within 14 days, and a fix or mitigation plan for confirmed issues. Credit is given in the changelog unless you ask otherwise.

## Scope
In scope: the CPR app and its build and release pipeline (this repository, CI workflows, the release zip).
Out of scope: terms-of-service questions about the apps CPR is pointed at, issues that need an already-compromised Windows account or administrator access, and the behaviour of the other apps themselves (what a target app does with text CPR pastes into it).

## Threat model summary
CPR is an offline, single-user desktop app. It has no server, makes no network calls, collects no telemetry, and runs with the user's normal rights (no installer, no admin needed). It does act on other windows on the user's behalf (copy, paste, Enter), so the main risks are sending the wrong text to the wrong place and leaving private text on disk.

| Asset | Main threats | Key mitigations |
|---|---|---|
| User's PC and account | Malicious or malformed `config.json` or profile; regex abuse; a swapped exe | Profiles are parsed as JSON only and validated before a run (unknown modes and regexes that do not compile are rejected); no code is loaded from data files; release SHA-256 sums; no network code |
| Keyboard and clipboard input to other windows | Pasting into the wrong window or over a draft; runaway automation; resending the same text | Dry-run by default; a Safety check showing both windows and the next text before Live; no guessing between matching windows, and confirmed windows are pinned; *Ask me before each paste* prompts name the target and preview the text; when an app needs a click CPR waits for you and never clicks unknown things; target window must be in front with an empty, focused message box and not busy; paste and send are verified; size cap, repeat-text, secret and must-match checks; max rounds (default 1); a verified stop key plus an always-visible Stop button; a stop-text hard stop; the clipboard text is restored |
| Privacy (relayed text, window titles) | Text or titles leaking through logs, round files or screenshots | Local files only, nothing sent anywhere; `logs\`, round files and state are git-ignored; docs and templates warn never to post them; repository screenshots show only CPR windows and empty example windows, with no text from other apps |
| Clipboard | Overwriting what the user had copied; relayed text lingering in clipboard history or cloud sync | The user's clipboard text is put back after each transfer (or the clipboard is emptied if it held no text), unless the user copied something new meanwhile, which is never overwritten; relayed text carries the formats that keep it out of clipboard history, cloud clipboard and clipboard monitors. Images or files on the clipboard are not restored |
| Build and supply chain | Vulnerable or swapped dependencies; leaked secrets; tampered Actions | Pinned `requirements.txt`; pip-audit gate in CI; Dependabot; SHA-pinned Actions; least-privilege tokens; gitleaks over the full history; CodeQL |

The full STRIDE analysis, trust boundaries and known limitations are in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md); the user-facing guards are in [docs/SAFETY.md](docs/SAFETY.md). The latest pre-publication security check (static analysis, dependency audit, secret scan of the tree and the full history) is in [SECURITY-REPORT.md](SECURITY-REPORT.md).
