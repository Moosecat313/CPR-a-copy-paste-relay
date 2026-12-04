"""Smoke tests that need no other app and no desktop interaction (they run in CI).

Run:  python tests/test_smoke.py
The live end-to-end test against fake windows is selftest.py (needs an interactive desktop)."""
import copy, json, os, re, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import profiles  # noqa: E402

failures = []


def check(label, cond):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


# ---- every module imports (catches syntax errors, missing dependencies and packaging mistakes)
for mod in ("version", "guards", "messages", "hotkeys", "pngio", "detect", "uia", "profiles", "relay", "theme", "hud", "picker", "dialogs", "gui"):
    try:
        __import__(mod)
        check(f"import {mod}", True)
    except Exception as e:  # pragma: no cover
        check(f"import {mod}: {e!r}", False)

# ---- shipped profile
shipped = json.load(open(os.path.join(ROOT, "profiles", "default_two_way.json"), encoding="utf-8"))
import version as _v
_cl = re.search(r"^## \[(\d+\.\d+\.\d+)\]", open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read(), re.M)
check("version.py matches the first numbered CHANGELOG heading", _cl and _cl.group(1) == _v.__version__)
check("shipped profile validates", profiles.validate(profiles.normalize(shipped)) == [])
check("shipped profile matches the built-in default", profiles.normalize(shipped) == profiles.normalize(profiles.DEFAULT_PROFILE))
check("shipped example uses placeholder titles", all("App" in rx for r in ("a", "b") for rx in shipped[r]["window"]["title_regex"]))

# ---- validation
base = profiles.normalize(profiles.DEFAULT_PROFILE)
def mutated(fn):
    p = copy.deepcopy(base); fn(p); return profiles.validate(p)
check("rejects an unknown direction", bool(mutated(lambda p: p.update(direction="sideways"))))
check("rejects an unknown copy mode", bool(mutated(lambda p: p["a"]["copy"].update(mode="nope"))))
check("rejects an unknown busy method", bool(mutated(lambda p: p["b"]["busy"].update(method="nope"))))
check("rejects a bad title regex", bool(mutated(lambda p: p["a"]["window"].update(title_regex=["("]))))
check("rejects a bad must_match regex", bool(mutated(lambda p: p["a_to_b"].update(must_match="["))))
check("accepts a one-way profile", mutated(lambda p: p.update(direction="one_way")) == [])
check("rejects a side with no window chosen", bool(mutated(lambda p: p["a"]["window"].update(title_regex=[]))))
check("rejects a match-everything title pattern", bool(mutated(lambda p: p["b"]["window"].update(title_regex=[".*"], require_exe_contains=""))))
check("rejects an empty / anchor-only title pattern", bool(mutated(lambda p: p["a"]["window"].update(title_regex=["^"], require_exe_contains=""))))
check("allows a broad pattern when a program filter is set", mutated(lambda p: p["b"]["window"].update(title_regex=[".*"], require_exe_contains="app.exe")) == [])
check("the default endpoint has no window pattern", profiles.EP_DEFAULTS["window"]["title_regex"] == [])

# ---- normalisation fills defaults and keeps a single regex string usable
minimal = profiles.normalize({"name": "Mini", "a": {"window": {"title_regex": "^X$"}}})
check("normalize fills defaults", minimal["b"]["copy"]["mode"] == "last_text" and minimal["id"] == "mini")
check("an incomplete profile is reported, not silently matched to any window", bool(profiles.validate(minimal)))
check("normalize wraps a string regex in a list", minimal["a"]["window"]["title_regex"] == ["^X$"])

# ---- load / save / preferred profile in a throw-away home
with tempfile.TemporaryDirectory() as home:
    names = profiles.list_profiles(home)
    check("the example profile is created when missing", names == [profiles.DEFAULT_ID])
    check("preferred profile is the example by default", profiles.preferred_id(home) == profiles.DEFAULT_ID)
    mine = profiles.normalize({"name": "Mine", "id": profiles.LOCAL_ID})
    profiles.save(home, mine)
    check("a local my_relay profile is preferred", profiles.preferred_id(home) == profiles.LOCAL_ID)
    check("saved profile loads back", profiles.load(home, profiles.LOCAL_ID)["name"] == "Mine")
    check("missing profile raises", raises(lambda: profiles.load(home, "does_not_exist"), FileNotFoundError))
    # tested is computed: a Step round marks it, changing a window pattern clears it, the flag can't be hand-set
    ex = copy.deepcopy(profiles.DEFAULT_PROFILE); ex.update(id="t1", tested=True); profiles.save(home, ex)
    check("a hand-set tested flag is ignored", profiles.load(home, "t1")["tested"] is False)
    profiles.mark_tested(home, "t1", 2)
    check("a Step round marks the profile tested", profiles.is_tested(profiles.load(home, "t1")))
    t1 = profiles.load(home, "t1"); t1["b"]["window"]["title_regex"] = ["^Other App$"]; profiles.save(home, t1)
    check("changing the target window clears tested", not profiles.is_tested(profiles.load(home, "t1")))
    dup = profiles.duplicate(home, "t1", "Copy of t1")
    check("duplicate makes a new untested profile", dup != "t1" and not profiles.is_tested(profiles.load(home, dup)))
    moved = profiles.delete(home, dup)
    check("delete keeps a recoverable copy", os.path.exists(moved) and dup not in profiles.list_profiles(home))
    check("the example profile can't be deleted", raises(lambda: profiles.delete(home, profiles.DEFAULT_ID), ValueError))

# ---- the shipped config.json works with the shipped profile
import relay  # noqa: E402
cfg = relay.load_cfg(os.path.join(ROOT, "config.json"), profile=copy.deepcopy(shipped))
check("config.json + profile compile", cfg["two_way"] is True and set(cfg["ep"]) == {"a", "b"})
check("dry-run safety defaults", cfg["safety"]["max_rounds"] >= 1 and cfg["safety"]["max_chars"] > 0)
import hotkeys  # noqa: E402
keys = hotkeys.keys_from_cfg(cfg)
check("hotkeys: stop F9, pause F8, confirm F7, start off", keys == {"stop": "F9", "pause": "F8", "confirm": "F7", "start": ""})
check("pause and confirm are different keys", keys["pause"] != keys["confirm"])
check("old config layout still works", hotkeys.keys_from_cfg({"hotkeys": {"start_pause": "F6", "stop": "F10"}})["pause"] == "F6")
check("hotkey parse F9", hotkeys.parse("F9") == (0, 0x78))
check("hotkey parse Ctrl+Alt+S", hotkeys.parse("ctrl+alt+s") == (0x3, ord("S")))
check("hotkey parse rejects a bare letter", raises(lambda: hotkeys.parse("s"), ValueError))
check("hotkey parse rejects junk", raises(lambda: hotkeys.parse("Ctrl+Banana"), ValueError))
check("hotkey label", hotkeys.label("ctrl+shift+f9") == "Ctrl+Shift+F9" and hotkeys.label("") == "off")
check("config has privacy and safety defaults", cfg["privacy"]["restore_clipboard"] and cfg["safety"]["sensitive_guard"])

# ---- guards that need no windows
import uia, guards, messages  # noqa: E402
check("whitespace is normalised for paste verification", uia._norm("a \n  b\t c") == "a b c")
check("secret: password assignment", guards.sensitive_findings("password: hunter2abc") != [])
check("secret: private key block", guards.sensitive_findings("-----BEGIN RSA PRIVATE KEY-----") != [])
check("secret: card number (Luhn)", guards.sensitive_findings("card 4111 1111 1111 1111") != [])
check("secret: ordinary text passes", guards.sensitive_findings("Step 1A - please review the plan and reply with notes.") == [])
check("preview collapses lines and cuts", guards.preview("a\nb" + "x" * 400, 20).startswith("a \u23ce b") and guards.preview("x" * 400, 20).endswith("\u2026"))
check("wildcard detection", guards.is_wildcard(".*") and guards.is_wildcard("") and not guards.is_wildcard("^Target App$"))
JARGON = ("composer", "uia", "setvalue", "foreground", "edit)", "exception", "traceback")
bad = [k for k in messages.TEXT if any(j in (messages.TEXT[k][0] + messages.TEXT[k][1]).lower() for j in JARGON)]
check("halt messages use plain language", bad == [])
ex_ = messages.explain("paste_unverified", "x", {"a": "Writer", "b": "Reviewer"}, {"src": "a", "dest": "b", "copied": True, "pasted": "maybe"})
check("halt report says what was and wasn't done", any("Writer" in d for d in ex_["did"]) and any("couldn't confirm" in d for d in ex_["did"]) and "Didn't press Enter" in ex_["did"][2])
check("every halt code has a message", all(c_ in messages.TEXT for c_ in ("user_stop", "ambiguous", "target_changed", "sensitive", "same_text", "not_found")))

# ---- the engine without real windows: ambiguity, pinning, Step confirm / skip, pause never confirms
import threading, time  # noqa: E402
import detect  # noqa: E402
import logging  # noqa: E402
log = logging.getLogger("smoke"); log.addHandler(logging.NullHandler())
with tempfile.TemporaryDirectory() as tmp:
    c2 = copy.deepcopy(cfg); c2["paths"]["state"] = os.path.join(tmp, "state.json"); c2["paths"]["rounds"] = os.path.join(tmp, "rounds")
    two = [dict(hwnd=1, title="Target App", exe="app.exe", area=10), dict(hwnd=2, title="Target App", exe="app.exe", area=5)]
    orig_fw, orig_wi = detect.find_windows, detect.window_info
    detect.find_windows = lambda spec: list(two)
    detect.window_info = lambda h: dict(alive=True, title="Something else", exe="app.exe", visible=True, minimised=False)
    try:
        r = relay.Relay(c2, "live", log, threading.Event(), threading.Event(), False)
        try:
            r.locate("b"); amb = None
        except uia.Halt as e:
            amb = e.code
        check("live refuses when two windows match", amb == "ambiguous")
        rd = relay.Relay(c2, "dry-run", log, threading.Event(), threading.Event(), False)
        check("dry-run uses the biggest match and reports the count", rd.locate("b")["hwnd"] == 1 and rd.locate("b")["n"] == 2)
        rp = relay.Relay(c2, "live", log, threading.Event(), threading.Event(), False, pins={"b": dict(hwnd=2, title="Target App", exe="app.exe")})
        check("a confirmed window is used even when another matches", rp.locate("b")["hwnd"] == 2)
        two.pop(1)
        try:
            rp.locate("b"); ch = None
        except uia.Halt as e:
            ch = e.code
        check("halts when the confirmed window changes", ch == "target_changed")
    finally:
        detect.find_windows, detect.window_info = orig_fw, orig_wi
    # Live with Ask me before each paste (--step is an alias): confirm / skip / stop; pause never confirms
    evp, evs, evc, evk = threading.Event(), threading.Event(), threading.Event(), threading.Event()
    rs = relay.Relay(c2, "step", log, evp, evs, False, ev_confirm=evc, ev_skip=evk)
    check("--step is Live with Ask me before each paste", rs.mode == "live" and rs.ask is True)
    check("Live asks only when the switch is on", relay.Relay(c2, "live", log, threading.Event(), threading.Event(), False, ask=False).ask is False)
    rs.progress = dict(dest="b", dest_title="Target App", chars=12, preview="hello there")
    seen = {}
    def answer(ev, delay=0.4):
        time.sleep(delay); seen["aw"] = dict(rs.awaiting or {}); evp.set(); time.sleep(0.4); seen["still"] = rs.awaiting is not None; ev.set()
    threading.Thread(target=answer, args=(evc,), daemon=True).start()
    rs.confirm("paste", composer="Message")
    check("Step prompt shows target title and text preview", seen["aw"].get("title") == "Target App" and seen["aw"].get("preview") == "hello there")
    check("pause does not confirm a Step prompt", seen["still"] is True)
    threading.Thread(target=answer, args=(evk,), daemon=True).start()
    check("Skip at the paste prompt raises Skip", raises(lambda: rs.confirm("paste"), uia.Skip))
    threading.Thread(target=answer, args=(evs,), daemon=True).start()
    try:
        rs.confirm("send"); code = None
    except uia.Halt as e:
        code = e.code
    check("Stop at the prompt halts as stopped-by-you", code == "user_stop")
    # text checks
    rv = relay.Relay(c2, "live", log, threading.Event(), threading.Event(), False)
    FAKE_KEY = "api_" + "key = " + "abc" + "def123456"  # built at run time so secret scanners don't flag the fixture
    v = {x["code"]: x["ok"] for x in rv.verdicts("b", FAKE_KEY)}
    check("the secrets check flags a key", v.get("sensitive") is False)
    try:
        rv.check_text("a", "b", FAKE_KEY); hc = None
    except uia.Halt as e:
        hc = e
    check("check_text halts with an allow-once hash", hc is not None and hc.code == "sensitive" and hc.extra.get("hash"))
    rv2 = relay.Relay(c2, "live", log, threading.Event(), threading.Event(), False, allow_once={hc.extra["hash"]})
    check("allow once lets that exact text through", rv2.check_text("a", "b", FAKE_KEY)[0] == hc.extra["hash"])

# ---- Wait for me / Hand off to me / pause and Continue (no windows: look() and guard() are faked; nothing is clicked)
with tempfile.TemporaryDirectory() as tmp:
    c3 = copy.deepcopy(cfg); c3["paths"]["state"] = os.path.join(tmp, "state.json"); c3["paths"]["rounds"] = os.path.join(tmp, "rounds")
    c3["poll_interval_s"] = 0.05

    def fake_relay(wait_for_me=True, mode="live"):
        evp, evs, evc, evk = threading.Event(), threading.Event(), threading.Event(), threading.Event()
        r = relay.Relay(c3, mode, log, evp, evs, False, ev_confirm=evc, ev_skip=evk, wait_for_me=wait_for_me)
        r.look = lambda role: dict(name=role, state="busy", pix="n/a", stop=False, banner=None, sig="s", title="Target App")
        r.guard = lambda have=None: None
        return r, evp, evs, evc, evk

    def later(fn, delay=0.4):
        threading.Thread(target=lambda: (time.sleep(delay), fn()), daemon=True).start()

    r, evp, evs, evc, evk = fake_relay()
    seen = {}
    later(lambda: (seen.update(aw=dict(r.awaiting or {})), evp.set(), time.sleep(0.3), seen.update(still=r.awaiting is not None), evc.set()))
    res = r.hand_off("b", "step", "This profile hands off to you", "Click Approve")
    check("hand-off waits for Continue and says where", res == "continue" and seen["aw"].get("action") == "handoff" and seen["aw"].get("dest") == r.nm("b")
          and seen["aw"].get("note") == "Click Approve")
    check("pause does not end a hand-off", seen["still"] is True)
    later(evk.set)
    check("Skip ends a skippable hand-off", r.hand_off("b", "step", "x") == "skip")
    later(evk.set); later(evc.set, 0.8)
    check("Skip is ignored when the hand-off can't be skipped (after Enter)", r.hand_off("b", "step", "x", skippable=False) == "continue")
    later(evs.set)
    check("Stop during a hand-off stops the run", raises(lambda: r.hand_off("b", "step", "x"), uia.Halt))
    # a timeout pauses (hand-off) instead of halting when Wait for me is on
    r, evp, evs, evc, evk = fake_relay(True)
    later(lambda: seen.update(t=dict(r.awaiting or {})) or evk.set(), 0.6)
    out = r.wait_state("b", "done", 0.2, 1)
    check("Wait for me: a timeout waits for you, then Skip goes on", out["state"] == "busy" and seen["t"].get("kind") == "timeout")
    r2, *_ = fake_relay(False)
    try:
        r2.wait_state("b", "done", 0.2, 1); tc_ = None
    except uia.Halt as e:
        tc_ = e.code
    check("Wait for me off: a timeout halts as before", tc_ == "timeout")
    r3, *_ = fake_relay(True, "dry-run")
    try:
        r3.wait_state("b", "done", 0.2, 1); tc3 = None
    except uia.Halt as e:
        tc3 = e.code
    check("Dry-run never hands off (it halts on timeout)", tc3 == "timeout")
    # pause (F8) then Continue (the confirm key / run bar)
    r, evp, evs, evc, evk = fake_relay()
    evp.set(); later(evc.set, 0.5); t0 = time.time(); r.checkpoint()
    check("paused: CPR waits until Continue", time.time() - t0 >= 0.4 and r.paused is False)
    evp.set(); later(evp.set, 0.4); r.checkpoint()
    check("paused: the pause key resumes too", r.paused is False)
    check("profiles have Wait for me on by default", profiles.normalize({"name": "x"})["wait_for_me"] is True)
    check("hand-off step defaults to never", profiles.normalize({"name": "x"})["b"]["hand_off"]["when"] == "never")
    check("an unknown hand-off point is rejected", bool(mutated(lambda p: p["b"]["hand_off"].update(when="sometimes"))))

# ---- images and detection without OpenCV / NumPy
import pngio  # noqa: E402
px_ = bytes([(x * 7 + y * 3) & 255 for y in range(9) for x in range(13) for _ in range(4)])
w_, h_, back = pngio.read(pngio.encode(13, 9, px_, "RGBA"))
check("PNG round trip (RGBA)", (w_, h_) == (13, 9) and back == px_)
w_, h_, rgb = pngio.read(os.path.join(ROOT, "refs", "source_idle_button.png")) if os.path.exists(os.path.join(ROOT, "refs", "source_idle_button.png")) else (0, 0, b"")
check("reads the shipped button reference", w_ > 0 and len(rgb) == w_ * h_ * 4)
lw, lh, lr = pngio.read(os.path.join(ROOT, "assets", "logo_mono.png"))
check("mono logo loads with transparency", lw == lh and lr[3] == 0)

# ---- icons: every size in the .ico, only palette colours (black / white / transparent), small logos exist
import struct  # noqa: E402
ico = open(os.path.join(ROOT, "assets", "relay_icon.ico"), "rb").read()
_, kind, count = struct.unpack("<HHH", ico[:6]); ico_ok, ico_sizes = kind == 1, []
for k in range(count):
    bw, bh, _c, _r, _p, _b, size, off = struct.unpack("<BBBBHHII", ico[6 + 16 * k:22 + 16 * k])
    ico_sizes.append(bw or 256)
    frame = ico[off:off + size]
    if frame[:8] == b"\x89PNG\r\n\x1a\n":
        fw, fh, fpx = pngio.read(frame)
        cols = {fpx[i:i + 4] for i in range(0, len(fpx), 4)}
        ico_ok &= fw == (bw or 256) and all(c[3] == 0 or c[:3] in (b"\x00\x00\x00", b"\xff\xff\xff") for c in cols)
    else:
        ico_ok = False                      # make_icons.py writes PNG frames; a BMP frame means an old icon
check("exe icon has 16, 20, 24, 32, 40, 48, 64 and 256 px", sorted(ico_sizes) == [16, 20, 24, 32, 40, 48, 64, 256])
check("every icon size is only black, white and transparent (reads in 1-bit)", ico_ok)
small_ok = True
for n in (16, 20, 24, 32, 40, 48, 64):
    f = os.path.join(ROOT, "assets", f"logo_small_{n}.png")
    if not os.path.exists(f): small_ok = False; continue
    sw, sh, spx = pngio.read(f)
    small_ok &= (sw, sh) == (n, n) and all(spx[i + 3] in (0, 255) for i in range(0, len(spx), 4))
check("small logo masks exist for 16-64 px, crisp (no grey edges)", small_ok)
check("old themed logo assets are gone", not any(os.path.exists(os.path.join(ROOT, "assets", f)) for f in ("logo_dark.png", "logo_light.png", "relay_logo_header.png")))
im = detect.Img.from_png(pngio.encode(4, 3, bytes([10, 20, 30, 255] * 12), "RGBA"))
check("Img keeps BGRA order and crops", im.shape[:2] == (3, 4) and im.px(1, 1)[:3] == (30, 20, 10) and im.crop(1, 1, 3, 3).shape[:2] == (2, 2))

# ---- palette: six colours, apart in grey, readable pairs (also with the Windows high contrast colours)
import theme  # noqa: E402
check("in-app logos: the small design up to 48 px, the full logo above", theme.logo_file(24).endswith("logo_small_24.png") and theme.logo_file(44).endswith("logo_small_48.png") and theme.logo_file(64).endswith("logo_mono.png"))
pal = theme.PALETTE
check("palette has at most 6 colours", len(pal) <= 6)
greys = sorted(theme.grey(v) for v in pal.values())
check("palette greys are at least 40 apart (readable on a monochrome display)", all(b - a >= 40 for a, b in zip(greys, greys[1:])))
check("documented grey values match the colours", all(theme.TOKENS["palette"][k]["grey"] == theme.grey(v) for k, v in pal.items()))
check("every role uses a palette colour", all(v.upper() in {p.upper() for p in pal.values()} for v in theme.C.values()))
check("the UI paints at most 6 colours", len(theme.colours_in_use()) <= 6)
def bad_pairs():
    return [(f, b, round(theme.contrast(theme.C[f], theme.C[b]), 2)) for f, b, mn in theme.TOKENS["pairs"] if theme.contrast(theme.C[f], theme.C[b]) < mn]
check("every text pair is at least 4.5:1 and every control edge 3:1", not bad_pairs())
theme.STATE["sim_hc"] = "sim"; theme.refresh_colours()
check("high contrast on: CPR uses the Windows colours", theme.STATE["hc"] and theme.C["bg"] == theme._SIM["COLOR_WINDOW"] and theme.C["text"] == theme._SIM["COLOR_WINDOWTEXT"])
check("high contrast on: the pairs still pass", not bad_pairs())
check("high contrast on: none of CPR's own accent colours", not ({theme.C[k].upper() for k in ("accent", "danger")} & {pal["yellow"].upper(), pal["red"].upper()}))
theme.STATE["sim_hc"] = "0"; theme.refresh_colours()
hexes = {f: re.findall(r"#[0-9A-Fa-f]{6}\b", open(os.path.join(ROOT, f), encoding="utf-8").read()) for f in ("gui.py", "dialogs.py", "hud.py", "picker.py")}
check("no hard-coded colours in gui.py, dialogs.py, hud.py or picker.py (palette only)", not any(hexes.values()))
src_all = "".join(open(os.path.join(ROOT, f), encoding="utf-8").read() for f in ("gui.py", "dialogs.py", "hud.py", "picker.py", "theme.py", "detect.py"))
check("no Qt, OpenCV, NumPy or Pillow in the app", not re.search(r"^\s*(from|import)\s+(PySide6|cv2|numpy|PIL)\b", src_all, re.M))

# ---- Pick with mouse: an exact window, never a match-everything pattern
import picker  # noqa: E402
hit = dict(hwnd=7, title="Report (draft) - Example Editor", exe=r"C:\Apps\Editor\editor.exe", rect=(0, 0, 800, 600))
sp = picker.spec_for(hit)
check("a picked window gives an exact title and the program", sp["title_regex"] == ["^" + re.escape(hit["title"]) + "$"] and sp["require_exe_contains"] == "editor.exe")
check("the exact title matches only that title", re.search(sp["title_regex"][0], hit["title"]) and not re.search(sp["title_regex"][0], hit["title"] + " 2"))
check("a picked window is never a wildcard", not guards.is_wildcard(sp["title_regex"][0]))
check("match check: 1 window", picker.match_text(sp, [hit])[1] == "success" and "1" in picker.match_text(sp, [hit])[0])
check("match check: several windows is a warning", picker.match_text(sp, [hit, dict(hit, hwnd=8)])[1] == "caution")
check("match check: a wildcard is refused", picker.match_text({"title_regex": [".*"], "require_exe_contains": ""}, [hit])[1] == "critical")
check("window_at returns nothing off Windows or on an empty desktop", sys.platform == "win32" or detect.window_at(1, 1) is None)

# ---- Help: local docs first, online guide otherwise
import dialogs  # noqa: E402
with tempfile.TemporaryDirectory() as h2:
    t_, local = dialogs.help_target(h2, "USER_GUIDE.md")
    check("Help falls back to the online guide when docs\\ is missing", not local and t_.startswith("https://github.com/") and t_.endswith("docs/USER_GUIDE.md") and "/blob/main/" in t_)
    os.makedirs(os.path.join(h2, "docs")); open(os.path.join(h2, "docs", "USER_GUIDE.md"), "w").close()
    t_, local = dialogs.help_target(h2, "USER_GUIDE.md")
    check("Help opens the local guide when it exists", local and t_ == os.path.join(h2, "docs", "USER_GUIDE.md"))
    check("the guides folder falls back online too", dialogs.help_target(os.path.join(h2, "nope"), "")[0].endswith("/tree/main/docs"))

# ---- GUI (tkinter): keyboard reachable, run bar never takes focus, Stop is the biggest, 640 x 480 works
import argparse, shutil  # noqa: E402
import tkinter as tk_  # noqa: E402
import gui  # noqa: E402
try:
    root = gui.make_root(argparse.Namespace(config=os.path.join(ROOT, "config.json")))
except tk_.TclError as e:                     # no display (a headless Linux box): the Windows CI runner has one
    root = None; print("SKIP GUI checks: " + str(e))
if root is not None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        shutil.copy(os.path.join(ROOT, "config.json"), home)
        shutil.copytree(os.path.join(ROOT, "profiles"), os.path.join(home, "profiles"), ignore=shutil.ignore_patterns("my_*.json"))
        cj = json.load(open(os.path.join(home, "config.json"))); cj["paths"] = {k: os.path.join(home, v) for k, v in cj["paths"].items() if k != "_note"}
        cj.setdefault("ui", {})["first_run_done"] = True; json.dump(cj, open(os.path.join(home, "config.json"), "w"))
        args = argparse.Namespace(config=os.path.join(home, "config.json"), profile=profiles.DEFAULT_ID, profile_explicit=True, start_at="a",
                                  max_rounds=None, autostart=False, seconds=0, screenshot=None, ask=False)
        w = gui.Window(root, args, "dry-run", home); root.deiconify(); root.update()
        allw = list(theme.walk(root))
        btns = [b for b in allw if isinstance(b, theme.Button) and b.winfo_toplevel() is root]
        check("every enabled main window button takes keyboard focus", btns and all(str(b.cget("takefocus")) == "1" for b in btns if b.enabled))
        check("every button has a name (text or accessible name)", all((b.text() or getattr(b, "a11y", "")).strip() for b in btns))
        check("window title has the product name", root.title().startswith("CPR"))
        check("minimum size is 640 x 480", tuple(root.minsize()) == (640, 480))
        hb = [b for b in theme.walk(w.hud) if isinstance(b, theme.Button)]
        check("run bar buttons never take focus", hb and all(str(b.cget("takefocus")) == "0" for b in hb))
        w.hud.running(); w.hud.set_run("live", "Round 1 / 3", "Waiting", False, True); w.hud.show(); root.update()
        check("run bar is always on top and has no title bar", bool(int(w.hud.attributes("-topmost"))) and bool(w.hud.overrideredirect()))
        sizes = {b: b.winfo_reqwidth() * b.winfo_reqheight() for b in (w.hud.b_pause, w.hud.b_stop, w.hud.b_show)}
        check("Stop is the largest run bar button", max(sizes, key=sizes.get) is w.hud.b_stop)
        w.hud.set_prompt(dict(action="handoff", kind="step", dest="Target window", title="Example", why="x", note="", skippable=True), "F7")
        check("run bar hand-off: 'Waiting for you: do the action in <window>, then press Continue (F7)'",
              w.hud.l_what.cget("text") == "Waiting for you: do the action in Target window, then press Continue (F7)" and "Continue" in w.hud.b_confirm.text()
              and w.hud.b_skip.winfo_manager())
        w.hud.set_prompt(None, "F7", True, "F8"); check("run bar paused: Continue, no Skip", "Continue" in w.hud.b_confirm.text() and not w.hud.b_skip.winfo_manager())
        w.hud.set_prompt(None); w.hud.hide()
        check("Start says what it starts", "Dry-run" in w.b_start.text())
        w.set_mode("live"); check("Live is the primary Start (red is for Stop only)", w.b_start.kind == "primary" and "Live" in w.b_start.text())
        w.ask_changed(True); check("Ask me before each paste changes Start and is saved", "ask" in w.b_start.text()
                                  and json.load(open(args.config, encoding="utf-8"))["run"]["ask_before_paste"] is True)
        w.t_ask.set(False); w.ask_changed(False)
        check("Wait for me switch is in the main view", isinstance(w.t_wait, theme.Toggle) and w.t_wait.get() is True)
        check("Pick with mouse and Choose from list are next to each window", all(hasattr(p_, "b_mouse") and hasattr(p_, "b_list") for p_ in (w.p_a, w.p_b)))
        w.fields["poll"].set_value(3.0); root.update()
        check("an edited setting is marked unsaved", w._dirty and "\u25cf" in w.tabs.tab(1, "text"))
        check("unsaved settings apply to the next Start", w.build_run_cfg()["poll_interval_s"] == 3.0)
        w.flash("x", "critical"); e_ = w.ic_status.cget("text"); w.flash("x", "success"); o_ = w.ic_status.cget("text")
        check("the status line has a symbol that follows the status (not colour alone)", (e_, o_) == ("\u2717", "\u2713"))
        root.geometry("640x480"); root.update()
        vis = all(b.winfo_ismapped() and b.winfo_rooty() + b.winfo_height() <= root.winfo_rooty() + root.winfo_height() + 1 for b in (w.b_start, w.b_stop))
        check("Start and Stop stay visible at 640 x 480", vis)
        tc = dialogs.TargetCheck(root, args.config, home, w.profile, "live", 3, (True, ""), w.build_run_cfg(), ask=False); root.update()
        check("Target check names the Live start and starts disabled until the windows are checked", tc.ok.text() == "Start Live" and tc.ok.enabled is False)
        tc.reject()
        w.hk.unregister_all(); w.hud.destroy(); root.destroy()
        for h in list(logging.getLogger("relay").handlers):  # release relay.log so the temp folder can be removed on Windows
            h.close(); logging.getLogger("relay").removeHandler(h)

print("ALL PASS" if not failures else f"{len(failures)} FAILED")
sys.exit(1 if failures else 0)
