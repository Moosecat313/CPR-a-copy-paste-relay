"""Harmless end-to-end test: runs the REAL relay code (--live) against fake windows with profiles written to a temp dir.
Fake windows: RelayFake-Source / RelayFake-Target (labelled box + last Copy button) and RelayFake-Chat (generic text window).
Never touches any real app. Uses the clipboard while it runs (and checks that it is put back). Usage: python selftest.py"""
import copy, hashlib, json, logging, os, shutil, subprocess, sys, threading, time
import detect, profiles, uia

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
LOGS = "logs_selftest"; shutil.rmtree(LOGS, ignore_errors=True); os.makedirs(LOGS)

cfg = json.load(open("config.json"))
cfg["pixel_check"] = False
cfg["uia"]["min_elements"] = 0
cfg["poll_interval_s"] = 0.5
cfg["waits"].update(busy_start_timeout_s=20, stable_polls=2, a_timeout_s=60, b_timeout_s=60)
cfg["safety"].update(max_rounds=2, autostart_countdown_s=0, pause_on_user_activity=False)
cfg["ocr"]["enabled"] = False
cfg["paths"].update(log=f"{LOGS}/relay.log", rounds=f"{LOGS}/rounds", state=f"{LOGS}/state.json")
json.dump(cfg, open(f"{LOGS}/config.json", "w"), indent=1)

# ---- profiles (the fake windows are matched by title only; no exe filters)
base = profiles.normalize(profiles.DEFAULT_PROFILE)
def fake(ep, title):
    ep = copy.deepcopy(ep); ep["window"] = dict(title_regex=[f"^{title}$"], require_exe_contains="", exclude_exe_contains="")
    ep["pixel"]["enabled"] = False; ep["ocr_banner"] = False; return ep
source, target = fake(base["a"], "RelayFake-Source"), fake(base["b"], "RelayFake-Target")
chat = copy.deepcopy(source); chat.update(name="Chat", subtitle="generic fake")
chat["window"]["title_regex"] = ["^RelayFake-Chat$"]; chat["composer"]["edit_name"] = "Message"
chat["copy"].update(mode="last_text", min_chars=20); chat["busy"].update(method="text_stable", text_stable_polls=6, stop_button_regex="")
def prof(pid, a, b, direction, must="", ba="", wait_for_me=False):
    p = profiles.normalize(dict(id=pid, name=pid, tested=False, direction=direction, a=a, b=b, a_to_b=dict(must_match=must), b_to_a=dict(must_match=ba),
                                wait_for_me=wait_for_me))
    assert not profiles.validate(p), profiles.validate(p)
    json.dump(p, open(f"{LOGS}/{pid}.json", "w"), indent=1)
prof("default_fake", source, target, "two_way", must="Step")
prof("onewaygen", chat, target, "one_way")
prof("twowaygen", chat, target, "two_way")
prof("guardprof", chat, target, "one_way", must="^NEVERMATCH$")
amb = copy.deepcopy(chat); amb["window"]["title_regex"] = ["^RelayFake-(Source|Chat)$"]
prof("ambiguous", amb, target, "one_way")
hand = copy.deepcopy(target); hand["hand_off"] = dict(when="before_paste", note="Selftest: press Continue")
prof("handoff", chat, hand, "one_way")
prof("waitme", chat, target, "one_way", wait_for_me=True)

ps = subprocess.Popen(["powershell", "-STA", "-NoProfile", "-File", "selftest/fake_apps.ps1"])
time.sleep(7)
ok = True
def check(label, cond):
    global ok; ok &= bool(cond); print(("PASS " if cond else "FAIL ") + label)

def relay(profile, *args):
    p = subprocess.run([sys.executable, "relay.py", "--cli", "--config", f"{LOGS}/config.json", "--profile", f"{LOGS}/{profile}.json", "--autostart", *args],
                       capture_output=True, text=True, timeout=300)
    return p.stdout + p.stderr

def read(name):
    p = f"{LOGS}/{name}"; return open(p, encoding="utf-8").read() if os.path.exists(p) else ""

def reset_state():
    for f in ("state.json",):
        if os.path.exists(f"{LOGS}/{f}"): os.remove(f"{LOGS}/{f}")

try:
    for t in ("RelayFake-Source", "RelayFake-Target", "RelayFake-Chat"):
        h = detect.find_window(dict(title_regex=[f"^{t}$"]))[0]
        print(t, [f"{i.ctype}:{i.name[:30]}" for i in uia.snapshot(h, 0)][:6])
    print("--- 1) default-style profile: full two-way live loop, 2 rounds")
    out = relay("default_fake", "--live"); print(out[-1500:])
    s, x = read("source_received.txt"), read("target_received.txt")
    check("target received Step 1A prompt then Step 2A prompt", "Step 1A" in x and "Step 2A" in x)
    check("source received the target reports (2 and 3)", "Final report 2" in s and "Final report 3" in s)
    check("rounds saved", len(os.listdir(f"{LOGS}/rounds")) == 4)
    check("loop ended on max_rounds", "max_rounds (2) reached" in out)
    print("--- 2) usage-limit banner must hard stop")
    open(f"{LOGS}/banner.flag", "w").close(); time.sleep(1.5)
    out = relay("default_fake", "--live", "--max-rounds", "1"); print(out[-600:])
    check("HALT on banner", "usage limit" in out and "HALT" in out)
    os.remove(f"{LOGS}/banner.flag"); time.sleep(1.5)
    print("--- 3) same-text guard (persisted)")
    txt = "Step 3A - selftest prompt\r\nline two of the prompt."
    json.dump({"default_fake:b": hashlib.sha1(txt.strip().encode(), usedforsecurity=False).hexdigest()}, open(f"{LOGS}/state.json", "w"))
    out = relay("default_fake", "--live", "--max-rounds", "1"); print(out[-600:])
    check("HALT on repeated text", "same text" in out and "HALT" in out)
    reset_state()
    print("--- 4) dry-run changes nothing")
    before = (read("source_received.txt"), read("target_received.txt"), read("chat_received.txt"))
    out = relay("twowaygen", "--dry-run", "--seconds", "4"); print(out[-700:])
    check("dry-run sent nothing", before == (read("source_received.txt"), read("target_received.txt"), read("chat_received.txt")))
    print("--- 5) A->B guard regex refuses non-matching text")
    n0 = read("target_received.txt")
    out = relay("guardprof", "--live", "--max-rounds", "1"); print(out[-500:])
    check("guard HALT and nothing pasted", "HALT" in out and read("target_received.txt") == n0)
    reset_state()
    print("--- 6) one-way generic (text-stable source -> last-button target)")
    uia.clip_set("CPR-SELFTEST-CLIPBOARD", private=False)
    out = relay("onewaygen", "--live", "--max-rounds", "1"); print(out[-900:])
    check("your clipboard is put back after the transfer", uia.clip_get() == "CPR-SELFTEST-CLIPBOARD")
    check("target received the generic chat text", "first message from the generic chat window" in read("target_received.txt"))
    check("one-way never pasted into the source", read("chat_received.txt") == "")
    check("one-way ended on max_rounds", "max_rounds (1) reached" in out)
    reset_state(); time.sleep(8)   # let the fake target finish "working" (the relay correctly refuses to paste while busy)
    print("--- 7) two-way generic (text-stable A <-> last-button B)")
    out = relay("twowaygen", "--live", "--max-rounds", "2"); print(out[-1500:])
    ch, cx = read("chat_received.txt"), read("target_received.txt")
    check("generic chat received a target report", "Final report" in ch)
    check("target received the chat's echo reply on round 2", "Echo reply" in cx)
    check("two-way generic ended on max_rounds", "max_rounds (2) reached" in out)
    print("--- 8) two windows match one side: Live refuses instead of guessing")
    n0 = read("target_received.txt")
    out = relay("ambiguous", "--live", "--max-rounds", "1"); print(out[-500:])
    check("ambiguous match HALTs and nothing is pasted", "windows match" in out and "HALT" in out and read("target_received.txt") == n0)
    print("--- 9) Live with Ask me before each paste (--step) in-process: the prompt names the target window and previews the text; pause never confirms")
    reset_state(); time.sleep(8)
    import relay as R
    rcfg = R.load_cfg(f"{LOGS}/config.json", 1, profile=f"{LOGS}/onewaygen.json", home=HERE)
    lg = logging.getLogger("selftest-step"); lg.addHandler(logging.StreamHandler(sys.stdout)); lg.setLevel(logging.INFO)
    evp, evs, evc = threading.Event(), threading.Event(), threading.Event()
    rr = R.Relay(rcfg, "live", lg, evp, evs, False, ev_confirm=evc, ask=True)
    prompts, paused_ok = [], []
    def answer():
        while not evs.is_set():
            aw = rr.awaiting
            if aw and (not prompts or prompts[-1] is not aw):
                prompts.append(aw); evp.set(); time.sleep(0.6); paused_ok.append(rr.awaiting is aw); evc.set()
            time.sleep(0.1)
    th = threading.Thread(target=answer, daemon=True); th.start()
    n0 = read("target_received.txt")
    reason = R.run_session(rr, "a"); evs.set(); th.join(2)
    check("step run finished one round", reason is None and rr.completed_rounds == 1)
    check("two prompts (paste, then Enter)", [p["action"] for p in prompts] == ["paste", "send"])
    check("prompt shows the target window title", all(p["title"] == "RelayFake-Target" for p in prompts))
    check("pause key did not confirm", all(paused_ok))
    got = read("target_received.txt")[len(n0):]
    check("target received the text after confirmation", bool(got.strip()))
    norm = lambda t: " ".join(t.replace("\u23ce", " ").replace("\u2026", " ").split())
    check("prompt previews the text that was then pasted", bool(prompts) and len(prompts[0]["preview"]) > 10 and norm(prompts[0]["preview"])[:30] in norm(got))
    def run_bg(rr, start="a"):
        box = {}
        th = threading.Thread(target=lambda: box.update(reason=R.run_session(rr, start)), daemon=True); th.start(); return th, box
    def wait_for(fn, secs=40):
        end = time.time() + secs
        while time.time() < end:
            if fn(): return True
            time.sleep(0.1)
        return False
    print("--- 10) Hand off to me (before CPR pastes): nothing is pasted until Continue")
    reset_state(); time.sleep(8)
    hcfg = R.load_cfg(f"{LOGS}/config.json", 1, profile=f"{LOGS}/handoff.json", home=HERE)
    evp, evs, evc, evk = (threading.Event() for _ in range(4))
    rr = R.Relay(hcfg, "live", lg, evp, evs, False, ev_confirm=evc, ev_skip=evk)
    n0 = read("target_received.txt"); th, box = run_bg(rr)
    got_wait = wait_for(lambda: (rr.awaiting or {}).get("action") == "handoff")
    aw = dict(rr.awaiting or {}); time.sleep(1.0)
    check("hand-off: CPR waits for you before pasting", got_wait and aw.get("kind") == "step" and aw.get("note") == "Selftest: press Continue")
    check("hand-off: nothing pasted while waiting", read("target_received.txt") == n0)
    evc.set(); th.join(60)
    check("hand-off: Continue goes on and the text is pasted", box.get("reason") is None and read("target_received.txt") != n0)
    print("--- 11) Wait for me: a timeout waits for you instead of stopping; Stop then sends nothing")
    reset_state(); time.sleep(8)
    wcfg = R.load_cfg(f"{LOGS}/config.json", 1, profile=f"{LOGS}/waitme.json", home=HERE); wcfg["waits"]["a_timeout_s"] = 1
    evp, evs, evc, evk = (threading.Event() for _ in range(4))
    rr = R.Relay(wcfg, "live", lg, evp, evs, False, ev_confirm=evc, ev_skip=evk)
    n0 = read("target_received.txt"); th, box = run_bg(rr)
    got_wait = wait_for(lambda: (rr.awaiting or {}).get("kind") == "timeout", 30)
    check("timeout: CPR waits for you (no halt)", got_wait and th.is_alive())
    evs.set(); th.join(30)
    check("timeout: Stop stops as stopped-by-you and nothing is pasted", (rr.halt or {}).get("code") == "user_stop" and read("target_received.txt") == n0)
    print("--- 12) Pause, then Continue")
    reset_state(); time.sleep(8)
    pcfg = R.load_cfg(f"{LOGS}/config.json", 1, profile=f"{LOGS}/onewaygen.json", home=HERE)
    evp, evs, evc, evk = (threading.Event() for _ in range(4))
    rr = R.Relay(pcfg, "live", lg, evp, evs, False, ev_confirm=evc, ev_skip=evk)
    n0 = read("target_received.txt"); evp.set(); th, box = run_bg(rr)
    paused = wait_for(lambda: rr.paused, 10); time.sleep(2.0)
    check("paused: nothing happens while paused", paused and read("target_received.txt") == n0 and th.is_alive())
    evc.set(); th.join(60)
    check("Continue resumes and the run finishes", box.get("reason") is None and read("target_received.txt") != n0)
    print("--- 13) Pick with mouse: the window under the pointer, ignoring CPR's own windows")
    import tkinter as tk, picker
    h = detect.find_window(dict(title_regex=["^RelayFake-Target$"]))[0]
    l, t, r_, b_ = detect.window_rect(h); cx, cy = (l + r_) // 2, (t + b_) // 2
    root = tk.Tk(); root.overrideredirect(True); root.attributes("-topmost", True); root.attributes("-alpha", 0.3)
    root.geometry(f"200x120+{cx - 100}+{cy - 60}"); root.update(); time.sleep(0.5); root.update()
    hit = detect.window_at(cx, cy)
    check("window_at skips CPR's own overlay and finds the fake target", bool(hit) and hit["hwnd"] == h and hit["title"] == "RelayFake-Target")
    root.destroy()
    if hit:
        spec = picker.spec_for(hit)
        check("the picked window gives an exact match: 1 window, no wildcard", len(detect.find_windows(spec)) == 1 and spec["title_regex"] == ["^RelayFake\\-Target$"]
              and picker.match_text(spec, detect.find_windows(spec))[1] == "success")
    print("--- 14) Stay behind while working: CPR's window goes behind the other app's window, without taking focus")
    import ctypes, theme
    u32 = ctypes.windll.user32
    root = tk.Tk(); root.title("CPR stacking test"); root.geometry(f"240x140+{cx - 120}+{cy - 70}"); root.update(); time.sleep(0.3)

    def order():
        hs, cb = [], ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        u32.EnumWindows(cb(lambda w, _l: hs.append(w) or True), 0); return hs
    hr = theme.hwnd_of(root); fg0 = u32.GetForegroundWindow()
    theme.z_order(root, "bottom"); root.update(); time.sleep(0.2); theme.z_order(root, "top"); root.update(); time.sleep(0.3)
    o = order(); check("come back (run ended): CPR's window is back above the other app, not topmost, no focus taken", hr in o and h in o and o.index(hr) < o.index(h) and not theme.is_topmost(root) and u32.GetForegroundWindow() == fg0)
    theme.z_order(root, "notopmost"); theme.z_order(root, "bottom"); root.update(); time.sleep(0.3); o = order()
    check("stay behind: the other app is now above CPR, CPR isn't on top", o.index(h) < o.index(hr) and not theme.is_topmost(root))
    check("stay behind took no focus", u32.GetForegroundWindow() == fg0)
    theme.z_order(root, "topmost"); root.update(); time.sleep(0.3); o = order()
    check("needs you: CPR comes on top of the other app (topmost), still without taking focus", o.index(hr) < o.index(h) and theme.is_topmost(root) and u32.GetForegroundWindow() == fg0)
    theme.z_order(root, "notopmost"); theme.z_order(root, "bottom"); root.update(); time.sleep(0.2)
    check("answered: back behind and not topmost", not theme.is_topmost(root) and order().index(h) < order().index(hr))
    root.destroy()
finally:
    open(f"{LOGS}/quit.flag", "w").close(); time.sleep(1.5); ps.kill()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
