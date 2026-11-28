"""Save reference crops of the round blue composer button from the LIVE windows (read-only).
Run while a window is idle:   python capture_refs.py idle [profile]
Run while it is generating:   python capture_refs.py busy [profile]   (state must really be busy)
Saved to each endpoint's pixel.idle_ref / pixel.busy_ref path from the profile (default: my_relay if present, else default_two_way)."""
import json, os, sys, cv2
import detect, profiles

label = sys.argv[1] if len(sys.argv) > 1 else "idle"
home = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(home, "config.json")))
prof = profiles.normalize(profiles.load(home, sys.argv[2] if len(sys.argv) > 2 else None))
os.makedirs(os.path.join(home, "refs"), exist_ok=True)
for role in ("a", "b"):
    ep = prof[role]; name = ep["name"]; path = ep["pixel"][f"{label}_ref"]
    if not path:
        print(name, f"has no pixel.{label}_ref in the profile; skipped"); continue
    found = detect.find_window(ep["window"])
    if not found:
        print(name, "window not found"); continue
    img = detect.capture(found[0])
    btn = detect.find_button(img, cfg["button"])
    if not btn:
        print(name, "button not found"); continue
    m = int(btn["r"] * 0.7)  # inner glyph only, so a stop square scores low
    cv2.imwrite(os.path.join(home, path), img[btn["cy"] - m:btn["cy"] + m, btn["cx"] - m:btn["cx"] + m])
    print(name, "saved", path, "glyph", detect.classify_glyph(btn, cfg["button"]))
