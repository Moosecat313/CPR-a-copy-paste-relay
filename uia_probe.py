"""Read-only UIA probe: lists buttons, edits and key text of the two windows in a profile.
Usage: python uia_probe.py [profile]
The first query may show little; some apps only expose their accessibility tree after that, so the probe waits and retries."""
import os, re, sys, time
from pywinauto import Desktop
import detect, profiles

HERE = os.path.dirname(os.path.abspath(__file__))
name = sys.argv[1] if len(sys.argv) > 1 else None
prof = profiles.load(HERE, name)
for role in ("a", "b"):
    ep = prof[role]
    label = ep["name"] or role
    f = detect.find_window(ep["window"])
    if not f:
        print(label, "not found"); continue
    w = Desktop(backend="uia").window(handle=f[0]); w.descendants(); time.sleep(4)
    els = w.descendants(); print(f"== {label}: {len(els)} elements")
    for e in els:
        i = e.element_info
        if re.search(r"copy|stop|voice|dictat|worked for|usage limit|writing|prompt|message|composer|send", i.name or "", re.I):
            print(" ", i.control_type, repr((i.name or "")[:70]), i.rectangle)
