r"""CopyPasteRelay v3. Relays between two windows described by a profile (A = source, B = target).
Modes:  --dry-run (default, read-only) | --step (confirm each paste/send with F8) | --live.
F8 = start/pause (or confirm in --step), F9 = stop. Uses UIA (pywinauto) to read/click, pixels as cross-check.
Profiles in profiles\ describe the source and target windows. default_two_way.json is the shipped example; my_relay.json is used when present."""
import argparse, ctypes, ctypes.wintypes as wt, hashlib, json, logging, os, re, sys, threading, time
import detect, profiles, uia
from uia import Halt

# When frozen (PyInstaller onefile), data lives next to the exe or in D:\CopyPasteRelay
# (the dist\ copy should still find the project config/refs/logs). Scripts use this file's folder.
PROJECT_CANDIDATES = [os.environ.get("COPYPASTERELAY_HOME"), r"D:\CopyPasteRelay"]


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def project_dir():
    seen, cands = set(), []
    for c in [app_dir(), os.path.dirname(app_dir()), os.getcwd(), *PROJECT_CANDIDATES]:
        if c:
            c = os.path.abspath(c)
            if c not in seen:
                seen.add(c)
                cands.append(c)
    for c in cands:
        if os.path.isfile(os.path.join(c, "config.json")):
            return c
    return app_dir()


HERE = project_dir()
MOD_NOREPEAT, WM_HOTKEY = 0x4000, 0x0312
VK = {"F8": 0x77, "F9": 0x78}
OTHER = {"a": "b", "b": "a"}


def hotkey_thread(cfg, ev_toggle, ev_stop):
    u = ctypes.windll.user32
    u.RegisterHotKey(None, 1, MOD_NOREPEAT, VK[cfg["hotkeys"]["start_pause"]])
    u.RegisterHotKey(None, 2, MOD_NOREPEAT, VK[cfg["hotkeys"]["stop"]])
    msg = wt.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == WM_HOTKEY:
            (ev_toggle if msg.wParam == 1 else ev_stop).set()


def setup_log(path, console=True, extra=None):
    """Create (once) the 'relay' logger: file handler, optional console handler, optional extra handler (GUI)."""
    log = logging.getLogger("relay")
    if log.handlers:
        return log
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    log.setLevel(logging.INFO)
    handlers = [logging.FileHandler(path, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler())
    if extra is not None:
        handlers.append(extra)
    for h in handlers:
        h.setFormatter(fmt)
        log.addHandler(h)
    return log


class Relay:
    def __init__(self, cfg, mode, log, ev_toggle, ev_stop, paused):
        self.cfg, self.mode, self.log = cfg, mode, log
        self.ev_toggle, self.ev_stop, self.paused = ev_toggle, ev_stop, paused
        self.u, self.w, self.s = cfg["uia"], cfg["waits"], cfg["safety"]
        self.ep, self.profile, self.two_way = cfg["ep"], cfg["profile"], cfg["two_way"]
        self.state_path = cfg["paths"]["state"]
        self.last_sent = json.load(open(self.state_path)) if os.path.exists(self.state_path) else {}
        # read by the GUI (display only)
        self.phase, self.round, self.awaiting, self.last_saved = "idle", 0, None, None
        self.last_look = {}
        self.sig = {}                      # role -> (text signature, time it last changed)

    def nm(self, role):
        return self.ep[role]["name"]

    # ---- control
    def checkpoint(self):
        if self.ev_stop.is_set():
            raise Halt("F9 pressed")
        if self.ev_toggle.is_set():
            self.ev_toggle.clear()
            self.paused = not self.paused
            self.log.info("%s", "PAUSED" if self.paused else "RESUMED")
        while self.paused:
            time.sleep(0.2)
            if self.ev_stop.is_set():
                raise Halt("F9 pressed")
            if self.ev_toggle.is_set():
                self.ev_toggle.clear(); self.paused = False; self.log.info("RESUMED")

    def sleep(self, s):
        end = time.time() + s
        while time.time() < end:
            self.checkpoint(); time.sleep(min(0.2, max(end - time.time(), 0)))

    def confirm(self, what):
        if self.mode != "step":
            return
        self.log.warning("STEP: about to %s. F8 = go, F9 = stop", what)
        self.ev_toggle.clear()
        self.awaiting = what
        try:
            while not self.ev_toggle.is_set():
                if self.ev_stop.is_set():
                    raise Halt("F9 pressed at step prompt")
                time.sleep(0.1)
        finally:
            self.awaiting = None
        self.ev_toggle.clear()
        self.log.info("STEP confirmed")

    # ---- reading (side-effect free)
    def look(self, role):
        ep = self.ep[role]
        found = detect.find_window(ep["window"])
        if not found:
            self.last_look[role] = dict(state="not_found", title="", pix="-", stop=False, banner=None, time=time.time())
            raise Halt(f"{ep['name']} not found")
        hwnd, title = found
        items = uia.snapshot(hwnd, self.u["min_elements"])
        edit = uia.find_edit(items, ep["composer"]["edit_name"])
        stop = uia.stop_button(items, edit, ep["busy"]["stop_button_regex"])
        pix, info, img, btn = "n/a", {}, None, None
        if self.cfg["pixel_check"] and ep["pixel"]["enabled"]:
            img = detect.capture(hwnd)
            pix, info = detect.composer_state(img, dict(idle=ep["pixel"]["idle_ref"], busy=ep["pixel"]["busy_ref"]), self.cfg)
            btn = dict(cx=info["btn"][0], cy=info["btn"][1], r=info["btn"][2]) if "btn" in info else None
        # text-stability signal (generic 'done' fallback): changed text = still busy
        sig, now = uia.text_signature(items, edit), time.time()
        poll = self.cfg["poll_interval_s"]
        prev = self.sig.get(role)
        if prev is None:
            self.sig[role] = (sig, now - ep["busy"]["text_stable_polls"] * poll)   # first sight counts as already stable
        elif prev[0] != sig:
            self.sig[role] = (sig, now)
        stable_for = now - self.sig[role][1]
        if edit is None:
            state = "unknown"
        elif pix == "busy" or stop:
            state = "busy"
        elif ep["busy"]["method"] == "text_stable":
            state = "done" if stable_for >= ep["busy"]["text_stable_polls"] * poll else "busy"
        else:
            state = "done" if pix in ("done", "n/a") else "unknown"
        banner = uia.current_banner(items, edit, self.u["banner_max_gap_px"], ep["stop_text"],
                                    (ep["copy"]["button"], ep["copy"]["user_msg_copy"]))
        if not banner and ep["stop_text"] and ep["ocr_banner"] and img is not None and self.cfg["ocr"]["enabled"]:
            banner = detect.banner_ocr(img, btn, self.cfg, ep["stop_text"])["banner"]
        self.last_look[role] = dict(state=state, title=title, pix=pix, stop=bool(stop), banner=banner, time=now,
                                    composer_empty=not (edit and uia.edit_text(edit)), sig=sig)
        return dict(name=role, hwnd=hwnd, title=title, items=items, edit=edit, state=state, pix=pix,
                    stop=stop, banner=banner, info=info, sig=sig)

    def guard(self, have=None):
        """Hard stop if any endpoint shows a CURRENT stop-text banner (e.g. a usage-limit banner)."""
        for role in ("a", "b"):
            if not self.ep[role]["stop_text"]:
                continue
            r = have if have and have["name"] == role else self.look(role)
            if r["banner"]:
                raise Halt(f"{self.nm(role)} stop text: {r['banner']!r}")

    def wait_state(self, role, want, timeout, stable):
        t0, streak, last = time.time(), 0, None
        self.log.info("waiting for %s = %s (timeout %ss)", self.nm(role), want, int(timeout))
        while True:
            self.checkpoint()
            r = self.look(role)
            self.guard(r)
            if r["state"] != last:
                self.log.info("  %s state: %s (pixel=%s, stop_btn=%s)", self.nm(role), r["state"], r["pix"], bool(r["stop"]))
                last = r["state"]
            streak = streak + 1 if r["state"] == want else 0
            if streak >= stable:
                return r
            if time.time() - t0 > timeout:
                raise Halt(f"timeout waiting for {self.nm(role)} to become {want}")
            self.sleep(self.cfg["poll_interval_s"])

    def wait_changed(self, role, timeout):
        """One-way loops: wait until the source shows new text (its signature changes)."""
        t0, base = time.time(), self.look(role)["sig"]
        self.log.info("waiting for new text in %s (timeout %ss)", self.nm(role), int(timeout))
        while True:
            self.checkpoint()
            r = self.look(role); self.guard(r)
            if r["sig"] != base:
                return r
            if time.time() - t0 > timeout:
                raise Halt(f"timeout waiting for new text in {self.nm(role)}")
            self.sleep(self.cfg["poll_interval_s"])

    # ---- actions
    def check_text(self, src, dest, text):
        if not text.strip():
            raise Halt("text to send is empty")
        if len(text) > self.s["max_chars"]:
            raise Halt(f"text too long ({len(text)} chars)")
        rx = self.profile["a_to_b" if dest == "b" else "b_to_a"]["must_match"]
        if rx and not re.search(rx, text[:300]):
            raise Halt(f"text for {self.nm(dest)} does not match /{rx}/ - not the expected kind of message?")
        h = hashlib.sha1(text.strip().encode("utf-8")).hexdigest()
        key = f"{self.profile['id']}:{dest}"
        if self.last_sent.get(key) == h:
            raise Halt(f"same text would be sent to {self.nm(dest)} twice in a row")
        return h, key

    def pick_source_text(self, src, r):
        """Return the text to relay from `src`, using its copy mode (Copy button via clipboard, or UIA text)."""
        cp = self.ep[src]["copy"]
        if cp["mode"] == "last_text":
            text, why = uia.last_text(r["items"], r["edit"], cp)
            if text is None:
                raise Halt(f"{self.nm(src)}: {why}")
            self.log.info("ACTION read text from %s via UIA (%s)", self.nm(src), why)
            return text
        item, why = (uia.last_writing_copy if cp["mode"] == "after_label" else uia.last_reply_copy)(r["items"], cp)
        if item is None:
            raise Halt(f"{self.nm(src)}: {why}")
        self.log.info("ACTION copy from %s: %s", self.nm(src), item)
        return uia.copy_via(item, r["hwnd"], self.w["copy_wait_s"], self.u["copy_click_fallback"], self.log)

    def transfer(self, src, dest, rnd):
        """Take text from src, paste + Enter into dest."""
        r = self.look(src)
        text = self.pick_source_text(src, r)
        digest, key = self.check_text(src, dest, text)
        os.makedirs(self.cfg["paths"]["rounds"], exist_ok=True)
        path = os.path.join(self.cfg["paths"]["rounds"], f"{time.strftime('%Y%m%d-%H%M%S')}_r{rnd}_to_{profiles.slug(self.nm(dest))}.txt")
        open(path, "w", encoding="utf-8").write(text)
        self.last_saved = path
        self.log.info("  took %d chars, saved to %s; first line: %r", len(text), path, text.strip().splitlines()[0][:100])
        d = self.look(dest)
        if d["state"] == "busy":
            raise Halt(f"{self.nm(dest)} is busy; refusing to paste")
        self.guard()
        spec = self.ep[dest]
        find = lambda: uia.find_edit(uia.snapshot(d["hwnd"], self.u["min_elements"]), spec["composer"]["edit_name"])
        nonempty = None
        if self.cfg["pixel_check"] and spec["pixel"]["enabled"]:
            nonempty = lambda: self.look(dest)["info"].get("idle_score", 1) < self.cfg["button"]["idle_template_threshold"]
        self.log.info("ACTION paste into %s", self.nm(dest))
        uia.paste_text(d["hwnd"], find, text, self.u, self.log, self.confirm, nonempty)
        self.log.info("ACTION send Enter in %s", self.nm(dest))
        uia.send_enter(d["hwnd"], find, self.u, self.log, self.confirm)
        self.last_sent[key] = digest
        json.dump(self.last_sent, open(self.state_path, "w"))

    def run_loop(self, start_at):
        rounds, w = self.s["max_rounds"], self.w
        ta, tb = w.get("a_timeout_s", 1800), w.get("b_timeout_s", 14400)
        for n in range(1, rounds + 1):
            self.log.info("===== round %d/%d (%s, %s) =====", n, rounds, self.mode, "two-way" if self.two_way else "one-way")
            self.round = n
            if not (n == 1 and start_at == "b" and self.two_way):
                self.phase = "wait_a"
                self.wait_state("a", "done", ta, w["stable_polls"])
                self.phase = "to_b"
                self.transfer("a", "b", n)
                if self.two_way:
                    self.phase = "b_start"
                    self.wait_state("b", "busy", w["busy_start_timeout_s"], 1)
            if self.two_way:
                self.phase = "wait_b"
                self.wait_state("b", "done", tb, w["stable_polls"])
                self.phase = "to_a"
                self.transfer("b", "a", n)
                self.phase = "a_start"
                self.wait_state("a", "busy", w["busy_start_timeout_s"], 1)
            elif n < rounds:
                self.phase = "a_change"
                self.wait_changed("a", ta)
        self.phase = "finished"
        self.log.info("max_rounds (%d) reached - stopping.", rounds)

    # ---- dry run
    def rehearse(self):
        """Resolve every target read-only and say what the live loop would do. Touches nothing."""
        L = self.log
        L.info("DRY-RUN rehearsal for profile '%s' (nothing is clicked, copied, pasted or typed)", self.profile["name"])
        self.phase = "watching"
        looks = {}
        for r in ("a", "b"):
            try:
                looks[r] = self.look(r)
            except Halt as e:
                L.warning("%s - will keep watching and pick it up when it appears", e)
        for role, r in looks.items():
            L.info("%s %r: state=%s pixel=%s stop_btn=%s composer=%s empty=%s", self.nm(role), r["title"], r["state"],
                   r["pix"], r["stop"], r["edit"], not (r["edit"] and uia.edit_text(r["edit"])))
            if self.ep[role]["stop_text"]:
                L.info("%s current stop-text banner: %s", self.nm(role), r["banner"] or "none")
            cp, items = self.ep[role]["copy"], r["items"]
            if cp["mode"] == "last_text":
                t, why = uia.last_text(items, r["edit"], cp); desc = f"UIA text ({why})" if t else f"-- nothing now: {why}"
            else:
                item, why = (uia.last_writing_copy if cp["mode"] == "after_label" else uia.last_reply_copy)(items, cp)
                desc = str(item) if item else f"-- nothing now: {why}"
            L.info("WOULD take text from %s via %s", self.nm(role), desc)
        if len(looks) == 2:
            L.info("WOULD paste into %s Edit %s then Enter%s", self.nm("b"), looks["b"]["edit"],
                   f"; into {self.nm('a')} Edit {looks['a']['edit']} then Enter" if self.two_way else " (one-way profile)")

    def watch(self, seconds):
        t0, last = time.time(), {}
        while not (seconds and time.time() - t0 > seconds):
            self.checkpoint()
            now = {}
            for role in ("a", "b"):
                try:
                    now[role] = self.look(role)
                except Halt as e:
                    self.log.error("%s", e)
            for role, r in now.items():
                key = (r["state"], bool(r["banner"]))
                if last.get(role) != key:
                    self.log.info("CHANGE %s=%s pixel=%s stop_btn=%s banner=%s", self.nm(role), r["state"].upper(), r["pix"], bool(r["stop"]), r["banner"] or "-")
                    if last.get(role, ("",))[0] == "busy" and r["state"] == "done":
                        self.log.info("%s finished. WOULD run the next transfer now.", self.nm(role))
                    if r["banner"]:
                        self.log.critical("WOULD HARD STOP: %s stop text", self.nm(role))
                    last[role] = key
            self.sleep(self.cfg["poll_interval_s"])


def run_session(relay, start_at, seconds=0):
    """Run one session in the current thread (CLI or GUI worker). Returns None, or the HALT reason."""
    log = relay.log
    reason = None
    try:
        relay.checkpoint()
        if relay.mode == "dry-run":
            relay.rehearse()
            relay.watch(seconds)
        else:
            relay.run_loop(start_at)
    except Halt as e:
        reason = str(e)
        log.critical("HALT: %s", e)
    except Exception as e:
        reason = f"unexpected error: {e!r}"
        log.exception("unexpected error - halting")
    relay.phase = "idle"
    log.info("Stopped.")
    return reason


def load_cfg(path, max_rounds=None, profile=None, home=None):
    """config.json + a profile (name in profiles\\, or a path to a .json file, or an already-loaded dict)."""
    cfg = json.load(open(path))
    if max_rounds:
        cfg["safety"]["max_rounds"] = max_rounds
    p = profile if isinstance(profile, dict) else profiles.load(home or HERE, profile or profiles.preferred_id(home or HERE))
    return profiles.compile_cfg(cfg, p)


def resolve_role(token, cfg):
    """--start-at accepts a|b|source|target or an endpoint display name."""
    t = (token or "a").lower()
    if t in ("a", "source"): return "a"
    if t in ("b", "target"): return "b"
    for r in ("a", "b"):
        if cfg["ep"][r]["name"].lower() == t:
            return r
    return "a"


def attach_console():
    """The exe is a windowed GUI app; --cli gets its own console window for text output."""
    if getattr(sys, "frozen", False):
        k = ctypes.windll.kernel32
        if not k.AttachConsole(-1):
            k.AllocConsole()
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1)
        sys.stderr = sys.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="default: read-only rehearsal + state watcher")
    g.add_argument("--step", action="store_true", help="live, but F8 confirms every paste and every Enter")
    g.add_argument("--live", action="store_true", help="fully automatic")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--profile", default=None, help="profile name in profiles\\ or a path to a .json (default: my_relay if present, else default_two_way)")
    ap.add_argument("--start-at", default="a", help="a | b | source | target | an endpoint display name")
    ap.add_argument("--max-rounds", type=int, help="override safety.max_rounds")
    ap.add_argument("--autostart", action="store_true", help="GUI: start immediately; CLI: don't wait for F8")
    ap.add_argument("--seconds", type=float, default=0, help="dry-run: stop watching after N seconds")
    ap.add_argument("--cli", action="store_true", help="text mode in a console instead of the GUI")
    ap.add_argument("--screenshot", help="GUI: save a PNG of the window after --seconds (default 6) and exit")
    a = ap.parse_args()
    if sys.stdout is None:  # windowed exe has no console streams
        sys.stdout = sys.stderr = open(os.devnull, "w")
    os.chdir(HERE)
    a.profile = a.profile or profiles.preferred_id(HERE)
    mode = "live" if a.live else "step" if a.step else "dry-run"
    if not a.cli:
        import gui
        return gui.run(a, mode, HERE)
    attach_console()
    cfg = load_cfg(a.config, a.max_rounds, a.profile)
    log = setup_log(cfg["paths"]["log"])
    log.info("project dir: %s  (frozen=%s)  profile: %s", HERE, getattr(sys, "frozen", False), cfg["profile"]["name"])
    os.makedirs(os.path.dirname(cfg["paths"]["state"]), exist_ok=True)
    ev_toggle, ev_stop = threading.Event(), threading.Event()
    threading.Thread(target=hotkey_thread, args=(cfg, ev_toggle, ev_stop), daemon=True).start()
    relay = Relay(cfg, mode, log, ev_toggle, ev_stop, paused=not a.autostart)
    start_at = resolve_role(a.start_at, cfg)
    log.info("MODE=%s start_at=%s max_rounds=%d. %s", mode, start_at, cfg["safety"]["max_rounds"],
             "Running." if a.autostart else "Paused - F8 to start, F9 to stop.")
    run_session(relay, start_at, a.seconds)


if __name__ == "__main__":
    main()
