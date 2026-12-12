"""Connection-flow test on the home screen (0.8), against the same harmless fake windows as selftest.py.
First use (select two windows, discovery, preview, authorize, a guarded Live transfer with Ask), the returning user
(relaunch, reopen, revalidate, preview, authorize, transfer) and home-screen negatives. A stand-in presses Start in the
Safety check only after its own read-only check enabled it, and confirms each paste / Enter on the run bar: that is
automated interaction, not a human usability test. Never touches any real app. Usage: python selftest_connect.py"""
import json, os, shutil, subprocess, sys, time
import connection, detect, profiles

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
LOGS = "logs_selftest"; shutil.rmtree(LOGS, ignore_errors=True); os.makedirs(LOGS)
cfg = json.load(open("config.json"))
cfg["pixel_check"] = False; cfg["uia"]["min_elements"] = 0; cfg["poll_interval_s"] = 0.5
cfg["waits"].update(busy_start_timeout_s=20, stable_polls=2, a_timeout_s=60, b_timeout_s=60)
cfg["safety"].update(max_rounds=1, autostart_countdown_s=0, pause_on_user_activity=False); cfg["ocr"]["enabled"] = False
json.dump(cfg, open(f"{LOGS}/config.json", "w"), indent=1)
ps = subprocess.Popen(["powershell", "-STA", "-NoProfile", "-File", "selftest/fake_apps.ps1"])
time.sleep(7)
ok = True


def check(label, cond):
    global ok; ok &= bool(cond); print(("PASS " if cond else "FAIL ") + label)


def read(name):
    p = f"{LOGS}/{name}"; return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


try:
    print("--- 15) First use, on the home screen: select two windows, discovery, preview, authorize, a guarded transfer (fake windows only)")
    import argparse, tempfile, gui, dialogs as D
    flow_log = {}

    class AutoTargetCheck(D.TargetCheck):
        """Stands in for the person at the Safety check: waits until its read-only check enabled Start, then presses it."""
        def exec(self):
            t0 = time.time()
            while time.time() - t0 < 30 and not self.ok.enabled:
                self.update(); time.sleep(0.05)
            flow_log["tc_problems"] = self.problems(); flow_log["tc_enabled"] = self.ok.enabled
            if self.ok.enabled: self.go()
            else: self.reject()
            return self.result
    gui.TargetCheck = AutoTargetCheck

    def mk_home():
        hm = tempfile.mkdtemp(prefix="cpr_flow_"); c = json.load(open(f"{LOGS}/config.json"))
        c["paths"] = dict(log=f"{hm}/logs/relay.log", rounds=f"{hm}/logs/rounds", state=f"{hm}/logs/state.json")
        c["safety"]["max_rounds"] = 1; c.setdefault("run", {})["ask_before_paste"] = False
        json.dump(c, open(f"{hm}/config.json", "w")); return hm

    def window(hm, pid):
        a = argparse.Namespace(config=f"{hm}/config.json", profile=pid, profile_explicit=True, start_at="a", max_rounds=None, autostart=False,
                               seconds=0, screenshot=None, ask=False)
        rt = gui.make_root(a); w = gui.Window(rt, a, "dry-run", hm); rt.deiconify(); rt.update(); return rt, w

    def pump(w, cond, secs, confirm=None):
        t0 = time.time()
        while time.time() - t0 < secs:
            w.root.update()
            if confirm is not None and w.relay and w.relay.awaiting and not w.ev_confirm.is_set():
                confirm.append(w.relay.awaiting.get("action")); w.ev_confirm.set()
            if cond(): return True
            time.sleep(0.05)
        return False

    def hit(t):
        hh = detect.find_window(dict(title_regex=[f"^{t}$"]))[0]; return dict(hwnd=hh, title=t, exe=detect.exe_of(hh) if hasattr(detect, "exe_of") else "", rect=detect.window_rect(hh))
    home1 = mk_home(); t_start = time.time(); decisions = []; n_target0 = read("target_received.txt")
    root1, w = window(home1, profiles.DEFAULT_ID)
    check("first launch: the next step is Select App A, nothing runs", w.primary_key == "pick_a" and w.relay is None)
    w.window_chosen("a", hit("RelayFake-Chat"), "list"); decisions.append("select A")
    check("after A, the next step is Select App B", w.primary_key == "pick_b")
    w.window_chosen("b", hit("RelayFake-Target"), "list"); decisions.append("select B")
    pump(w, lambda: isinstance(w.disc["a"], dict) and isinstance(w.disc["b"], dict), 30)
    t_disc = time.time() - t_start
    for r in ("a", "b"):
        if isinstance(w.disc[r], dict) and w.disc[r].get("choice") and "send" in connection.needs(r, w.flow()):
            opts = w.disc[r]["choice"].get("options") or [""]
            w.choose_box(r, "Prompt" if "Prompt" in opts else opts[0]); decisions.append(f"message box for {r.upper()}")
    print("discovery:", {r: (w.disc[r] or {}).get("notes") for r in ("a", "b")}, f"{t_disc:.1f}s")
    check("discovery found the destination's message box (read-only) and the next step is Preview", w.side_state("b") == "ready" and w.primary_key == "preview")
    check("discovery changed nothing in the fake apps", read("target_received.txt") == n_target0)
    w.primary_action(); decisions.append("preview")
    pump(w, lambda: w.previewed is not None and not w.running(), 30)
    print("preview:", w.previewed and (w.previewed[1], w.previewed[2]), "state:", w.conn_state, "key now:", w.conn_key(), "key then:", w.previewed and w.previewed[0])
    check("preview done for these windows, nothing sent", bool(w.previewed and w.previewed[1]) and w.conn_state == "previewed")
    check("a new connection asks before each paste", w.ask is True)
    n0 = read("target_received.txt"); confirms = []
    check("after the preview the next step is Start Live (ask)", w.primary_key == "go_live" and "ask" in w.b_start.text())
    w.result = None; w.primary_action(); decisions.append("Start Live"); decisions.append("Safety check: Start")
    t_auth = time.time() - t_start
    check("the Safety check found exactly one window per side and enabled Start", flow_log.get("tc_enabled") is True)
    pump(w, lambda: w.relay is not None and not w.running() and (w.result is not None or read("target_received.txt") != n0), 120, confirm=confirms)  # ends on success or on a halt (w.result = reason)
    print("first use result:", w.result)
    t_done = time.time() - t_start
    check("Live with Ask: the text arrived in the fake target after your confirmations", read("target_received.txt") != n0 and len(confirms) >= 1)
    print(f"FLOW first use: decisions={len(decisions)} {decisions} confirms={confirms} discovery_ready={t_disc:.1f}s authorized={t_auth:.1f}s transfer_done={t_done:.1f}s")
    pid1 = w.profile["id"]; p1 = profiles.load(home1, pid1); p1["name"] = "Chat to Target"; profiles.save(home1, p1)
    check("the connection is remembered with its last use; it is not marked as permanent Live authorization", (p1.get("last_ok") or {}).get("mode") == "live" and "authorized" not in json.dumps(p1))
    w.close() if not w.running() else None
    print("--- 16) Returning user: relaunch, reopen the saved connection, revalidate, preview, authorize, transfer")
    open(f"{LOGS}/chat_say.txt", "w").write("Second message from the generic chat window for the returning-user run, long enough.")  # new source text, else the duplicate guard rightly halts
    t_say = time.time()
    while os.path.exists(f"{LOGS}/chat_say.txt") and time.time() - t_say < 10: time.sleep(0.2)
    t_start = time.time(); decisions = []
    root2, w = window(home1, pid1)
    check("reopen: nothing starts by itself", w.relay is None and not w.running())
    check("reopen: no success indicator before checking the saved windows",
          w.l_status.cget("text") == "No relay running." and w.ic_status.icon == "idle")
    pump(w, lambda: isinstance(w.disc["a"], dict) and isinstance(w.disc["b"], dict), 30)
    check("reopen: both windows found again and rechecked (read-only)", w.side_state("a") == "ready" and w.side_state("b") == "ready" and w.primary_key == "preview")
    w.primary_action(); decisions.append("preview")
    pump(w, lambda: w.previewed is not None and not w.running(), 30)
    n0 = read("target_received.txt"); confirms = []
    w.result = None; w.primary_action(); decisions += ["Start Live", "Safety check: Start"]
    pump(w, lambda: w.relay is not None and not w.running() and (w.result is not None or read("target_received.txt") != n0), 120, confirm=confirms)
    print("returning result:", w.result)
    check("returning user: transfer done after revalidation, preview and authorization", read("target_received.txt") != n0)
    check("returning user: Ask is still on (you never turned it off), so the paste and the Enter were confirmed", confirms[:2] == ["paste", "send"])
    print(f"FLOW returning: decisions={len(decisions)} confirms={confirms} total={time.time() - t_start:.1f}s")
    print("--- 17) Negatives on the home screen (fake windows)")
    w.window_chosen("b", hit("RelayFake-Chat"), "list"); w.root.update()
    check("the same window can't be both ends", profiles.load(home1, pid1)["b"]["window"]["title_regex"] == ["^RelayFake\\-Target$"])
    w.previewed = (w.conn_key(), True, []); w.window_chosen("b", hit("RelayFake-Source"), "list")
    check("a different target after the preview drops the preview and turns Ask on", w.previewed is None and w.ask is True)
    n_drop0 = open(w.cfg["paths"]["log"], encoding="utf-8", errors="replace").read().count("earlier window choice was dropped") if os.path.exists(w.cfg["paths"]["log"]) else 0
    w.discover("b", hit("RelayFake-Target")); w.discover("b", hit("RelayFake-Source"))
    logf = lambda: open(w.cfg["paths"]["log"], encoding="utf-8", errors="replace").read() if os.path.exists(w.cfg["paths"]["log"]) else ""  # one GUI per process normally; a 2nd window in this process has no log bridge, so read the file
    pump(w, lambda: isinstance(w.disc["b"], dict) and logf().count("earlier window choice was dropped") > n_drop0, 30)
    check("a slow discovery for the earlier window is dropped (stale result not applied)", logf().count("earlier window choice was dropped") > n_drop0)
    pa = profiles.load(home1, pid1); pa["a"]["window"]["title_regex"] = ["^RelayFake-(Source|Chat)$"]; profiles.save(home1, pa)
    w.reload_profiles(pid1); w.profile_changed(); pump(w, lambda: w.hits["a"] is not None and w.disc["a"] != "discovering", 20)
    check("two matching windows: CPR asks which, Start stays off", w.side_state("a") == "multi" and not w.b_start.enabled)
    w.close()
finally:
    open(f"{LOGS}/quit.flag", "w").close(); time.sleep(1.5); ps.kill()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
