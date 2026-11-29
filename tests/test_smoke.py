"""Smoke tests that need no other app and no desktop interaction (they run in CI).

Run:  python tests/test_smoke.py
The live end-to-end test against fake windows is selftest.py (needs an interactive desktop)."""
import copy, json, os, re, sys, tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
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
for mod in ("version", "guards", "messages", "hotkeys", "detect", "uia", "profiles", "relay", "theme", "hud", "dialogs", "gui"):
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
    # Step confirm
    evp, evs, evc, evk = threading.Event(), threading.Event(), threading.Event(), threading.Event()
    rs = relay.Relay(c2, "step", log, evp, evs, False, ev_confirm=evc, ev_skip=evk)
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

# ---- GUI (offscreen): every button is keyboard reachable and named; the run bar never takes focus
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QAbstractButton, QScrollArea  # noqa: E402
import argparse, shutil  # noqa: E402
import gui, theme  # noqa: E402
app = QApplication.instance() or QApplication([])
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
    for f in ("config.json",):
        shutil.copy(os.path.join(ROOT, f), home)
    shutil.copytree(os.path.join(ROOT, "profiles"), os.path.join(home, "profiles"), ignore=shutil.ignore_patterns("my_*.json"))
    cj = json.load(open(os.path.join(home, "config.json"))); cj["paths"] = {k: os.path.join(home, v) for k, v in cj["paths"].items() if k != "_note"}
    cj["ui"]["first_run_done"] = True; json.dump(cj, open(os.path.join(home, "config.json"), "w"))
    args = argparse.Namespace(config=os.path.join(home, "config.json"), profile=profiles.DEFAULT_ID, profile_explicit=True, start_at="a",
                              max_rounds=None, autostart=False, seconds=0, screenshot=None)
    theme.HOME[0] = ROOT
    w = gui.Window(args, "dry-run", home)
    btns = [b for b in w.findChildren(QAbstractButton) if b.isVisibleTo(w) or True]
    check("all buttons take keyboard focus", all(b.focusPolicy() & Qt.TabFocus for b in btns if not isinstance(b, type(None))))
    check("all buttons have an accessible name", all((b.accessibleName() or b.text()).strip() for b in btns))
    check("window title has the product name", w.windowTitle().startswith("CPR"))
    check("minimum size fits small screens", w.minimumWidth() <= 800 and w.minimumHeight() <= 600)
    check("run bar never takes focus", bool(w.hud.windowFlags() & Qt.WindowDoesNotAcceptFocus) and all(b.focusPolicy() == Qt.NoFocus for b in w.hud.findChildren(QAbstractButton)))
    check("Start says what it starts", "Dry-run" in w.b_start.text())
    w.set_mode("live"); check("Live start is the primary button (red is for Stop only)", w.b_start.kind == "primary" and "Live" in w.b_start.text())
    w.fields["poll"].setValue(3.0); check("an edited setting is marked unsaved", w._dirty and "\u25cf" in w.tabs.tabText(1))
    check("unsaved settings apply to the next Start", w.build_run_cfg()["poll_interval_s"] == 3.0)
    # ---- theme: tokens, contrast, live switching, persistence
    from PySide6.QtGui import QPalette  # noqa: E402
    tk = theme.tokens()
    check("tokens.json loads with light, dark and high contrast colours", all(m in tk["color"] for m in ("light", "dark", "highContrast")))
    bad = []
    for m in ("light", "dark", "hc", "hc-white"):
        if m == "hc-white": os.environ["CPR_HC_PREVIEW"] = "white"; m = "hc"
        cols = theme.colors_for(m)
        for grp in ("text", "ui"):
            for fg, bg, mn in tk["pairs"][grp]:
                if theme.contrast(cols[fg], cols[bg]) < mn: bad.append((m, fg, bg, round(theme.contrast(cols[fg], cols[bg]), 2)))
        rb = theme.runbar_colors(m)
        for fg, bg, mn in tk["pairs"]["runBar"]:
            if theme.contrast(rb[fg], rb[bg]) < mn: bad.append((m, "runbar", fg, bg))
    os.environ.pop("CPR_HC_PREVIEW", None)
    check("every text pair is at least 4.5:1 and every control edge 3:1 (light, dark, high contrast black and white, run bar)", not bad)
    if bad: print("   ", bad[:8])
    hcv = set(v.upper() for v in theme.colors_for("hc").values()); brand = {tk["brand"]["navy"].upper(), tk["brand"]["gold"].upper(), tk["brand"]["goldHi"].upper()}
    check("high contrast uses system colours only (no navy or gold)", not (hcv & brand))
    probe = theme.lab("probe", "body", theme.TEXT); probe.ensurePolished()
    theme.apply_theme(app, "light"); probe.ensurePolished()
    lt = probe.palette().color(QPalette.WindowText).name().upper()
    pl = w.b_start.colors()[0].name().upper()
    theme.apply_theme(app, "dark"); probe.ensurePolished()
    dt = probe.palette().color(QPalette.WindowText).name().upper(); pd = w.b_start.colors()[0].name().upper()
    check("theme switches live: label text follows the theme", lt == tk["color"]["light"]["text"].upper() and dt == tk["color"]["dark"]["text"].upper())
    check("primary button: navy in Light, gold in Dark", pl == tk["brand"]["navy"].upper() and pd == tk["brand"]["gold"].upper())
    check("primary text: white on navy, dark ink on gold", w.b_start.colors()[2].name().upper() == "#141008")
    theme.apply_theme(app, "hc")
    check("high contrast primary uses Highlight", w.b_start.colors()[0].name().upper() == tk["color"]["highContrastPreview"]["Highlight"].upper())
    check("run bar Stop is visible and the largest run bar button in high contrast", w.hud.b_stop.minimumHeight() >= max(b.minimumHeight() for b in w.hud.findChildren(theme.GoldButton)))
    hl = tk["color"]["highContrastPreview"]["Highlight"].upper()
    check("high contrast: Stop has the Highlight fill, unlike Pause and Details (N4)",
          w.hud.b_stop.colors()[0].name().upper() == hl and w.hud.b_pause.colors()[0].name().upper() != hl and w.hud.b_show.colors()[0].name().upper() != hl)
    w.b_pause.setEnabled(False)
    check("high contrast: a disabled button has no fill and a GrayText edge (drawn dashed) (N6)",
          w.b_pause.colors()[0].name().upper() == theme.T["base"].upper() and w.b_pause.colors()[1].name().upper() == theme.T["disabled"].upper())
    sel = w.mode_btns["live"]; sel.resize(120, 40); img = sel.grab().toImage()
    check("selected Mode chip is an outline with a check, not the filled primary (N5)",
          sel.isChecked() and img.pixelColor(30, 20).name().upper() != hl and img.pixelColor(30, 20).name().upper() == theme.T["base"].upper())
    for m in ("light", "dark"):
        theme.apply_theme(app, m); img = sel.grab().toImage()
        check(f"{m}: selected chip is not filled with the primary colour (N5)", img.pixelColor(30, 20).name().upper() != theme.T["primary"].upper())
    theme.apply_theme(app, "hc")
    tg = theme.Toggle("Example"); tg.setChecked(False); tg.resize(tg.sizeHint())
    fm_ = theme.QFontMetrics(tg.font())
    check("toggles show On / Off beside the switch (N8)", tg.on_text == "On" and tg.off_text == "Off" and tg._tx() >= 52 + fm_.horizontalAdvance("Off")
          and theme.Toggle().sizeHint().width() >= 52 + fm_.horizontalAdvance("Off"))
    long = "Taking the source's text and pasting it into the target window, then waiting for it to finish"
    w.hud.l_action.resize(160, 24); w.hud.l_action.setText(long)
    check("run bar status is cut with an ellipsis and the full text is in the tooltip (N2)",
          w.hud.l_action.text().endswith("\u2026") and w.hud.l_action.toolTip() == long and w.hud.l_action.full_text() == long)
    w.flash("Ready.", theme.SUCCESS); ok_ic = w.ic_status.name; w.flash("Stopping", theme.CAUTION); warn_ic = w.ic_status.name
    w.flash("Couldn't", theme.CRITICAL); err_ic = w.ic_status.name; w.flash("Ready.", theme.SUCCESS)
    check("the status line has an icon that follows the status (N7)", (ok_ic, warn_ic, err_ic) == ("done", "warning", "error"))
    w.b_pause.setEnabled(True)
    # ---- themed logo (assets/logo_*.png made from relay_logo.jpg by tools/make_logo_variants.py)
    check("logo variants exist for light, dark and high contrast", all(os.path.exists(os.path.join(ROOT, "assets", f)) for f in theme.LOGO_FILES.values()))
    hc_px = theme.logo_pixmap(64, "hc").toImage(); opaque = [hc_px.pixelColor(x, y) for x in range(0, 64, 3) for y in range(0, 64, 3)]
    opaque = [c for c in opaque if c.alpha() > 250]
    check("high contrast logo is one colour: the system text colour, on a transparent background",
          opaque and all(c.name().upper() == theme.T["text"].upper() for c in opaque) and hc_px.pixelColor(0, 0).alpha() == 0)
    for m in ("light", "dark"):
        im = theme.logo_pixmap(64, m).toImage()
        check(f"{m} logo has a transparent background (no square edge)", all(im.pixelColor(x, y).alpha() == 0 for x, y in ((0, 0), (63, 0), (0, 63), (63, 63))))
    check("run bar uses the gold-on-navy logo in light and dark, one colour in high contrast",
          theme.logo_variant("light", True) == "dark" and theme.logo_variant("hc", True) == "hc")
    theme.apply_theme(app, "light"); lv = w.logo.variant(); theme.apply_theme(app, "dark"); dv = w.logo.variant()
    check("header logo swaps live with the theme", (lv, dv) == ("light", "dark") and w.hud.logo.variant() == "dark")
    check("window icon is the themed logo (the exe icon is unchanged)", not app.windowIcon().isNull() and len(app.windowIcon().availableSizes()) >= 5)
    theme.apply_theme(app, "system")
    w.cb_theme.setCurrentIndex(2)
    check("theme choice is saved in config.json", json.load(open(args.config, encoding="utf-8"))["ui"].get("theme") == "dark" and theme.STATE["mode"] == "dark")
    w.cb_theme.setCurrentIndex(0)
    check("theme choice System is saved", json.load(open(args.config, encoding="utf-8"))["ui"].get("theme") == "system")
    w.show(); w.resize(900, 811); w.tabs.setCurrentIndex(0); app.processEvents()
    sa = w.tabs.widget(0); vp = sa.viewport(); rb_ = w.s_rounds.mapTo(vp, w.s_rounds.rect().bottomLeft())
    check("Max rounds is above the fold at the default 900 x 811 size (N1)", 0 <= rb_.y() <= vp.height())
    import dialogs  # noqa: E402
    tc = dialogs.TargetCheck(w, args.config, home, w.profile, "live", 3, (True, ""), w.build_run_cfg())
    tc.resize(640, 480); tc.show(); app.processEvents()
    ins = [p_ for p_ in tc.findChildren(QScrollArea) if p_.isAncestorOf(tc.ack_untested)]
    check("Target check: the untested-profile switch is pinned with the warning, not inside the scroll area (N3)",
          not ins and not tc.ack_untested.isHidden() and tc.rect().contains(tc.ack_untested.mapTo(tc, tc.ack_untested.rect().bottomRight())))
    tc.reject(); w.resize(640, 480); app.processEvents()
    vis = all(w.rect().contains(b.mapTo(w, b.rect().bottomRight())) and b.isVisible() for b in (w.b_start, w.b_stop))
    check("Start and Stop stay visible at the minimum size 640 x 480", w.minimumWidth() == 640 and w.minimumHeight() == 480 and vis)
    hexes = {f: re.findall(r"#[0-9A-Fa-f]{6}\b", open(os.path.join(ROOT, f), encoding="utf-8").read()) for f in ("gui.py", "dialogs.py", "hud.py")}
    check("no hard-coded colours in gui.py, dialogs.py or hud.py (theme tokens only)", not any(hexes.values()))
    w.hk.unregister_all(); w.hud.close(); w.close()
    import logging  # noqa: E402
    for h in list(logging.getLogger("relay").handlers):  # release relay.log so the temp folder can be removed on Windows
        h.close(); logging.getLogger("relay").removeHandler(h)

print("ALL PASS" if not failures else f"{len(failures)} FAILED")
sys.exit(1 if failures else 0)
