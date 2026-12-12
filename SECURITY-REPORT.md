# Security report

Pre-publication security check of CPR 0.9.0-dev (branch `detect-0.9`, based on v0.8.2). Run on 2026-12-12 with development tools only; none of them is a CPR runtime dependency.

## Summary

| Check | Tool | Result |
|---|---|---|
| Secrets in the full git history (every branch and tag) | gitleaks 8.30.1 (checksum-verified download), `git --log-opts=--all` | **No leaks found** (89 commits with changes scanned) |
| Secrets in the tracked files | gitleaks 8.30.1, `dir` over a clean checkout of the branch | **No leaks found** |
| Secrets and private material in history, second opinion | `git grep` over every commit for private keys, access-key and token formats, e-mail addresses, absolute user and project folders | No secrets. One absolute project-folder path, see below |
| Python static analysis | bandit 1.9.4 over all 27 tracked Python files (7,352 lines) | **0 high, 0 medium**, 39 low (see below) |
| Known-vulnerable dependencies | pip-audit over `requirements.txt` | **No known vulnerabilities found** |
| Lint | pyflakes | Clean |
| Tests | smoke tests, end-to-end self-tests on CPR's own fake windows (Live into fake windows only), streaming chat-box test | All pass |

## Findings and how they were handled

- **SHA-1 use (bandit B324, high).** SHA-1 is used only for non-security fingerprints: the same-text check, the profile fingerprint, the single-instance name and the change signature of a window. Every call now says `usedforsecurity=False`, which documents the intent; the fingerprints are unchanged. Resolved.
- **Low findings (39).** `try/except/pass` around optional Windows calls where failure is harmless (19); starting programs (14): `subprocess` in the self-tests and in a developer-only screenshot helper, always with fixed argument lists and never a shell, and `os.startfile` to open CPR's own help files and log folder; the `subprocess` import itself (4); `assert` in a test-only helper (2). Reviewed; accepted.
- **Absolute project-folder path in old history.** The first public commit of the build spec (November 2026) contained an absolute path to the project folder on the author's PC. It holds no user name, secret or personal data and was removed in the next commit, which made the spec portable. It is not in the current files. History was not rewritten.
- **Test fixtures.** `tests/test_smoke.py` contains made-up key-like strings that test the looks-like-a-secret check; they are listed in `.gitleaksignore` and are not real secrets.

## Private material

- Not tracked anywhere in the published history: personal settings, private profiles, logs, saved relay texts, state files, engineering notes, local build folders and executables. `config.json` and `profiles/default_two_way.json` in the repository are the shipped examples; `.gitignore` keeps `logs/`, `profiles/my_*.json`, `engineering/` and build output out of commits.
- The tracked files contain no absolute user folders and no e-mail addresses other than GitHub's no-reply form in commit metadata.

## Scope and limits

This report covers the source tree, the git history and the Python dependencies. It does not cover the behaviour of the apps CPR is pointed at, code signing (the executable is not signed), or a penetration test. The release workflow repeats the secret scan, pip-audit and CodeQL on every push. See [SECURITY.md](SECURITY.md) to report a problem.
