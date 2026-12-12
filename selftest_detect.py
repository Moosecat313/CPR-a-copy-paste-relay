"""Regression test for CPR's own fake windows (never a real app): two-way relay with fast and slow replies,
echo suppression, timeout detection, and OCR-based reply reading.
Usage: python selftest_detect.py"""
import copy, json, os, shutil, subprocess, sys, time
import profiles

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
LOGS = "logs_detect"; shutil.rmtree(LOGS, ignore_errors=True); os.makedirs(LOGS, exist_ok=True)
cfg = json.load(open("config.json"))
cfg["pixel_check"] = False; cfg["uia"]["min_elements"] = 0; cfg["poll_interval_s"] = 0.3
cfg["ocr"]["enabled"] = True
cfg["waits"].update(busy_start_timeout_s=10, stable_polls=2, a_timeout_s=60, b_timeout_s=60,
                    turn_cooldown_s=1.0, settle_auto=True, settle_s=1.0)
cfg["safety"].update(max_rounds=1, autostart_countdown_s=0, pause_on_user_activity=False)
cfg["paths"].update(rounds=f"{LOGS}/rounds", state=f"{LOGS}/state.json")
base = profiles.normalize(profiles.DEFAULT_PROFILE)


def win(ep, title):
    ep = copy.deepcopy(ep)
    ep["window"] = dict(title_regex=[f"^{title}$"], require_exe_contains="", exclude_exe_contains="")
    ep["pixel"]["enabled"] = False; ep["ocr_banner"] = False
    return ep


def check(label, cond):
    global ok; ok &= bool(cond); print(("PASS " if cond else "FAIL ") + label)


def read(name, d=LOGS):
    f = os.path.join(d, name)
    return open(f, encoding="utf-8").read() if os.path.exists(f) else ""


def relay(profile_file, cfg_file):
    subprocess.run([sys.executable, "relay.py", "--cli", "--config", cfg_file,
                    "--profile", profile_file, "--autostart", "--live"],
                   capture_output=True, text=True, timeout=240)


def start(title, d, *extra):
    return subprocess.Popen(
        ["powershell", "-STA", "-NoProfile", "-File", "selftest/stream_chat.ps1",
         "-Dir", d, "-Title", title, *extra])


def stop(procs, dirs):
    for d in dirs:
        open(os.path.join(d, "quit.flag"), "w").write("1")
    time.sleep(1.5)
    for pr in procs:
        try:
            pr.wait(5)
        except Exception:
            pr.kill()
    for d in dirs:
        try:
            os.remove(os.path.join(d, "quit.flag"))
        except OSError:
            pass


ok = True

# ---- Case 1: two-way, fast reply (the timing race) ----
FA = os.path.join(LOGS, "fa"); FB = os.path.join(LOGS, "fb")
os.makedirs(FA, exist_ok=True); os.makedirs(FB, exist_ok=True)
cfg1 = copy.deepcopy(cfg)
cfg1["paths"]["log"] = f"{LOGS}/relay_case1.log"
cfg1["paths"]["state"] = f"{LOGS}/state_case1.json"
cfg1["safety"]["max_rounds"] = 1
cfg1["waits"]["busy_start_timeout_s"] = 12
json.dump(cfg1, open(f"{LOGS}/config_case1.json", "w"), indent=1)

src1 = win(base["a"], "RelayFake-DetA")
src1["composer"]["edit_name"] = ""
src1["copy"].update(mode="last_text", min_chars=20)
src1["busy"].update(method="pixel", stop_button_regex="^Stop generating$")
tgt1 = win(base["b"], "RelayFake-DetB")
tgt1["composer"]["edit_name"] = ""
tgt1["copy"].update(mode="last_text", min_chars=20)
tgt1["busy"].update(method="pixel", stop_button_regex="^Stop generating$")
prof1 = profiles.normalize(dict(
    id="race", name="race", tested=False, direction="two_way",
    a=src1, b=tgt1, a_to_b=dict(must_match=""), b_to_a=dict(must_match=""), wait_for_me=False))
assert not profiles.validate(prof1), profiles.validate(prof1)
json.dump(prof1, open(f"{LOGS}/profile_case1.json", "w"), indent=1)

procs1 = []
try:
    procs1.append(start("RelayFake-DetA", FA, "-AutoReplyMs", "300"))
    procs1.append(start("RelayFake-DetB", FB, "-AutoReplyMs", "300"))
    time.sleep(7)
    R1 = ("Hello from window A. This is the first finished reply that CPR must carry over "
          "to window B. END-OF-REPLY")
    open(os.path.join(FA, "stream_pause_ms.txt"), "w").write("300")
    open(os.path.join(FA, "stream_go.txt"), "w", encoding="utf-8").write(R1)
    time.sleep(6)
    relay(f"{LOGS}/profile_case1.json", f"{LOGS}/config_case1.json")
    check("A's reply arrived in B", R1[:40] in read("stream_received.txt", FB))
    check("B's fast reply was relayed back to A (no timeout)",
          "Reply 1 from RelayFake-DetB" in read("stream_received.txt", FA))
    check("CPR never sent A its own message back (echo)",
          R1[:40] not in read("stream_received.txt", FA))
    check("no timeout in the log", "timeout waiting" not in read("relay_case1.log"))
finally:
    stop(procs1, [FA, FB])

# ---- Case 2: two-way, slow reply after the echo ----
FA2 = os.path.join(LOGS, "fa2"); FB2 = os.path.join(LOGS, "fb2")
os.makedirs(FA2, exist_ok=True); os.makedirs(FB2, exist_ok=True)
cfg2 = copy.deepcopy(cfg)
cfg2["paths"]["log"] = f"{LOGS}/relay_case2.log"
cfg2["paths"]["state"] = f"{LOGS}/state_case2.json"
cfg2["safety"]["max_rounds"] = 1
cfg2["waits"]["busy_start_timeout_s"] = 12
json.dump(cfg2, open(f"{LOGS}/config_case2.json", "w"), indent=1)

src2 = win(base["a"], "RelayFake-DetA2")
src2["composer"]["edit_name"] = ""
src2["copy"].update(mode="last_text", min_chars=20)
src2["busy"].update(method="pixel", stop_button_regex="^Stop generating$")
tgt2 = win(base["b"], "RelayFake-DetB2")
tgt2["composer"]["edit_name"] = ""
tgt2["copy"].update(mode="last_text", min_chars=20)
tgt2["busy"].update(method="pixel", stop_button_regex="^Stop generating$")
prof2 = profiles.normalize(dict(
    id="race2", name="race2", tested=False, direction="two_way",
    a=src2, b=tgt2, a_to_b=dict(must_match=""), b_to_a=dict(must_match=""), wait_for_me=False))
assert not profiles.validate(prof2), profiles.validate(prof2)
json.dump(prof2, open(f"{LOGS}/profile_case2.json", "w"), indent=1)

procs2 = []
try:
    procs2.append(start("RelayFake-DetA2", FA2, "-AutoReplyMs", "300"))
    procs2.append(start("RelayFake-DetB2", FB2, "-AutoReplyMs", "3500"))
    time.sleep(7)
    R2 = ("Hello from window A. This is the first finished reply that CPR must carry over "
          "to window B. END-OF-REPLY")
    open(os.path.join(FA2, "stream_pause_ms.txt"), "w").write("300")
    open(os.path.join(FA2, "stream_go.txt"), "w", encoding="utf-8").write(R2)
    time.sleep(6)
    relay(f"{LOGS}/profile_case2.json", f"{LOGS}/config_case2.json")
    check("A's reply arrived in B", R2[:40] in read("stream_received.txt", FB2))
    check("B's slow reply was relayed back to A (no timeout)",
          "Reply 1 from RelayFake-DetB2" in read("stream_received.txt", FA2))
    check("CPR never sent A its own message back (echo)",
          R2[:40] not in read("stream_received.txt", FA2))
    check("no timeout in the log", "timeout waiting" not in read("relay_case2.log"))
finally:
    stop(procs2, [FA2, FB2])

# ---- Case 3: reply read as an image (OCR, spot reading) ----
FP = os.path.join(LOGS, "fp"); os.makedirs(FP, exist_ok=True)
FAKE = "logs_selftest"; os.makedirs(FAKE, exist_ok=True)
tgt_file = os.path.join(FAKE, "target_received.txt")
if os.path.exists(tgt_file):
    os.remove(tgt_file)
cfg3 = copy.deepcopy(cfg)
cfg3["paths"]["log"] = f"{LOGS}/relay_case3.log"
cfg3["paths"]["state"] = f"{LOGS}/state_case3.json"
cfg3["safety"]["max_rounds"] = 1
cfg3["ocr"]["engine"] = "bundled"
json.dump(cfg3, open(f"{LOGS}/config_case3.json", "w"), indent=1)

src3 = win(base["a"], "RelayFake-DetP")
src3["composer"]["edit_name"] = ""
src3["copy"].update(mode="ocr", min_chars=20)
src3["copy"]["ocr_region"] = [0.0, 0.2, 1.0, 0.66]          # the painted reply panel (not the search box above it)
src3["busy"].update(method="text_stable", text_stable_s=1.0, stop_button_regex="")
tgt3 = win(base["b"], "RelayFake-Target")
prof3 = profiles.normalize(dict(
    id="ocr3", name="ocr3", tested=False, direction="one_way",
    a=src3, b=tgt3, a_to_b=dict(must_match=""), b_to_a=dict(must_match=""), wait_for_me=False))
assert not profiles.validate(prof3), profiles.validate(prof3)
json.dump(prof3, open(f"{LOGS}/profile_case3.json", "w"), indent=1)

procs3 = []
try:
    procs3.append(start("RelayFake-DetP", FP, "-Paint"))
    procs3.append(subprocess.Popen(
        ["powershell", "-STA", "-NoProfile", "-File", "selftest/fake_apps.ps1"]))
    time.sleep(7)
    R3 = ("The painted reply has no accessible text, so CPR reads it as an image. "
          "The finished answer ends here: DONE-READING")
    open(os.path.join(FP, "stream_pause_ms.txt"), "w").write("1600")
    open(os.path.join(FP, "stream_go.txt"), "w", encoding="utf-8").write(R3)
    time.sleep(1.5)
    relay(f"{LOGS}/profile_case3.json", f"{LOGS}/config_case3.json")
    got = read("target_received.txt", FAKE)
    check("the painted reply was read and relayed",
          "painted reply" in got and "DONE" in got)
    check("the bundled OCR engine was used", "bundled" in read("relay_case3.log"))
    check("spot OCR reused unchanged parts", "unchanged reused" in read("relay_case3.log"))
    settle_path = os.path.join(LOGS, "settle.json")
    settle_ok = False
    if os.path.exists(settle_path):
        sj = json.load(open(settle_path))
        for v in sj.values():
            if isinstance(v, list) and any(isinstance(x, (int, float)) and x >= 1.2 for x in v):
                settle_ok = True
                break
    check("the mid-reply pause was learned for the settle wait", settle_ok)
finally:
    stop(procs3, [FP, FAKE])

# ---- Case 4: spot reading on a painted window: while a reply grows, the finished paragraph is not read again
import detect, ocrengine, spotocr  # noqa: E402
FS = os.path.join(LOGS, "fs"); os.makedirs(FS, exist_ok=True)
procs4 = []
try:
    procs4.append(start("RelayFake-DetS", FS, "-Paint"))
    time.sleep(7)
    P1 = "The first paragraph is finished early and never changes again while the rest of the reply is written."
    P2 = ("The second paragraph keeps growing for several seconds, so it is the only part that has to be read again. " * 3).strip()
    open(os.path.join(FS, "stream_pause_ms.txt"), "w").write("100")
    open(os.path.join(FS, "stream_go.txt"), "w", encoding="utf-8").write(P1 + "\n\n" + P2)
    hw = detect.find_window(dict(title_regex=["^RelayFake-DetS$"]))[0]
    def area():
        img = detect.capture(hw); return img.crop(0, int(img.h * 0.2), img.w, int(img.h * 0.66))
    read_ocr = ocrengine.reader({"engine": "bundled"})
    sp = spotocr.SpotReader(read_ocr)
    time.sleep(8)                                            # P1 done, P2 still streaming
    sp.read(area()); c1, r1 = sp.stats["calls"], sp.stats["reused"]
    time.sleep(2)
    a2 = area(); t0 = time.perf_counter(); sp.read(a2); t_spot = time.perf_counter() - t0
    t0 = time.perf_counter(); full = read_ocr(a2); t_full = time.perf_counter() - t0
    print(f"spot read {t_spot * 1000:.0f} ms vs whole area {t_full * 1000:.0f} ms; stats {sp.stats}")
    check("spot reading: the finished paragraph was reused, only the growing part was read again",
          sp.stats["reused"] > r1 and sp.stats["calls"] == c1 + 1)
    time.sleep(10)
    a3 = area(); txt = sp.text(a3); c3 = sp.stats["calls"]; again = sp.text(a3)
    check("spot reading: an unchanged area is not read again at all", sp.stats["calls"] == c3 and again == txt)
    check("spot reading gives the same text as reading the whole area",
          " ".join(txt.split()) == " ".join(" ".join(t for t, _, _ in read_ocr(a3)).split()))
finally:
    stop(procs4, [FS])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
