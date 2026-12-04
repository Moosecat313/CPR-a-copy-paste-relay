## Summary
What does this change and why?

## Changes
- 

## Testing
- [ ] `python -m compileall -q .` and `python -m pyflakes relay.py gui.py theme.py hud.py dialogs.py picker.py pngio.py hotkeys.py guards.py messages.py version.py detect.py uia.py profiles.py capture_refs.py uia_probe.py selftest.py tests` are clean
- [ ] `python tests/test_smoke.py` and `python tests/check_links.py` pass
- [ ] `python selftest.py` passes (fake windows only) for changes to the relay, UI Automation or guards
- [ ] App launches; tried the change in **Dry-run** (and **Live** with *Ask me before each paste* on and *Max rounds* 1 for anything that copies, pastes or sends)
- [ ] Screenshots attached for UI changes (the CPR window only, example profile; also with Windows high contrast on if the look changed)

## Checklist
- [ ] No logs, `logs\rounds\` texts, `state.json`, `my_relay.json`, screenshots of real conversations, the built exe, or other private data committed
- [ ] No safety guard weakened or removed (or the change is explained above)
- [ ] Docs updated if behaviour or settings changed (`README.md`, `docs\`)
- [ ] CHANGELOG.md updated if user-facing
