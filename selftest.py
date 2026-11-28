"""Harmless end-to-end test: runs the REAL relay code (--live) against fake windows with profiles written to a temp dir.
Fake windows: RelayFake-Source / RelayFake-Target (labelled box + last Copy button) and RelayFake-Chat (generic text window).
Never touches any real app. Overwrites the clipboard while it runs. Usage: python selftest.py"""
import copy, hashlib, json, os, shutil, subprocess, sys, time
import detect, profiles, uia

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
LOGS = "logs_selftest"; shutil.rmtree(LOGS, ignore_errors=True); os.makedirs(LOGS)

cfg = json.load(open("config.json"))
cfg["pixel_check"] = False
cfg["uia"]["min_elements"] = 0
cfg["poll_interval_s"] = 0.5
cfg["waits"].update(busy_start_timeout_s=20, stable_polls=2, a_timeout_s=60, b_timeout_s=60)
cfg["safety"].update(max_rounds=2)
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
def prof(pid, a, b, direction, must="", ba=""):
    p = profiles.normalize(dict(id=pid, name=pid, tested=False, direction=direction, a=a, b=b, a_to_b=dict(must_match=must), b_to_a=dict(must_match=ba)))
    assert not profiles.validate(p), profiles.validate(p)
    json.dump(p, open(f"{LOGS}/{pid}.json", "w"), indent=1)
prof("default_fake", source, target, "two_way", must="Step")
prof("onewaygen", chat, target, "one_way")
prof("twowaygen", chat, target, "two_way")
prof("guardprof", chat, target, "one_way", must="^NEVERMATCH$")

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
    json.dump({"default_fake:b": hashlib.sha1(txt.strip().encode()).hexdigest()}, open(f"{LOGS}/state.json", "w"))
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
    out = relay("onewaygen", "--live", "--max-rounds", "1"); print(out[-900:])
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
finally:
    open(f"{LOGS}/quit.flag", "w").close(); time.sleep(1.5); ps.kill()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
