"""Read-only UIA probe: lists buttons, edits and key text of the two windows in a profile.
Usage: python uia_probe.py [profile]
The first query may show little; some apps only expose their accessibility tree after that, so the probe waits and retries."""
import os, re, sys, time
import detect, profiles, uia

HERE = os.path.dirname(os.path.abspath(__file__))
name = sys.argv[1] if len(sys.argv) > 1 else None
prof = profiles.load(HERE, name)
for role in ("a", "b"):
    ep = prof[role]
    label = ep["name"] or role
    f = detect.find_window(ep["window"])
    if not f:
        print(label, "not found"); continue
    uia.snapshot(f[0], 0); time.sleep(4)
    els = uia.snapshot(f[0], 0); print(f"== {label}: {len(els)} elements")
    for i in els:
        if re.search(r"copy|stop|voice|dictat|worked for|usage limit|writing|prompt|message|composer|send", i.name, re.I):
            print(" ", i.ctype, repr(i.name[:70]), i.rect)
