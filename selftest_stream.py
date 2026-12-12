"""Chat-box regression test on CPR's own fake windows (never a real app): a reply streamed in small chunks with a pause
in the middle must be taken only when it is complete, the chat box must be found without a name (a Search box at the
top never wins), and the same reply must not be sent twice. Runs the real relay (--live) into RelayFake-Target.
Usage: python selftest_stream.py"""
import copy, json, os, shutil, subprocess, sys, time
import profiles, uia, detect

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
LOGS = "logs_stream"; shutil.rmtree(LOGS, ignore_errors=True); os.makedirs(LOGS)
cfg = json.load(open("config.json"))
cfg["pixel_check"] = False; cfg["uia"]["min_elements"] = 0; cfg["poll_interval_s"] = 0.3; cfg["ocr"]["enabled"] = False
cfg["waits"].update(busy_start_timeout_s=10, stable_polls=2, a_timeout_s=60, b_timeout_s=60, settle_s=1.0)
cfg["safety"].update(max_rounds=1, autostart_countdown_s=0, pause_on_user_activity=False)
cfg["paths"].update(log=f"{LOGS}/relay.log", rounds=f"{LOGS}/rounds", state=f"{LOGS}/state.json")
json.dump(cfg, open(f"{LOGS}/config.json", "w"), indent=1)
base = profiles.normalize(profiles.DEFAULT_PROFILE)
def win(ep, title):
    ep = copy.deepcopy(ep); ep["window"] = dict(title_regex=[f"^{title}$"], require_exe_contains="", exclude_exe_contains="")
    ep["pixel"]["enabled"] = False; ep["ocr_banner"] = False; return ep
src = win(base["a"], "RelayFake-Stream"); src.update(name="Stream", subtitle="streaming fake")
src["composer"]["edit_name"] = ""                                  # find the chat box by position
src["copy"].update(mode="last_text", min_chars=20)
src["busy"].update(method="text_stable", text_stable_s=1.0, stop_button_regex="")   # text only: no Stop-button hint
p = profiles.normalize(dict(id="streamprof", name="streamprof", tested=False, direction="one_way", a=src, b=win(base["b"], "RelayFake-Target"),
                            a_to_b=dict(must_match=""), b_to_a=dict(must_match=""), wait_for_me=False))
assert not profiles.validate(p), profiles.validate(p)
json.dump(p, open(f"{LOGS}/streamprof.json", "w"), indent=1)

ok = True
def check(label, cond):
    global ok; ok &= bool(cond); print(("PASS " if cond else "FAIL ") + label)
def read(name, d=LOGS):
    f = os.path.join(d, name); return open(f, encoding="utf-8").read() if os.path.exists(f) else ""
def relay():
    r = subprocess.run([sys.executable, "relay.py", "--cli", "--config", f"{LOGS}/config.json", "--profile", f"{LOGS}/streamprof.json",
                        "--autostart", "--live"], capture_output=True, text=True, timeout=180)
    return r.stdout + r.stderr

FAKE = "logs_selftest"; os.makedirs(FAKE, exist_ok=True)
for f in ("quit.flag", "stream_done.txt", "target_received.txt"):
    if os.path.exists(os.path.join(FAKE, f)): os.remove(os.path.join(FAKE, f))
procs = [subprocess.Popen(["powershell", "-STA", "-NoProfile", "-File", "selftest/stream_chat.ps1", "-Dir", FAKE]),
         subprocess.Popen(["powershell", "-STA", "-NoProfile", "-File", "selftest/fake_apps.ps1"])]
time.sleep(7)
try:
    hw = detect.find_window(dict(title_regex=["^RelayFake-Stream$"]))
    box = uia.find_edit(uia.snapshot(hw[0], 0), "") if hw else None
    check("the chat box is found by position: the bottom Message box, not the Search box at the top", box is not None and box.name == "Message")
    reply = ("Here is the finished answer from the streaming fake. It arrives in small pieces with a long pause in the "
             "middle, and CPR must wait for the whole reply before it copies anything. END-OF-REPLY")
    open(os.path.join(FAKE, "stream_pause_ms.txt"), "w").write("1600")
    open(os.path.join(FAKE, "stream_go.txt"), "w", encoding="utf-8").write(reply)
    time.sleep(1.5)                                                  # start while the reply is still streaming
    out = relay()
    got = read("target_received.txt", FAKE)
    print("received:", repr(got[-80:]))
    check("the streamed reply was taken only once it was complete (it ends with END-OF-REPLY)", "END-OF-REPLY" in got and reply[:30] in got)
    check("the pause in the middle of the reply was noticed (log says it was still writing, or waited it out)",
          "still writing" in read("relay.log") or "state: busy" in read("relay.log"))
    n0 = got.count("END-OF-REPLY")
    out2 = relay()
    check("running again on the same reply sends nothing twice (same-text check)", read("target_received.txt", FAKE).count("END-OF-REPLY") == n0 and "same text" in out2)
finally:
    open(os.path.join(FAKE, "quit.flag"), "w").write("1"); time.sleep(1.5)
    for pr in procs:
        try: pr.wait(5)
        except Exception: pr.kill()
    try: os.remove(os.path.join(FAKE, "quit.flag"))
    except OSError: pass
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
