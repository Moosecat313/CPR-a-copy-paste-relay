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
check("version.py matches the first numbered CHANGELOG heading (a -dev build counts as its coming version)", _cl and _cl.group(1) == _v.__version__.split("-")[0])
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
# --- config fallback: running the exe alone must not crash on a missing config.json (0.10.1)
import config_fallback  # noqa: E402
with tempfile.TemporaryDirectory() as td:
    bundle = os.path.join(td, "bundle"); os.makedirs(bundle)
    with open(os.path.join(bundle, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"poll_interval_s": 2.0}, f)
    target = os.path.join(td, "app", "config.json")
    check("a missing config.json is copied from the built-in default", config_fallback.ensure_config(target, bundle) is True
          and json.load(open(target, encoding="utf-8")) == {"poll_interval_s": 2.0})
    with open(target, "w", encoding="utf-8") as f:
        json.dump({"poll_interval_s": 9.0}, f)
    check("an existing config.json is never overwritten", config_fallback.ensure_config(target, bundle) is False
          and json.load(open(target, encoding="utf-8")) == {"poll_interval_s": 9.0})
    nobundle = os.path.join(td, "empty"); os.makedirs(nobundle)
    try:
        config_fallback.ensure_config(os.path.join(td, "x", "config.json"), nobundle)
        msg_ok = False
    except FileNotFoundError as e:
        msg_ok = "release zip" in str(e)
    check("with no config and no built-in default, the error says what to do", msg_ok)

# --- 0.10.1: administrator windows, Preview report, start hotkey default
import connection, detect, hotkeys  # noqa: E402
own = detect.is_elevated()
check("is_elevated() answers True or False for CPR itself (not None)", own in (True, False))
_ok_a = {"found": True, "n": 1, "composer": "Message", "elevated": False, "self_elevated": own}
_adm = {"found": True, "n": 1, "composer": "Message", "elevated": True, "self_elevated": False}
ok_p, probs_p = connection.preview_ok({"a": _ok_a, "b": dict(_ok_a)}, "a_to_b")
check("the preview passes when no window is run as administrator", ok_p and not probs_p)
ok_p, probs_p = connection.preview_ok({"a": _ok_a, "b": _adm}, "a_to_b")
check("an administrator window blocks Live with a clear reason",
      not ok_p and any(p.startswith("B: runs as administrator") and "can't read or control it" in p for p in probs_p))
ok_p, _ = connection.preview_ok({"a": _ok_a, "b": dict(_adm, self_elevated=True)}, "a_to_b")
check("when CPR itself runs as administrator, the same window is allowed", ok_p)
rep = connection.preview_report("\u2713 Preview worked. Nothing was sent.", None, "From\nfrom body", "Into\ninto body",
                                "App A \u2014 title\nWould take 5 characters (text hidden by your privacy setting)", "0.10.1", "2026-12-17 10:00")
check("the saved report keeps the headline, both blocks and the header",
      rep.startswith("Copy-Paste Relay 0.10.1 preview report") and "Preview worked" in rep and "From\nfrom body" in rep and "Into\ninto body" in rep and rep.endswith("\n"))
check("the saved report keeps hidden text hidden", "hidden by your privacy setting" in rep and "Would take 5 characters" in rep)
check("the start hotkey is on by default (Ctrl+Alt+F9)", hotkeys.keys_from_cfg({})["start"] == "Ctrl+Alt+F9")
check("the shipped start hotkey parses", hotkeys.parse(json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["hotkeys"]["start"]) is not None)
check("an empty start hotkey still means off", hotkeys.keys_from_cfg({"hotkeys": {"start": ""}})["start"] == "")

import relay  # noqa: E402
cfg = relay.load_cfg(os.path.join(ROOT, "config.json"), profile=copy.deepcopy(shipped))
check("config.json + profile compile", cfg["two_way"] is True and set(cfg["ep"]) == {"a", "b"})
check("dry-run safety defaults", cfg["safety"]["max_rounds"] >= 1 and cfg["safety"]["max_chars"] > 0)
import hotkeys  # noqa: E402
keys = hotkeys.keys_from_cfg(cfg)
check("hotkeys: stop F9, pause F8, confirm F7, start Ctrl+Alt+F9", keys == {"stop": "F9", "pause": "F8", "confirm": "F7", "start": "Ctrl+Alt+F9"})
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

# ---- palette (0.10 tokens): named slots, roles that point at them, readable pairs (also with the system high contrast colours)
import theme  # noqa: E402
check("in-app logos: the small design up to 48 px, the full logo above", theme.logo_file(24).endswith("logo_small_24.png") and theme.logo_file(44).endswith("logo_small_48.png") and theme.logo_file(64).endswith("logo_mono.png"))
pal = theme.PALETTE
check("palette has the 0.10 slots and nothing else", set(pal) == {"bg", "surface", "raised", "hair", "border", "text", "muted", "gold", "goldTint", "ok", "danger", "dangerTint"})
check("Stop red and the gold accent are unchanged", pal["danger"].upper() == "#FF5555" and pal["gold"].upper() == "#FFD60A")
check("every role uses a palette colour", all(v.upper() in {p.upper() for p in pal.values()} for v in theme.C.values()))
check("the UI paints only palette colours", set(theme.colours_in_use()) <= {p.upper() for p in pal.values()})
check("no red-on-hover pair (small red text never sits on the raised grey)", not any(f in ("danger", "critical") and b in ("hover", "raised") for f, b, _ in theme.TOKENS["pairs"]))
def bad_pairs():
    return [(f, b, round(theme.contrast(theme.C[f], theme.C[b]), 2)) for f, b, mn in theme.TOKENS["pairs"] if theme.contrast(theme.C[f], theme.C[b]) < mn]
check("every text pair is at least 4.5:1 and every control edge 3:1", not bad_pairs())
theme.STATE["sim_hc"] = "sim"; theme.refresh_colours()
check("high contrast on: CPR uses the Windows colours", theme.STATE["hc"] and theme.C["bg"] == theme._SIM["COLOR_WINDOW"] and theme.C["text"] == theme._SIM["COLOR_WINDOWTEXT"])
check("high contrast on: the pairs still pass", not bad_pairs())
check("high contrast on: none of CPR's own accent colours", not ({theme.C[k].upper() for k in ("accent", "danger")} & {pal["gold"].upper(), pal["danger"].upper()}))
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
check("match check: a missing window has a short, neutral label", picker.match_text(sp, []) == ("\u25cb No open match", "muted"))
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

# ---- 0.9 detection and automation hardening (synthetic pictures, CPR's own clipboard writes; no other app is touched)
import detect as _d  # noqa: E402
def _scene(k, w=400, h=200):
    """A light window picture with the round blue send button at display scale k (radius 12 px at 100 %)."""
    buf = bytearray([240, 240, 240, 255] * (w * h)); r = 12 * k; cx, cy = int(w * 0.85), int(h - r - 3)
    for y in range(h):
        for x in range(w):
            dx, dy = x - cx, y - cy; i = (y * w + x) * 4
            if dx * dx + dy * dy <= r * r: buf[i:i + 3] = bytes([235, 130, 20])
            if abs(dx) <= max(1, k) and -0.5 * r <= dy <= 0.5 * r or (abs(dy + 0.5 * r) <= max(1, k) and abs(dx) <= 0.35 * r): buf[i:i + 3] = b"\xff\xff\xff"
    return _d.Img(w, h, bytes(buf)), (cx, cy)
_bc = json.load(open(os.path.join(ROOT, "config.json")))["button"]
im1, c1 = _scene(1); im3, c3 = _scene(3, 700, 600)
b1, b3 = _d.find_button(im1, _bc), _d.find_button(im3, _bc)
check("the send button is found at 100 %", b1 is not None and abs(b1["cx"] - c1[0]) <= 2 and abs(b1["cy"] - c1[1]) <= 2)
check("at 300 % the 100 % size limits alone miss it; with the window's display scale it is found", b3 is None and _d.find_button(im3, _bc, 3.0) is not None)
check("the display scale only widens the size limits (what was found at 100 % is still found)", _d.find_button(im1, _bc, 1.5) is not None and _d.find_button(im1, _bc, 0.8) is not None)
with tempfile.TemporaryDirectory() as _t:
    rp = os.path.join(_t, "idle.png"); im1.crop(c1[0] - 20, c1[1] - 20, c1[0] + 20, c1[1] + 20).to_png(rp)
    im15, c15 = _scene(1.5, 500, 300); b15 = _d.find_button(im15, _bc, 1.5)
    plain = _d.match_ref(im15, rp, (b15["cx"], b15["cy"]))
    scaled = _d.match_ref(im15, rp, (b15["cx"], b15["cy"]), r_now=b15["r"], bcfg=_bc)
    print("ref score at 150 %: plain", plain, "rescaled", scaled)
    check("a reference taken at 100 % still matches at 150 % (resized to the button found now)", scaled is not None and scaled >= 0.8 and scaled > plain)
    check("the reference is read once and cached until the file changes", rp in _d._REFS)
    check("same picture, same scale: the reference still matches exactly", _d.match_ref(im1, rp, c1, r_now=b1["r"], bcfg=_bc) >= 0.99)
st, inf = _d.composer_state(_d.Img(0, 0, b""), {}, json.load(open(os.path.join(ROOT, "config.json"))))
check("a window that could not be captured reads as unknown, with the reason (never as idle or busy)", st == "unknown" and "captured" in inf["reason"])
check("Img.resize keeps the corners", _d.Img(2, 2, bytes([1, 0, 0, 0, 2, 0, 0, 0, 3, 0, 0, 0, 4, 0, 0, 0])).resize(4, 4).px(3, 3) == (4, 0, 0))
check("same-text check ignores line endings and extra spaces", relay.text_digest("Hello  world\r\nok ") == relay.text_digest("Hello world\nok"))
check("same-text check still tells different texts apart", relay.text_digest("Hello world") != relay.text_digest("Hello world!"))
with tempfile.TemporaryDirectory() as _t:
    sp = os.path.join(_t, "state.json"); relay.save_state(sp, {"p:b": "abc"})
    ok1 = relay.load_state(sp) == {"p:b": "abc"} and not os.path.exists(sp + ".tmp")
    open(sp, "w").write('{"p:b": "ab'); ok2 = relay.load_state(sp) == {}
    check("last-sent state is written whole (temp file + rename) and a cut-off file starts empty instead of crashing", ok1 and ok2 and relay.load_state(os.path.join(_t, "none.json")) == {})
if sys.platform == "win32":
    _snap0 = uia.clip_snapshot()
    try:
        uia.clip_set("CPR smoke: before", private=True); snap = uia.clip_snapshot()
        uia.clip_set("CPR smoke: relayed", private=True); uia.clip_restore(snap)
        r1 = uia.clip_get() == "CPR smoke: before"
        snap = uia.clip_snapshot(); uia.clip_set("CPR smoke: relayed", private=True)
        uia._u32.OpenClipboard(None); uia._u32.EmptyClipboard(); uia._set_data(uia.CF_UNICODETEXT, "CPR smoke: you copied this"); uia._u32.CloseClipboard()
        uia.clip_restore(snap); r2 = uia.clip_get() == "CPR smoke: you copied this"
        snap = uia.clip_snapshot(); uia.clip_restore(snap); r3 = uia.clip_get() == "CPR smoke: you copied this"
        check("clipboard: CPR puts back what you had before", r1)
        check("clipboard: something you copied while CPR worked is never overwritten by the restore", r2)
        check("clipboard: nothing to restore when CPR never wrote it", r3)
    finally:
        if _snap0 and _snap0.get("text") is not None:   # leave the clipboard as the test found it
            uia.clip_set(_snap0["text"], private=True)

# ---- GUI (tkinter): keyboard reachable, run bar never takes focus, Stop is the biggest, 640 x 480 works
import argparse, shutil  # noqa: E402
import tkinter as tk_  # noqa: E402

# ---- connection controller (0.8): expected outcomes are written in each check's words before it runs
import connection, icons  # noqa: E402
from types import SimpleNamespace as _NS  # noqa: E402
P = connection.primary
check("with neither end connected, the button names the first window", P("none", "none", "none", "dry-run", False)[:2] == ("pick_a", "Pick App A"))
check("next step with only A is Select App B", P("none", "ready", "none", "dry-run", False)[0] == "pick_b")
check("while reading the windows the next step is disabled", P("discovering", "discovering", "ready", "dry-run", False)[3] is False)
check("a window that isn't open asks to Look again", P("missing", "missing", "ready", "dry-run", False)[0] == "recheck")
check("an unresolved choice blocks Start (no guessing)", P("unresolved", "unresolved", "ready", "live", True)[0] == "resolve" and P("unresolved", "unresolved", "ready", "live", True)[3] is False)
check("ready and Dry-run: the next step says Preview (Dry-run)", P("ready", "ready", "ready", "dry-run", True)[1] == "Preview (Dry-run)")
check("after a preview the next step says Start Live and names Ask", "Live" in P("previewed", "ready", "ready", "dry-run", True)[1] and "ask" in P("previewed", "ready", "ready", "dry-run", True)[1])
check("Live is explicit after Preview, and Home never skips Preview", all("Live" in P("previewed", "ready", "ready", "live", a)[1] and P("ready", "ready", "ready", "live", a)[0] == "preview" for a in (True, False)))
S = connection.side_status
check("side: nothing chosen", S(False, None) == "none")
check("side: chosen but its window is closed -> missing", S(True, {"has_box": True}, hits=[]) == "missing")
check("side: two windows match -> multi (asks which)", S(True, {"has_box": True}, hits=[{}, {}]) == "multi")
check("side: destination with two possible boxes -> unresolved", S(True, {"has_box": True, "choice": {"kind": "composer"}}, [{}], "a_to_b", "b") == "unresolved")
check("side: a source doesn't need a message box (one-way)", S(True, {"has_box": False}, [{}], "a_to_b", "a") == "ready")
check("side: destination without a message box -> unresolved", S(True, {"has_box": False}, [{}], "a_to_b", "b") == "unresolved")
check("side: B to A makes A the destination", connection.needs("a", "b_to_a") == {"send"} and connection.needs("b", "b_to_a") == {"read"})
check("overall: a problem on either side wins over a preview", connection.overall("ready", "missing", previewed=True) == "missing")
check("overall: an incomplete preview is not a success", connection.overall("ready", "ready", previewed=True, preview_ok=False) == "preview_failed")
pd = connection.Pending(); g1 = pd.start("a", 11); g2 = pd.start("a", 22)
check("stale discovery: a result for an earlier window is dropped", not pd.current("a", g1, 11) and pd.current("a", g2, 22))
pd.cancel("a"); check("cancelled discovery: no result is applied", not pd.current("a", g2, 22))
ok_, pr_ = connection.preview_ok({"a": {"found": True, "n": 1, "composer": True}, "b": {"found": True, "n": 1, "composer": False}}, "a_to_b")
check("preview without the destination's message box lists it as unresolved", not ok_ and any("no chat box" in x for x in pr_))
ok_, pr_ = connection.preview_ok({"a": {"found": True, "n": 1}, "b": {"found": True, "n": 2, "composer": True}}, "a_to_b")
check("preview with two matching destination windows is unresolved", not ok_ and any("2 windows" in x for x in pr_))


class _R:
    def __init__(self, l, t, r, b): self.left, self.top, self.right, self.bottom = l, t, r, b


def _it(i, ct, nm, y): return _NS(idx=i, ctype=ct, name=nm, rect=_R(0, y, 400, y + 30), value="", offscreen=False)


try:
    items2 = [_it(0, "Text", "Here is an example reply that is long enough to be read.", 10), _it(1, "Edit", "Message", 400), _it(2, "Edit", "Search", 20)]
    d2 = connection.discover(0, items=items2)
    check("discovery: two differently named boxes -> asks which (no guess)", d2["choice"] == {"kind": "composer", "options": ["Message", "Search"]})
    items3 = [_it(0, "Edit", "", 300), _it(1, "Edit", "", 400)]
    d3 = connection.discover(0, items=items3)
    check("discovery: two boxes that look the same -> asks to confirm the bottom one", (d3["choice"] or {}).get("kind") == "composer_same")
    d4 = connection.discover(0, items=[_it(0, "Text", "Only text here, no box at all in this window.", 10)])
    check("discovery: no message box is reported, never faked", not d4["has_box"] and d4["choice"] is None and any(i == "cross" for i, _ in d4["notes"]))
    d5 = connection.discover(0, items=[_it(0, "Edit", "Prompt", 400)])
    check("discovery: one box -> found, by name", d5["ep"]["composer"]["edit_name"] == "Prompt" and d5["choice"] is None and d5["has_box"])
    check("a side CPR only pastes into is judged busy by its Stop button (one look), a side it reads from by stable text",
          connection.discover(0, items=items2, reads=False)["ep"]["busy"]["method"] == "pixel" and d5["ep"]["busy"]["method"] == "text_stable")
    d6 = connection.discover(0, old_ep={"composer": {"edit_name": "Gone"}, "copy": {"mode": "last_text"}, "busy": {"method": "text_stable"}}, same_app=True, items=items2)
    check("rediscovery keeps saved settings and reports a missing saved box", d6["ep"]["composer"]["edit_name"] == "Gone" and not d6["has_box"])
except Exception as e:
    check(f"discovery runs on fake windows ({e!r})", False)
fp0 = profiles.normalize({"name": "x", "direction": "one_way", "a": {"name": "A1", "window": {"title_regex": ["^a$"]}}, "b": {"name": "B1", "window": {"title_regex": ["^b$"]}},
                          "a_to_b": {"must_match": "AB"}, "b_to_a": {"must_match": "BA"}})
fpb = profiles.set_flow(copy.deepcopy(fp0), "b_to_a")
check("direction is part of what a test run is valid for", profiles.fingerprint(fp0) != profiles.fingerprint(fpb))
sw = profiles.swapped(fpb)
check("B to A runs with the endpoints traded (engine source = App B) and its own check", sw["a"]["name"] == "B1" and sw["b"]["name"] == "A1" and sw["a_to_b"]["must_match"] == "BA")
check("swapping back gives the saved profile", profiles.unswapped(sw)["a"]["name"] == "A1" and "_swapped" not in profiles.unswapped(sw))
check("the swapped view has the same fingerprint (tested status follows the connection)", profiles.fingerprint(sw) == profiles.fingerprint(fpb))
check("compile_cfg runs B to A swapped (CLI too)", profiles.compile_cfg({}, fpb, strict=False)["ep"]["a"]["name"] == "B1")
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as h2:
    profiles.save(h2, dict(sw, id="t1")); back = json.load(open(profiles.path_for(h2, "t1"), encoding="utf-8"))
    check("a swapped profile is never saved swapped", back["a"]["name"] == "A1" and "_swapped" not in back)
    profiles.mark_used(h2, "t1", "dry-run"); row = [r for r in connection.saved_list(h2) if r["id"] == "t1"][0]
    check("saved list shows name, apps, direction, last use and tested status", row["apps"] == "A1 / B1" and row["flow"] == "b_to_a" and "dry-run" in row["last"] and row["tested"] == "Not tested")
check("disabled Preview guidance names the window or explains the wait",
      connection.action_hint("resolve", "ready", "multi") == "Several windows match App B. Pick one on its card."
      and "App A" in connection.action_hint("resolve", "unresolved", "ready")
      and "App B" in connection.action_hint("resolve", "ready", "failed")
      and "looking at the windows" in connection.action_hint("wait", "discovering", "ready")
      and not connection.action_hint("preview", "ready", "ready"))
check("Dry-run outcome comes first without implying anything was sent",
      connection.preview_headline(True, 0) == "Connection checks passed (Dry-run: nothing sent)"
      and connection.preview_headline(False, 1) == "1 item to resolve (Dry-run: nothing sent)"
      and connection.preview_headline(False, 2) == "2 items to resolve (Dry-run: nothing sent)")
check("suggested names say the direction", connection.suggest_name("Notes", "Chat", "b_to_a") == "Chat to Notes")
check("every icon has one meaning and draws something", set(icons.NAMES) == set(icons.MEANING) and len(set(icons.MEANING.values())) == len(icons.MEANING)
      and all(max(icons.mask(n, 16)) > 200 for n in icons.NAMES))
check("icons stay distinct in 1-bit (no two identical at 16 px)", len({bytes(1 if v > 127 else 0 for v in icons.mask(n, 16)) for n in icons.NAMES}) == len(icons.NAMES))
check("the outline icons are embedded masks (no SVG library at run time)", "stop" in icons.icon_masks.MASKS and not re.search(r"^\s*(import|from)\s+cairosvg", open(os.path.join(ROOT, "icons.py"), encoding="utf-8").read(), re.M))
# P3-6: no well-known product names in hard-coded UI strings (the user's own window titles are their data, not CPR's)
_brands = r"\b(ChatGPT|OpenAI|Claude|Anthropic|Gemini|Copilot|Microsoft|Google|Notepad|Word|Excel|Outlook|Slack|Discord|Teams|Chrome|Edge|Firefox|Safari|Grok|Perplexity|Lucide|Windows 1[01])\b"
_ui = {f: [m for m in re.findall(r'"([^"\n]{3,})"', open(os.path.join(ROOT, f), encoding="utf-8").read()) if re.search(_brands, m)] for f in ("gui.py", "dialogs.py", "hud.py", "picker.py", "connection.py", "messages.py")}
check("no well-known product names in UI strings", not any(_ui.values()))
[print("  BRAND", f, x) for f, xs in _ui.items() for x in xs]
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
        check("run bar has no title bar and is not on top while CPR works (stays behind your apps)", bool(w.hud.overrideredirect()) and not theme.is_topmost(w.hud))
        sizes = {b: b.winfo_reqwidth() * b.winfo_reqheight() for b in (w.hud.b_pause, w.hud.b_stop, w.hud.b_show)}
        check("Stop is the largest run bar button", max(sizes, key=sizes.get) is w.hud.b_stop)
        w.hud.set_prompt(dict(action="handoff", kind="step", dest="Target window", title="Example", why="x", note="", skippable=True), "F7")
        check("run bar hand-off: 'Waiting for you: do the action in <window>, then press Continue (F7)'",
              w.hud.l_what.cget("text") == "Waiting for you: do the action in Target window, then press Continue (F7)" and "Continue" in w.hud.b_confirm.text()
              and w.hud.b_skip.winfo_manager())
        root.update()
        check("a prompt that needs you brings the run bar on top, fully opaque", theme.is_topmost(w.hud) and w.hud.urgent and theme.alpha_of(w.hud) == 100)
        w.hud.set_prompt(None, "F7", True, "F8"); check("run bar paused: Continue, no Skip", "Continue" in w.hud.b_confirm.text() and not w.hud.b_skip.winfo_manager())
        root.update(); check("the paused prompt is not kept on top", not theme.is_topmost(w.hud))
        w.hud.set_prompt(dict(action="paste", dest="Target window", title="Example", chars=10, composer="Message", preview="x"), "F7")
        root.update(); check("ask before paste brings the run bar on top", theme.is_topmost(w.hud))
        w.hud.set_prompt(None); root.update()
        check("answered: the run bar goes back behind, not on top", not theme.is_topmost(w.hud) and not w.hud.urgent)
        w.hud.set_on_top(True); root.update(); check("Keep the run bar on top keeps it on top", theme.is_topmost(w.hud))
        w.hud.set_on_top(False); w.hud.hide()
        # The slider must be visible on Settings to receive keyboard events.
        w.show_page(1); root.update(); w.settings_scroll.see(w.s_opacity); root.update()
        sl = w.s_opacity
        check("opacity slider in Settings is focusable and named", isinstance(sl, theme.Slider) and str(sl.cget("takefocus")) == "1"
              and sl.a11y == "Window opacity" and sl.winfo_toplevel() is root and sl.winfo_reqwidth() < 140)
        check("opacity range is 30-100%", (sl.lo, sl.hi) == (30, 100) and sl.get() == 100)
        sl.focus_set(); root.update(); sl.event_generate("<KeyPress-Left>"); root.update()
        check("Left arrow lowers the opacity by 5%", sl.get() == 95 and sl.val_l.cget("text") == "95%")
        sl.event_generate("<KeyPress-Home>"); root.update(); lo_ = sl.get(); sl.event_generate("<KeyPress-End>"); root.update()
        check("Home / End go to 30% / 100%", (lo_, sl.get()) == (30, 100))
        sl.set(60, notify=True); root.update()
        check("opacity applies live to the window and the run bar", theme.alpha_of(root) == 60 and w.hud.opacity == 60)
        w._save_opacity(); check("opacity is saved in config.json", json.load(open(args.config, encoding="utf-8"))["ui"]["opacity"] == 60)
        w.attention(True); a1 = theme.alpha_of(root); w.attention(False)
        check("a stop with a problem shows the window fully opaque, then back to the chosen opacity", (a1, theme.alpha_of(root)) == (100, 60))
        w.hud.running()
        for _ in range(6): time.sleep(0.1); root.update()
        check("the run bar uses the chosen opacity", theme.alpha_of(w.hud) == 60); w.hud.hide()
        other = tk_.Toplevel(root); other.title("Example other app"); other.geometry("200x100+40+40"); root.update(); other.lift(); root.lift(); root.update()
        w.stay_behind(); root.update()
        if sys.platform == "win32":
            import ctypes  # noqa: E402
            order, cb_t = [], ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            ctypes.windll.user32.EnumWindows(cb_t(lambda h, _l: order.append(h) or True), 0)
            ho, hr = theme.hwnd_of(other), theme.hwnd_of(root)
            check("a run sends CPR's window behind the other windows (and not on top)", ho in order and hr in order and order.index(ho) < order.index(hr) and not theme.is_topmost(root))
        else:
            check("a run sends CPR's window behind the other windows (and not on top)", w.behind and not theme.is_topmost(root))
        w.come_back(); root.update(); check("when the run stops CPR's window comes back", not w.behind)
        other.destroy(); sl.set(100, notify=True); w._save_opacity()
        theme.set_alpha(root, 100)
        w.show_page(0); root.update()
        w.s_opacity_main.set(70, notify=True); root.update()
        check("the main-screen opacity slider moves the Settings one too and never goes below 30%",
              w.opacity == 70 and w.s_opacity.get() == 70 and w.s_opacity_main.lo == 30 and w.s_opacity_main.winfo_ismapped())
        w.s_opacity_main.set(100, notify=True); w._save_opacity(); root.update()
        check("first launch: the one next step is Choose first window (no profile needed, no guide pops up)", w.b_start.text().strip() == "Pick App A" and w.b_start.icon == "pick")
        check("first launch: the banner says the first step and the window title carries it", w.banner.head.cget("text") == "Pick App A to start" and root.title().endswith("Pick App A to start"))
        check("first launch: the step rail shows Pick as next", w.rail.states == ["next", "later", "later", "later"])
        check("first launch: App A's card is the next one (gold Pick window, Start here)", w.p_a.is_next and w.p_a.b_mouse.kind == "primary" and not w.p_b.is_next)
        check("the title bar icon is hidden (taskbar icon kept)", sys.platform != "win32" or theme.hide_title_icon(root))
        check("first launch: the status says what to do, not Ready (no check mark), and a new connection asks before each paste", "Ready" not in w.l_status.cget("text") and w.ask is True and w.t_ask.get() is True)
        fx = profiles.normalize({"id": "fx_conn", "name": "Fixture", "direction": "one_way", "a": {"name": "Fake A", "window": {"title_regex": ["^RelayFake-A$"]}},
                                 "b": {"name": "Fake B", "window": {"title_regex": ["^RelayFake-B$"]}}})
        profiles.save(home, fx); w.reload_profiles("fx_conn"); w.profile_changed(revalidate=False)
        w.disc = {"a": {"has_box": True, "choice": None}, "b": {"has_box": True, "choice": None}}; w.hits = {"a": [{"hwnd": 1}], "b": [{"hwnd": 2}]}
        w.set_mode("dry-run")
        w.disc["b"] = "discovering"; w.update_state(); root.update()
        check("disabled next action has visible guidance on the home screen",
              not w.b_start.enabled_by_state and w.l_next_hint.winfo_ismapped()
              and "looking at the windows" in w.l_next_hint.cget("text"))
        w.disc["b"] = {"has_box": True, "choice": None}; w.update_state(); root.update()
        check("when Preview is available the hint says Live unlocks after it",
              w.b_start.enabled_by_state and "Live unlocks" in w.l_next_hint.cget("text"))
        check("both picked and checked: banner Ready, rail at Preview, chips show the safety settings",
              w.banner.head.cget("text").startswith("Ready") and w.rail.states == ["done", "done", "next", "later"]
              and w.chips.winfo_ismapped() and w.c_ask.text() == "Ask before each paste: ON" and w.c_local.text().startswith("Local only"))
        check("Start says what it starts", "Dry-run" in w.b_start.text() and w.b_start.icon == "preview")
        check("opening a connection starts nothing", not w.running() and w.relay is None)
        w.set_mode("live")
        check("Home offers Preview first even if Live was selected in options", w.primary_key == "preview")
        w.previewed = (w.conn_key(), True, []); w.update_state()
        check("after successful Preview, Live is the primary Start", w.b_start.kind == "primary" and "Live" in w.b_start.text() and w.b_start.icon == "play")
        w.ask_changed(True); check("Ask me before each paste changes Start and is saved", "ask" in w.b_start.text()
                                  and json.load(open(args.config, encoding="utf-8"))["run"]["ask_before_paste"] is True)
        w.t_ask.set(False); w.ask_changed(False); w.previewed = (w.conn_key(), True, [])
        w.set_flow("b_to_a"); root.update()
        check("changing the direction drops the preview and turns Ask back on", w.previewed is None and w.ask is True and w.t_ask.get() is True and w.flow() == "b_to_a")
        check("B to A: the engine's source is App B", w.build_run_cfg()["profile"]["a"]["name"] == "Fake B" and w.profile["a"]["name"] == "Fake A")
        w.disc["b"] = {"has_box": True, "choice": {"kind": "composer", "options": ["One", "Two"]}}; w.disc["a"] = {"has_box": True, "choice": {"kind": "composer", "options": ["X", "Y"]}}
        w.update_state(); w.show_choice("a"); root.update()
        check("ambiguous message box on the destination blocks Start and asks the one question", w.primary_key == "resolve" and not w.b_start.enabled
              and w.p_a.choice.winfo_manager() and "chat boxes" in w.p_a.choice.winfo_children()[0].cget("text"))
        w.show_choice("b"); check("no question for the side that doesn't need a message box", not w.p_b.choice.winfo_manager())
        w.choose_box("a", "Y"); root.update()
        check("your choice is saved and unblocks the preview", profiles.load(home, "fx_conn")["a"]["composer"]["edit_name"] == "Y" and w.primary_key == "preview" and w.b_start.enabled)
        w.e_name_a.set_text("Writer"); w.e_title.set_text("My Relay"); w.save_names(); root.update()
        check("Settings > Names: App A's card shows your name, saved with the connection; matching unchanged",
              w.p_a.port.cget("text") == "Writer" and profiles.load(home, "fx_conn")["a"]["label"] == "Writer"
              and profiles.load(home, "fx_conn")["a"]["window"]["title_regex"] == ["^RelayFake-A$"])
        check("Settings > Names: your title bar text, with the status after it", root.title().startswith("My Relay \u2014 ")
              and json.load(open(args.config, encoding="utf-8"))["ui"]["title"] == "My Relay")
        w.e_name_a.set_text(""); w.e_title.set_text(""); w.save_names(); root.update()
        check("blank names go back to App A and the default title", w.p_a.port.cget("text") == "App A" and root.title().startswith("CPR \u2014 "))
        n_before = len(w.hits["b"]); w.window_chosen("a", {"hwnd": 2, "title": "RelayFake-B", "exe": "fake.exe", "rect": (0, 0, 9, 9)}, "list")
        check("the same window can't be both ends", profiles.load(home, "fx_conn")["a"]["window"]["title_regex"] == ["^RelayFake-A$"] and len(w.hits["b"]) == n_before)
        w.hits["b"] = []; w.update_state(); check("a closed window says Not open and offers Check again", w.p_b.side == "missing" and w.primary_key == "recheck")
        w.hits["b"] = [{"hwnd": 2}, {"hwnd": 3}]; w.update_state(); check("two matching windows ask which (never silently picked)", w.p_b.side == "multi" and not w.b_start.enabled)
        w.set_flow("a_to_b"); w.t_ask.set(False); w.ask_changed(False)
        w.reload_profiles(profiles.DEFAULT_ID); w.profile_changed(revalidate=False)
        w.t_ask.set(False); w.ask_changed(False)
        check("advanced controls start folded, but the connection options affordance is visible",
              not w.options_panel.winfo_ismapped() and w.b_options.winfo_ismapped())
        w.toggle_options(); root.update()
        check("connection options retain Wait for me, Ask, and the round limit",
              w.t_wait.winfo_ismapped() and w.t_ask.winfo_ismapped() and w.s_rounds.winfo_ismapped())
        w.toggle_options(); root.update()
        check("each end has one window action and a named picker menu",
              all(p_.b_mouse.winfo_ismapped() and p_.b_menu.a11y for p_ in (w.p_a, w.p_b)))
        w.fields["poll"].set_value(3.0); root.update()
        check("an edited setting is marked unsaved", w._dirty and "\u25cf" in w.tabs.tab(1, "text"))
        check("unsaved settings apply to the next Start", w.build_run_cfg()["poll_interval_s"] == 3.0)
        w.flash("x", "critical"); e_ = w.ic_status.icon; w.flash("x", "success"); o_ = w.ic_status.icon
        check("the status line has a symbol that follows the status (not colour alone)", (e_, o_) == ("cross", "check"))
        ic_only = [b for b in btns if b.icon and not b.text().strip()]
        check("every icon-only button has a name and a tooltip", ic_only and all(b.a11y and getattr(b, "tip_text", "") for b in ic_only))
        [print("SMALL", b.a11y, b.winfo_reqwidth(), b.winfo_reqheight()) for b in ic_only if b.winfo_reqwidth() < 28 or b.winfo_reqheight() < 28]
        check("icon buttons are at least 28 px (comfortable to click)", all(b.winfo_reqwidth() >= 28 and b.winfo_reqheight() >= 28 for b in ic_only))
        check("Stop keeps its word, Pause and Continue too (not icon-only)", all(x.text().strip() for x in (w.b_stop, w.b_pause, w.b_confirm)))
        check("no tabs: Settings is a header icon, the Log is in More (Ctrl+3)", w.b_settings.icon == "settings" and not hasattr(w, "b_log"))
        w.show_page(1); root.update(); check("the Back icon shows on Settings", w.b_home.winfo_ismapped())
        w.s_opacity.set(60, notify=True); root.update()
        w.b_reset_opacity.invoke(); root.update()
        check("Display settings resets the window and run bar opacity to 100%",
              w.opacity == 100 and w.s_opacity.get() == 100
              and abs(float(root.attributes("-alpha")) - 1.0) < 0.01)
        root.focus_force(); w.b_home.focus_set(); root.update()
        w.b_home.event_generate("<Escape>"); root.update()
        check("Escape returns from Settings and restores keyboard focus to its gear",
              w.tabs.index("current") == 0 and root.focus_get() == w.b_settings)
        root.geometry("640x480"); root.update()
        check("the idle dock at 640 x 480 shows the next action and a greyed Stop (always there), no meters",
              w.b_start.winfo_ismapped() and w.b_stop.winfo_ismapped() and not w.b_stop.enabled and not w._meters.winfo_ismapped())
        stop_xy = (w.b_stop.winfo_x(), w.b_stop.winfo_y())
        root.update(); root.update_idletasks(); root.update()
        inside = lambda b: b.winfo_ismapped() and b.winfo_rootx() + b.winfo_width() <= root.winfo_rootx() + root.winfo_width() + 1 and b.winfo_rooty() + b.winfo_height() <= root.winfo_rooty() + root.winfo_height() + 1
        hdr = (w.b_more, w.b_help, w.b_settings, w.s_opacity_main, w.badge)
        check("at 640 x 480 both cable ends, direction, the next action and header fit without scrolling",
              w._pwide and all(inside(b) for b in (w.p_a.b_mouse, w.p_b.b_mouse, w.b_direction, w.b_start) + hdr))
        w.countdown_left = 3; w.refresh_buttons(); root.update()
        print("DIAG", "inside", inside(w.b_stop), "kind", w.b_stop.kind, "enabled", w.b_stop.enabled, "startdis", not w.b_start.enabled, "xy", (w.b_stop.winfo_x(), w.b_stop.winfo_y()), "want", stop_xy, "size", w.b_stop.winfo_width(), w.b_stop.winfo_height(), "root", root.winfo_width(), root.winfo_height(), "rootxy", root.winfo_rootx(), root.winfo_rooty(), "btnroot", w.b_stop.winfo_rootx(), w.b_stop.winfo_rooty(), "scale", root.tk.call("tk", "scaling"), flush=True)
        check("when a run can be stopped, the dock shows a prominent labelled Stop",
              inside(w.b_stop) and w.b_stop.kind == "danger" and w.b_stop.enabled and not w.b_start.enabled
              and (w.b_stop.winfo_x(), w.b_stop.winfo_y()) == stop_xy)
        w.countdown_left = 0; w.refresh_buttons(); root.update()
        class PromptThatClears:
            paused = False
            last_saved = None
            action = None
            @property
            def awaiting(self):
                action, self.action = self.action, None
                return {"action": action} if action else None
        old_relay, old_running = w.relay, w.running
        w.relay, w.running = PromptThatClears(), lambda: True
        try:
            labels = []
            for action in ("paste", "send"):
                w.relay.action = action
                w.refresh_buttons()
                labels.append(w.b_confirm.text().strip())
            check("active dock uses one prompt snapshot and distinguishes Paste from Send",
                  labels == ["Confirm paste", "Confirm send"])
        finally:
            w.relay, w.running = old_relay, old_running
            w.refresh_buttons()
        # 0.8.1 review: bigger window-select buttons, folding preview details, gold outlines (fake windows and dry data only)
        picks = [p.b_mouse for p in (w.p_a, w.p_b)]
        def seen(b):                              # the home page scrolls at 640 x 480: scroll the button into view first
            w.relay_scroll.see(b); root.update(); return inside(b) and b.winfo_rootx() >= b.master.master.winfo_rootx()
        fit = [seen(b) for b in picks]; w.relay_scroll.see(w.p_a); root.update()
        check("window-select buttons are big (at least 40 px) and not cut off at 640 x 480 (scrolled into view)", all(b.winfo_width() >= theme.px(40) and b.winfo_height() >= theme.px(40) for b in picks) and all(fit))
        w.show_rehearsal({}); root.update()
        check("preview details start folded: a short status line shows, the details don't", w.reh_open is False and w.l_reh.winfo_ismapped() and not w.reh_body.winfo_ismapped() and "nothing sent" in w.l_reh.cget("text"))
        check("unresolved items stay visible with the details folded", w.l_reh_block.winfo_ismapped() and w.l_reh_block.cget("text").startswith("Unresolved:") and "to resolve" in w.l_reh.cget("text"))
        w.b_reh.focus_force(); root.update(); w.b_reh.event_generate("<Return>"); root.update()
        k_open = w.reh_open and w.reh_body.winfo_ismapped()
        w.b_reh.event_generate("<space>"); root.update()
        check("the keyboard folds the details out and back in (Enter, Space)", k_open and not w.reh_open and not w.reh_body.winfo_ismapped())
        w.toggle_reh(); root.update()
        check("unfolded: the details show and the button says expanded", w.reh_body.winfo_ismapped() and "expanded" in w.b_reh.a11y and w.b_reh.icon == "collapse")
        w.toggle_reh(); w.reh_card.pack_forget(); w.previewed = None; root.update()
        import boxmark, ctypes, ctypes.wintypes, time  # noqa: E402
        u32 = ctypes.windll.user32; u32.GetWindowLongW.restype = ctypes.c_long
        fake = tk_.Toplevel(root); fake.title("CPR test target (fake)"); fake.geometry("420x300+150+150"); root.update()
        fhw = u32.GetParent(fake.winfo_id()) or fake.winfo_id()
        wr = ctypes.wintypes.RECT(); u32.GetWindowRect(fhw, ctypes.byref(wr)); win = (wr.left, wr.top, wr.right, wr.bottom)
        box = (win[0] + 20, win[3] - 80, win[2] - 20, win[3] - 20)
        fg0 = u32.GetForegroundWindow(); gone = []
        mk = boxmark.Marks(root, theme.px(3), "#FFD60A", interval_ms=50, on_gone=gone.append)
        mk.set({("b", 0): (fhw, box, win, False), ("b", 1): (fhw, (box[0], box[1] - 60, box[2], box[1] - 10), win, True)}); root.update()
        st = mk.state()
        check("an outline appears round each found box (solid = the one used, dashed = a candidate)", len(st) == 2 and all(x[5] for x in st) and [x[4] for x in st] == [False, True])
        ex = [u32.GetWindowLongW(x[1], -20) & 0xFFFFFFFF for x in st]
        check("outlines are click-through, never activated, not in the taskbar and not topmost", all(e & 0x80000A0 == 0x80000A0 and e & 0x80000 and not e & 0x8 for e in ex))
        check("showing the outlines does not change which window has focus", u32.GetForegroundWindow() == fg0)
        p0 = st[0][2]; u32.SetWindowPos(fhw, None, win[0] + 37, win[1] + 23, 0, 0, 0x0001 | 0x0004 | 0x0010)
        t_end = time.time() + 2
        while time.time() < t_end and mk.state()[0][2] == p0: root.update(); time.sleep(0.02)
        check("the outline follows when the app window moves", mk.state()[0][2] == (p0[0] + 37, p0[1] + 23))
        check("following the window does not change focus either", u32.GetForegroundWindow() == fg0)
        mk.clear(); check("clear() removes every outline (Start, cancel, a window change, switching connections, exit)", mk.state() == [] and not any(u32.IsWindow(x[1]) for x in st))
        mk.set({("a", 0): (fhw, box, win, False)}); root.update(); h1 = mk.state()[0][1]
        fake.destroy(); t_end = time.time() + 2
        while time.time() < t_end and mk.state(): root.update(); time.sleep(0.02)
        check("an outline goes away by itself when its window closes", mk.state() == [] and gone == [["a"]] and not u32.IsWindow(h1))
        check("box_marks: one box is solid; several candidates are dashed until one is chosen; none without a box",
              connection.box_marks({"hwnd": 1, "win_rect": (0, 0, 9, 9), "box": (1, 1, 5, 5), "cands": []}) == [((1, 1, 5, 5), False)]
              and all(dsh for _, dsh in connection.box_marks({"hwnd": 1, "win_rect": (0, 0, 9, 9), "box": None, "choice": {"kind": "composer"}, "cands": [("x", (1, 1, 5, 5)), ("y", (1, 6, 5, 8))]}))
              and connection.box_marks(None) == [] and connection.box_marks({"hwnd": 1}) == [])
        w.marks_armed = True; w.box_outline = False; w.update_marks(); off_ok = w.marks.state() == []
        w.box_outline = True; w.marks_armed = False; w.update_marks()
        check("the outline setting turns them off; nothing shows before discovery", off_ok and w.marks.state() == [])
        tc = dialogs.TargetCheck(root, args.config, home, w.profile, "live", 3, (True, ""), w.build_run_cfg(), ask=False); root.update()
        check("Safety check names the Live start and starts disabled until the windows are checked", tc.ok.text() == "Start Live" and tc.ok.enabled is False)
        tc.reject()
        # 0.10.1: Save report writes the words on screen to a .txt file, and refuses a report from before a change
        import tkinter.filedialog as _fd
        _tmp = tempfile.mkdtemp(prefix="cpr_rep_"); _target = os.path.join(_tmp, "report.txt"); _asked = []
        _real_ask = _fd.asksaveasfilename
        _fd.asksaveasfilename = lambda **kw: (_asked.append(kw), _target)[1]
        try:
            w._reh_report = "CPR report line\nsecond line\n"; w.previewed = (w.conn_key(), True, [])
            w.save_preview_report()
            check("Save report writes the preview text to the chosen .txt file (CRLF)",
                  os.path.isfile(_target) and open(_target, "rb").read() == b"CPR report line\r\nsecond line\r\n" and _asked[-1]["defaultextension"] == ".txt")
            os.remove(_target); w.previewed = None; w.save_preview_report()
            check("Save report refuses a report from before the windows or settings changed", not os.path.exists(_target))
        finally:
            _fd.asksaveasfilename = _real_ask
        check("the Preview card has a Save report button", hasattr(w, "b_reh_save"))
        w.hk.unregister_all(); w.hud.destroy(); root.destroy()
        for h in list(logging.getLogger("relay").handlers):  # release relay.log so the temp folder can be removed on Windows
            h.close(); logging.getLogger("relay").removeHandler(h)

print("ALL PASS" if not failures else f"{len(failures)} FAILED")
sys.exit(1 if failures else 0)
