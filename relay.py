r"""CPR - Copy-Paste Relay. Relays between two windows described by a profile (A = source, B = target).
Modes:  --dry-run (default, read-only) | --live (copies and pastes by itself) | --live --ask (you confirm each paste
and each Enter; --step is an alias for it). While a run waits for you (paused, or a hand-off), Continue goes on.
Hotkeys (config.json "hotkeys"): stop (F9) and pause (F8) are registered only while a run is active; confirm /
Continue (F7) only while a prompt or a hand-off is waiting, or the run is paused. Uses UI Automation (comtypes) to read/click, pixels as a cross-check.
Profiles in profiles\ describe the source and target windows. default_two_way.json is the shipped example; my_relay.json is used when present."""
import argparse, ctypes, hashlib, json, logging, logging.handlers, os, re, sys, threading, time
import config_fallback, detect, guards, hotkeys, ocrengine, profiles, settle, spotocr, turns, uia
from uia import Halt, Skip
from version import __version__

# When frozen (PyInstaller onefile), data lives next to the exe (or its parent folder, for a dist\ build).
# COPYPASTERELAY_HOME overrides. Scripts use this file's folder.
PROJECT_CANDIDATES = [os.environ.get("COPYPASTERELAY_HOME")]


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
OTHER = {"a": "b", "b": "a"}


def text_digest(text):
    """Fingerprint for the same-text check: line endings and runs of spaces don't make a text 'different'."""
    return hashlib.sha1(re.sub(r"\s+", " ", text).strip().encode("utf-8"), usedforsecurity=False).hexdigest()


def _legacy_digest(text):                      # 0.8 state files: sha1 of the stripped text
    return hashlib.sha1(text.strip().encode("utf-8"), usedforsecurity=False).hexdigest()


def load_state(path):
    """The last-sent fingerprints; an unreadable file (cut off by a crash) starts empty instead of failing."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(path, data):
    """Write via a temporary file and a rename, so a crash never leaves half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)
PRIVACY_DEFAULTS = {"save_full_text": True, "log_text_preview": False, "keep_days": 30, "restore_clipboard": True,
                    "hide_from_clipboard_history": True}
SAFETY_DEFAULTS = {"sensitive_guard": True, "pause_on_user_activity": True, "autostart_countdown_s": 5}
# settle_s: the re-check wait before a reply is taken (with settle_auto it is the floor: the learned wait never goes lower);
# settle_auto: learn a longer wait per window from the pauses seen inside its replies (false = always settle_s);
# turn_cooldown_s: two-way, after a send CPR leaves the target alone this long so its copy of the message appears first.
WAITS_DEFAULTS = {"settle_s": 1.0, "settle_auto": True, "settle_max_s": 10.0, "turn_cooldown_s": 1.5}
OCR_DEFAULTS = {"enabled": True, "engine": "system", "scale": 2, "bundled_scale": 1}


class Echo(Exception):
    """The text read from a window is the message CPR itself just sent there, not its reply."""


def start_hotkeys(mgr, cfg, ev_pause, ev_stop, ev_confirm=None):
    """Register the run hotkeys. Returns dict name -> (ok, error). The confirm key is registered separately
    (only while a Step prompt waits), see Relay.confirm."""
    keys = hotkeys.keys_from_cfg(cfg)
    mgr.register("stop", keys["stop"], ev_stop.set)
    if keys["pause"]:
        mgr.register("pause", keys["pause"], ev_pause.set)
    return {k: (v["ok"], v["error"]) for k, v in mgr.status.items()}


def setup_log(path, console=True, extra=None):
    """Create (once) the 'relay' logger: file handler, optional console handler, optional extra handler (GUI)."""
    log = logging.getLogger("relay")
    if log.handlers:
        return log
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    log.setLevel(logging.INFO)
    handlers = [logging.handlers.RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler())
    if extra is not None:
        handlers.append(extra)
    for h in handlers:
        h.setFormatter(fmt)
        log.addHandler(h)
    return log


def prune_rounds(cfg, log=None):
    """Delete saved round texts older than privacy.keep_days (0 = keep forever)."""
    days = cfg.get("privacy", {}).get("keep_days", 30)
    d = cfg["paths"]["rounds"]
    if not days or not os.path.isdir(d):
        return 0
    cut, n = time.time() - days * 86400, 0
    for f in os.listdir(d):
        p = os.path.join(d, f)
        try:
            if os.path.isfile(p) and os.path.getmtime(p) < cut:
                os.remove(p); n += 1
        except OSError:
            pass
    if n and log:
        log.info("removed %d saved round text(s) older than %d days", n, days)
    return n


class Relay:
    def __init__(self, cfg, mode, log, ev_toggle, ev_stop, paused, ev_confirm=None, ev_skip=None, pins=None,
                 hotkey_mgr=None, allow_once=None, ask=None, wait_for_me=None):
        if mode == "step":                    # 0.6 name: Live with "Ask me before each paste" on
            mode, ask = "live", True
        self.cfg, self.mode, self.log = cfg, mode, log
        run = cfg.get("run", {})
        self.ask = bool(run.get("ask_before_paste", False) if ask is None else ask)          # today's Step behaviour
        self.wait_for_me = bool(cfg["profile"].get("wait_for_me", True) if wait_for_me is None else wait_for_me)
        self.ev_toggle, self.ev_stop, self.paused = ev_toggle, ev_stop, paused      # ev_toggle = pause / resume
        self.ev_confirm, self.ev_skip = ev_confirm or threading.Event(), ev_skip or threading.Event()
        self.u, self.w, self.s = cfg["uia"], {**WAITS_DEFAULTS, **cfg["waits"]}, cfg["safety"]
        self.ocr_cfg = {**OCR_DEFAULTS, **cfg.get("ocr", {})}
        self.priv = {**PRIVACY_DEFAULTS, **cfg.get("privacy", {})}
        self.s = {**SAFETY_DEFAULTS, **self.s}
        uia.PRIVATE[0] = bool(self.priv["hide_from_clipboard_history"])
        self.ep, self.profile, self.two_way = cfg["ep"], cfg["profile"], cfg["two_way"]
        self.state_path = cfg["paths"]["state"]
        self.last_sent = load_state(self.state_path)
        self.pins = dict(pins or {})          # role -> dict(hwnd, title, exe): the windows you confirmed
        self.hk, self.allow_once = hotkey_mgr, set(allow_once or ())
        # read by the GUI (display only)
        self.phase, self.round, self.awaiting, self.last_saved = "idle", 0, None, None
        self.last_look, self.progress, self.halt, self.rehearsal = {}, {}, None, {}
        self.completed_rounds, self.waiting_for_user = 0, False
        self.sig = {}                      # role -> (text signature, time it last changed)
        self.gate = turns.TurnGate(float(self.w["turn_cooldown_s"]))      # two-way: whose turn it is
        self.taken = {}                    # role -> digest of the last text taken from it
        self.spot = {}                     # (role, part) -> spotocr.SpotReader: OCR only what changed
        floor = float(self.w["settle_s"])
        self.tuner = settle.SettleTuner(os.path.join(os.path.dirname(self.state_path) or ".", "settle.json"), floor=floor,
                                        ceiling=max(floor, float(self.w["settle_max_s"])), auto=bool(self.w["settle_auto"]))

    def nm(self, role):
        return self.ep[role]["name"]

    def names(self):
        return {"a": self.nm("a"), "b": self.nm("b")}

    # ---- control
    def _stopped(self, where=""):
        raise Halt("stopped by you" + where, code="user_stop")

    def checkpoint(self):
        """Stop / pause point. While paused you can use any window (CPR does nothing); Continue (the confirm key or the
        run bar) or the pause key resumes."""
        if self.ev_stop.is_set():
            self._stopped()
        if self.ev_toggle.is_set():
            self.ev_toggle.clear()
            self.paused = not self.paused
            self.log.info("%s", "PAUSED - do what you need, then Continue" if self.paused else "RESUMED")
        if not self.paused:
            return
        self.ev_confirm.clear(); reg = self._reg_continue()
        try:
            while self.paused:
                time.sleep(0.2)
                if self.ev_stop.is_set():
                    self._stopped()
                if self.ev_toggle.is_set() or self.ev_confirm.is_set():
                    self.ev_toggle.clear(); self.ev_confirm.clear(); self.paused = False; self.log.info("RESUMED")
        finally:
            if reg: self.hk.unregister("confirm")

    def _reg_continue(self):
        """Register the confirm key (Continue) while CPR waits for you. True if it was registered here."""
        key = hotkeys.keys_from_cfg(self.cfg)["confirm"]
        if self.hk and key and self.mode != "dry-run":
            self.hk.register("confirm", key, self.ev_confirm.set); return True
        return False

    def continue_key(self):
        key = hotkeys.keys_from_cfg(self.cfg)["confirm"]
        return key if (self.hk and key and self.hk.is_ready("confirm")) else ""

    def hand_off(self, role, kind, why, note="", skippable=True):
        """Hand the run over to you: CPR waits (it clicks and types nothing) until you press Continue, Skip or Stop.
        kind: 'step' (a hand-off step in the profile) or 'timeout' (no done signal in time). Returns 'continue' or 'skip'.
        The run bar shows: Waiting for you: do the action in <window>, then press Continue."""
        nm = self.nm(role)
        try:
            title = self.last_look.get(role, {}).get("title") or ""
        except Exception:
            title = ""
        self.awaiting = dict(action="handoff", kind=kind, dest=nm, role=role, title=title, why=why, note=note, skippable=skippable)
        self.ev_confirm.clear(); self.ev_skip.clear(); reg = self._reg_continue()
        k = self.continue_key()
        self.log.warning("WAITING FOR YOU: %s. Do the action in %s, then press Continue%s. Skip goes on without waiting; Stop stops.",
                         why, nm, f" ({hotkeys.label(k)})" if k else "")
        try:
            while True:
                if self.ev_stop.is_set():
                    self._stopped(" while waiting for you")
                if self.ev_confirm.is_set():
                    self.log.info("CONTINUE pressed - CPR checks %s again", nm); return "continue"
                if self.ev_skip.is_set() and skippable:
                    self.log.info("SKIP pressed - going on without waiting for %s", nm); return "skip"
                self.ev_toggle.clear()          # pause does nothing here (CPR is already waiting)
                time.sleep(0.1)
        finally:
            self.awaiting = None; self.ev_confirm.clear(); self.ev_skip.clear()
            if reg: self.hk.unregister("confirm")

    def sleep(self, s):
        end = time.time() + s
        while time.time() < end:
            self.checkpoint(); time.sleep(min(0.2, max(end - time.time(), 0)))

    def confirm(self, what, **info):
        """Ask me before each paste (0.6 Step mode): wait for Confirm (run bar or the confirm key) / Skip / Stop.
        Pause never confirms. `awaiting` (read by the run bar) says exactly what would happen: action, target window
        title, text preview."""
        if self.mode != "live" or not self.ask:
            return
        pr = self.progress
        dest = pr.get("dest", "b")
        info = dict(action=what, dest=self.nm(dest), title=pr.get("dest_title", ""), chars=pr.get("chars", 0),
                    preview=pr.get("preview", ""), **info)
        key = hotkeys.keys_from_cfg(self.cfg)["confirm"]
        if self.hk and key:
            self.hk.register("confirm", key, self.ev_confirm.set)
        hint = f" ({hotkeys.label(key)})" if self.hk and self.hk.is_ready("confirm") else ""
        self.log.warning("STEP: about to %s %s '%s'. Confirm%s to go, Stop to stop.",
                         "paste into" if what == "paste" else "press Enter in", info["dest"], info["title"], hint)
        self.ev_confirm.clear(); self.ev_skip.clear()
        self.awaiting = info
        try:
            while not self.ev_confirm.is_set():
                if self.ev_stop.is_set():
                    self._stopped(" at the step prompt")
                if self.ev_skip.is_set() and what == "paste":
                    self.log.info("STEP skipped - nothing pasted")
                    raise Skip()
                self.ev_toggle.clear()          # pause does nothing at a prompt (the prompt already waits)
                time.sleep(0.1)
        finally:
            self.awaiting = None
            if self.hk:
                self.hk.unregister("confirm")
        self.ev_confirm.clear()
        self.log.info("STEP confirmed")

    def wait_user_idle(self):
        """Live mode: never type while you are using the keyboard or mouse; wait until you stop for 2 s."""
        if self.mode != "live" or self.ask or not self.s.get("pause_on_user_activity"):
            return
        told = False
        while uia.user_active(2.0):
            if not told:
                self.log.info("waiting - you are using the keyboard or mouse (CPR types only when you stop for 2 s)"); told = True
            self.waiting_for_user = True
            self.sleep(0.5)
        self.waiting_for_user = False

    # ---- reading (side-effect free)
    def locate(self, role):
        """The window for `role`. Halts when it is missing, ambiguous (live/step) or no longer the one you confirmed."""
        ep, nm = self.ep[role], self.nm(role)
        hits = detect.find_windows(ep["window"])
        pin = self.pins.get(role)
        if pin:
            cur = next((h for h in hits if h["hwnd"] == pin["hwnd"]), None)
            if cur is None:
                info = detect.window_info(pin["hwnd"])
                if not info["alive"]:
                    raise Halt(f"{nm} window was closed", code="target_closed", who=nm)
                if info["minimised"]:
                    raise Halt(f"{nm} not found (minimised)", code="not_found", who=nm)
                raise Halt(f"{nm} window changed: now {info['title']!r}, was {pin['title']!r}", code="target_changed", who=nm,
                           detail=f"title is now \u201c{info['title'][:60]}\u201d")
            if pin.get("exe") and cur["exe"] and cur["exe"].lower() != pin["exe"].lower():
                raise Halt(f"{nm} window now belongs to another program ({os.path.basename(cur['exe'])})", code="target_changed",
                           who=nm, detail="it belongs to another program now")
            cur["n"] = len(hits)
            return cur
        if not hits:
            raise Halt(f"{nm} not found", code="not_found", who=nm)
        if len(hits) > 1 and self.mode != "dry-run":
            raise Halt(f"{len(hits)} windows match {nm}: " + "; ".join(repr(h["title"][:50]) for h in hits[:3]),
                       code="ambiguous", who=nm, n=len(hits))
        best = dict(hits[0], n=len(hits))
        if self.mode != "dry-run":
            self.pins[role] = dict(hwnd=best["hwnd"], title=best["title"], exe=best["exe"])
            self.log.info("%s: using window %r (%s)", nm, best["title"], os.path.basename(best["exe"]) or "?")
        return best

    def look(self, role):
        ep = self.ep[role]
        try:
            w = self.locate(role)
        except Halt as e:
            self.last_look[role] = dict(state="not_found", title="", pix="-", stop=False, banner=None, time=time.time(),
                                        n=0, error=str(e))
            raise
        hwnd, title = w["hwnd"], w["title"]
        items = uia.snapshot(hwnd, self.u["min_elements"])
        edit = uia.find_edit(items, ep["composer"]["edit_name"])
        stop = uia.stop_button(items, edit, ep["busy"]["stop_button_regex"])
        pix, info, img, btn = "n/a", {}, None, None
        if self.cfg["pixel_check"] and ep["pixel"]["enabled"]:
            img = detect.capture(hwnd)
            scale = detect.dpi_scale(hwnd)
            pix, info = detect.composer_state(img, dict(idle=ep["pixel"]["idle_ref"], busy=ep["pixel"]["busy_ref"]), self.cfg, scale)
            btn = dict(cx=info["btn"][0], cy=info["btn"][1], r=info["btn"][2]) if "btn" in info else None
        # text-stability signal (generic 'done' fallback): changed text = still busy. The first look is NOT stable:
        # the text has to stay unchanged for text_stable_polls checks first.
        area = None
        if ep["copy"]["mode"] == "ocr":            # the reply is only pixels: its signature is the picture of the reply area
            area = self.reply_area(hwnd, edit, ep["copy"])
            sig = "px:" + spotocr.region_signature(area)
        else:
            sig = uia.text_signature(items, edit)
        now = time.time()
        poll = self.cfg["poll_interval_s"]
        prev = self.sig.get(role)
        if prev is None or prev[0] != sig:
            self.sig[role] = (sig, now)
        stable_for = now - self.sig[role][1]
        if edit is None:
            state = "unknown"
        elif pix == "busy" or stop:
            state = "busy"
        elif ep["busy"]["method"] == "text_stable":     # finished = the text stopped changing for long enough
            need = ep["busy"].get("text_stable_s") or ep["busy"]["text_stable_polls"] * poll
            state = "done" if stable_for >= need else "busy"
        else:
            state = "done" if pix in ("done", "n/a") else "unknown"
        banner = uia.current_banner(items, edit, self.u["banner_max_gap_px"], ep["stop_text"],
                                    (ep["copy"]["button"], ep["copy"]["user_msg_copy"]), ep.get("message_item_regex", ""))
        if not banner and ep["stop_text"] and ep["ocr_banner"] and img is not None and self.cfg["ocr"]["enabled"]:
            banner = detect.banner_ocr(img, btn, self.cfg, ep["stop_text"], detect.dpi_scale(hwnd), reader=self.spot_reader(role, "banner").read)["banner"]
        self.last_look[role] = dict(state=state, title=title, exe=w["exe"], pix=pix, stop=bool(stop), banner=banner, time=now,
                                    composer_empty=not (edit and uia.edit_text(edit)), composer=edit.name if edit else None,
                                    has_composer=edit is not None, sig=sig, n=w.get("n", 1), hwnd=hwnd)
        return dict(name=role, hwnd=hwnd, title=title, exe=w["exe"], items=items, edit=edit, state=state, pix=pix,
                    stop=stop, banner=banner, info=info, sig=sig, n=w.get("n", 1), area=area)

    # ---- reading pixels (copy mode "ocr")
    def spot_reader(self, role, part):
        """One spot reader per window and part ("reply", "banner"), using the OCR engine chosen in config (ocr.engine)."""
        key = (role, part)
        if key not in self.spot:
            self.spot[key] = spotocr.SpotReader(ocrengine.reader(self.ocr_cfg))
            if part == "reply":
                self.log.info("%s: reading the reply as an image with the %s OCR engine", self.nm(role), ocrengine.describe(self.ocr_cfg))
        return self.spot[key]

    def reply_area(self, hwnd, edit, cp):
        """The reply area of the window as a picture: copy.ocr_region (fractions of the window: left, top, right, bottom),
        cut off just above the chat box so its blinking caret never counts as a change."""
        img = detect.capture(hwnd)
        if not img.w:
            return img
        x0, y0, x1, y1 = cp.get("ocr_region") or (0.0, 0.0, 1.0, 1.0)
        top, bottom = int(y0 * img.h), int(y1 * img.h)
        wr = detect.window_rect(hwnd)
        if edit is not None and wr:
            bottom = min(bottom, edit.rect.top - wr[1] - 2)
        return img.crop(int(x0 * img.w), top, int(x1 * img.w), bottom)

    def ocr_text(self, role, r):
        """Text of the reply area read as pixels (only the parts that changed are read again). Returns (text, reason)."""
        cp = self.ep[role]["copy"]
        if not self.ocr_cfg.get("enabled", True):
            return None, "reading as an image (OCR) is turned off in config.json (ocr.enabled)"
        area = r.get("area")
        if area is None or not area.w or not area.h:
            return None, "the reply area could not be captured"
        sp = self.spot_reader(role, "reply")
        before = dict(sp.stats)
        lines = [t for t, _, _ in sp.read(area) if t.strip()]
        rx = cp.get("ocr_start_regex") or ""
        if rx:
            marks = [i for i, t in enumerate(lines) if re.search(rx, t, re.I)]
            if not marks:
                return None, f"no line matches the start pattern /{rx}/"
            lines = lines[marks[-1] + 1:]
        text = "\n".join(lines)
        if len(text.strip()) < cp.get("min_chars", 20):
            return None, "no message text found in the reply area"
        new = sp.stats["calls"] - before["calls"]; reused = sp.stats["reused"] - before["reused"]
        return text, f"read as an image: {new} changed part(s) read, {reused} unchanged reused"

    def newest_digest(self, role, r):
        """Fingerprint of the newest message a window shows, when it can be read without clicking; else None."""
        cp = self.ep[role]["copy"]
        if cp["mode"] == "last_text":
            t, _ = uia.last_text(r["items"], r["edit"], cp)
        elif cp["mode"] == "ocr":
            t, _ = self.ocr_text(role, r)
        else:
            return None
        return text_digest(t) if t else None

    def guard(self, have=None):
        """Hard stop if any endpoint shows a CURRENT stop-text banner (e.g. a usage-limit banner)."""
        for role in ("a", "b"):
            if not self.ep[role]["stop_text"]:
                continue
            r = have if have and have["name"] == role else self.look(role)
            if r["banner"]:
                raise Halt(f"{self.nm(role)} stop text: {r['banner']!r}", code="stop_text", who=self.nm(role), detail=r["banner"][:120])

    def settle_key(self, role):
        return settle.SettleTuner.key(self.profile["id"], role, self.last_look.get(role, {}).get("exe", ""))

    def learn_pause(self, role, gap):
        """A pause seen inside a reply (seconds between two changes). Pauses shorter than ~1.5 polls can't be told
        apart from text that changes at every check, so they are not counted."""
        if gap and gap > 1.5 * self.cfg["poll_interval_s"] and self.tuner.observe(self.settle_key(role), gap):
            self.tuner.save()

    def wait_state(self, role, want, timeout, stable):
        t0, streak, last = time.time(), 0, None
        gw = settle.GapWatch(time.time) if want == "done" else None
        self.log.info("waiting for %s = %s (timeout %ss)", self.nm(role), want, int(timeout))
        while True:
            self.checkpoint()
            r = self.look(role)
            self.guard(r)
            if gw is not None:
                self.learn_pause(role, gw.feed(r["sig"]))
            if r["state"] != last:
                inf = r.get("info") or {}
                why = inf.get("reason") or ", ".join(f"{k}={inf[k]}" for k in ("idle_score", "busy_score", "glyph") if inf.get(k) is not None)
                self.log.info("  %s state: %s (pixel=%s, stop_btn=%s%s)", self.nm(role), r["state"], r["pix"], bool(r["stop"]), f"; {why}" if why else "")
                last = r["state"]
            streak = streak + 1 if r["state"] == want else 0
            if streak >= stable:
                return r
            if time.time() - t0 > timeout:
                what = "finish" if want == "done" else "start working"
                if self.wait_for_me and self.mode == "live":
                    if self.hand_off(role, "timeout", f"CPR couldn't see {self.nm(role)} {what} within {fmt_dur(timeout)}") == "skip":
                        return r
                    t0, streak = time.time(), 0; continue
                raise Halt(f"timeout waiting for {self.nm(role)} to become {want}", code="timeout", who=self.nm(role),
                           detail=f"waited {fmt_dur(timeout)} for it to {what}")
            self.sleep(self.cfg["poll_interval_s"])

    def wait_reply(self, role, timeout):
        """Two-way: after CPR sent into role, wait until role answers. One turn at a time: role is not read during the
        cooldown (its copy of CPR's message appears first). It has answered when it shows busy, or when its newest
        message is new and not CPR's own (a fast reply that finished before CPR ever saw it busy)."""
        nm = self.nm(role)
        cool = self.gate.cooling(role)
        if cool > 0:
            self.sleep(cool)
        base = self.look(role); self.guard(base)
        self.gate.rebase(role, base["sig"])
        def answered(r, at_base=False):
            if r["state"] == "busy":
                return "busy"
            d = self.newest_digest(role, r)
            if d is None:                         # can't read it without clicking: only a change after the baseline counts
                return None if at_base else ("new text" if self.gate.reply_seen(role, r["state"], r["sig"]) else None)
            if self.gate.is_echo(role, d) or d == self.taken.get(role):
                return None
            return "new text" if at_base or self.gate.reply_seen(role, r["state"], r["sig"], d) else None
        how = answered(base, at_base=True)
        if how:
            self.log.info("  %s already answered (%s)", nm, how); return base
        self.log.info("waiting for %s to answer (timeout %ss; %s)", nm, int(timeout), self.gate.describe())
        t0 = time.time()
        while True:
            self.checkpoint()
            r = self.look(role); self.guard(r)
            how = answered(r)
            if how:
                self.log.info("  %s answered (%s)", nm, how); return r
            if time.time() - t0 > timeout:
                if self.wait_for_me and self.mode == "live":
                    if self.hand_off(role, "timeout", f"CPR couldn't see {nm} start answering within {fmt_dur(timeout)}") == "skip":
                        return r
                    t0 = time.time(); continue
                raise Halt(f"timeout waiting for {nm} to become busy", code="timeout", who=nm,
                           detail=f"waited {fmt_dur(timeout)} for it to start working")
            self.sleep(self.cfg["poll_interval_s"])

    def wait_changed(self, role, timeout):
        """Wait until the window shows new text (its signature changes)."""
        t0, base = time.time(), self.look(role)["sig"]
        self.log.info("waiting for new text in %s (timeout %ss)", self.nm(role), int(timeout))
        while True:
            self.checkpoint()
            r = self.look(role); self.guard(r)
            if r["sig"] != base:
                return r
            if time.time() - t0 > timeout:
                if self.wait_for_me and self.mode == "live":
                    if self.hand_off(role, "timeout", f"CPR saw no new text in {self.nm(role)} for {fmt_dur(timeout)}") == "skip":
                        return r
                    t0 = time.time(); continue
                raise Halt(f"timeout waiting for new text in {self.nm(role)}", code="timeout", who=self.nm(role),
                           detail=f"no new text for {fmt_dur(timeout)}")
            self.sleep(self.cfg["poll_interval_s"])

    # ---- actions
    def verdicts(self, dest, text):
        """Every text check, without raising: [dict(ok, code, label, detail)]."""
        out = []
        def add(ok, code, label, detail=""):
            out.append(dict(ok=bool(ok), code=code, label=label, detail=detail))
        add(text.strip(), "empty", "Not empty")
        add(len(text) <= self.s["max_chars"], "too_long", f"Under the size limit ({len(text):,} / {self.s['max_chars']:,} characters)",
            f"{len(text):,} characters, limit {self.s['max_chars']:,}")
        rx = self.profile["a_to_b" if dest == "b" else "b_to_a"]["must_match"]
        if rx:
            add(re.search(rx, text[:300]), "guard", "Matches your check for this direction", rx)
        h = text_digest(text)
        same = self.last_sent.get(f"{self.profile['id']}:{dest}") in (h, _legacy_digest(text)) and h not in self.allow_once
        add(not same, "same_text", "Not the same as the last text sent")
        if self.s.get("sensitive_guard"):
            found = guards.sensitive_findings(text)
            add(not found or h in self.allow_once, "sensitive", "Doesn't look like a secret", " and ".join(found))
        return out

    def check_text(self, src, dest, text):
        h = text_digest(text)
        for v in self.verdicts(dest, text):
            if not v["ok"]:
                raw = {"empty": "text to send is empty", "too_long": f"text too long ({len(text)} chars)",
                       "guard": f"text for {self.nm(dest)} does not match /{v['detail']}/ - not the expected kind of message?",
                       "same_text": f"same text would be sent to {self.nm(dest)} twice in a row",
                       "sensitive": f"text from {self.nm(src)} looks like it contains {v['detail']}"}[v["code"]]
                raise Halt(raw, code=v["code"], detail=v["detail"], hash=h)
        self.allow_once.discard(h)
        return h, f"{self.profile['id']}:{dest}"

    def pick_source_text(self, src, r):
        """Return the text to relay from `src`, using its copy mode (Copy button via clipboard, or UIA text)."""
        cp = self.ep[src]["copy"]
        if cp["mode"] in ("last_text", "ocr"):
            text, why = uia.last_text(r["items"], r["edit"], cp) if cp["mode"] == "last_text" else self.ocr_text(src, r)
            if text is None:
                raise Halt(f"{self.nm(src)}: {why}", code="no_text", detail=why)
            self.log.info("ACTION read text from %s via %s (%s)", self.nm(src), "UIA" if cp["mode"] == "last_text" else "OCR", why)
            return text
        item, why = (uia.last_writing_copy if cp["mode"] == "after_label" else uia.last_reply_copy)(r["items"], cp)
        if item is None:
            raise Halt(f"{self.nm(src)}: {why}", code="no_text", detail=why)
        self.wait_user_idle()
        self.log.info("ACTION copy from %s: %s", self.nm(src), item)
        return uia.copy_via(item, r["hwnd"], self.w["copy_wait_s"], self.u["copy_click_fallback"], self.log)

    def settled(self, src, r):
        """Last check before taking a reply: read the window again after waits.settle_s; if the text still changes
        (a reply that paused mid-stream) wait until it is done again. Returns the fresh look."""
        for _ in range(5):
            gap = self.tuner.value(self.settle_key(src))
            if gap <= 0:
                return r
            if gap > self.tuner.floor:
                self.log.info("  settle wait %.2fs for %s (learned from the pauses seen in its replies)", gap, self.nm(src))
            changed_at = self.sig.get(src, (None, time.time()))[1]
            self.sleep(gap); r2 = self.look(src)
            if r2["sig"] == r["sig"] and r2["state"] != "busy":
                return r2
            if r2["sig"] != r["sig"]:
                self.learn_pause(src, time.time() - changed_at)      # the pause that looked like the end of the reply
            self.log.info("  %s is still writing - waiting for it to finish", self.nm(src))
            r = self.wait_state(src, "done", self.w.get("a_timeout_s", 1800) if src == "a" else self.w.get("b_timeout_s", 14400), self.w["stable_polls"])
        raise Halt(f"{self.nm(src)} kept changing; not taking a half-written reply", code="timeout", who=self.nm(src))

    def transfer(self, src, dest, rnd):
        """Take text from src, paste + Enter into dest. self.progress records what was done (for the halt report)."""
        pr = self.progress = dict(src=src, dest=dest, round=rnd, copied=False, pasted=False, entered=False, saved=None,
                                  chars=0, preview="", dest_title="", time=time.time())
        try:
            if self.two_way:                     # one turn at a time: never both directions, never twice in a row
                self.gate.begin(src, dest)
        except turns.TurnError as e:
            raise Halt(f"two-way turn: {e}", code="turn", detail=str(e))
        snap = uia.clip_snapshot() if self.priv["restore_clipboard"] else None
        try:
            cool = self.gate.cooling(src)
            if cool > 0:                 # CPR sent into src a moment ago: its copy of that message may still be appearing
                self.sleep(cool)
            r = self.settled(src, self.look(src))
            text = self.pick_source_text(src, r)
            pr.update(copied=True, chars=len(text), preview=guards.preview(text))
            if self.gate.is_echo(src, text_digest(text)):
                raise Echo()
            digest, key = self.check_text(src, dest, text)
            self.taken[src] = digest
            if self.priv["save_full_text"]:
                os.makedirs(self.cfg["paths"]["rounds"], exist_ok=True)
                path = os.path.join(self.cfg["paths"]["rounds"], f"{time.strftime('%Y%m%d-%H%M%S')}_r{rnd}_to_{profiles.slug(self.nm(dest))}.txt")
                open(path, "w", encoding="utf-8").write(text)
                self.last_saved = pr["saved"] = path
            first = text.strip().splitlines()[0][:100] if self.priv["log_text_preview"] else "(hidden - see Settings > Privacy)"
            self.log.info("  took %d chars%s; first line: %r", len(text), f", saved to {pr['saved']}" if pr["saved"] else "", first)
            d = self.look(dest)
            pr["dest_title"] = d["title"]
            if d["state"] == "busy":
                raise Halt(f"{self.nm(dest)} is busy; refusing to paste", code="dest_busy")
            self.guard()
            spec = self.ep[dest]
            find = lambda: uia.find_edit(uia.snapshot(d["hwnd"], self.u["min_elements"]), spec["composer"]["edit_name"])
            nonempty = None
            if self.cfg["pixel_check"] and spec["pixel"]["enabled"]:
                nonempty = lambda: self.look(dest)["info"].get("idle_score", 1) < self.cfg["button"]["idle_template_threshold"]
            ho = spec.get("hand_off", {})
            if ho.get("when") == "before_paste":
                if self.hand_off(dest, "step", f"the profile asks you to act in {self.nm(dest)} before CPR pastes", ho.get("note", "")) == "skip":
                    raise Skip()
                d = self.look(dest); pr["dest_title"] = d["title"]; self.guard()
                if d["state"] == "busy":
                    raise Halt(f"{self.nm(dest)} is busy; refusing to paste", code="dest_busy")
            self.wait_user_idle()
            self.log.info("ACTION paste into %s", self.nm(dest))
            uia.paste_text(d["hwnd"], find, text, self.u, self.log, self.confirm, nonempty, progress=pr)
            pr["pasted"] = True
            self.log.info("ACTION send Enter in %s", self.nm(dest))
            try:
                uia.send_enter(d["hwnd"], find, self.u, self.log, self.confirm)
            except Halt as e:
                if e.code == "send_unverified":     # it may have gone out: remember it, so it is never sent twice
                    pr["entered"] = "maybe"
                    self.last_sent[key] = digest; save_state(self.state_path, self.last_sent)
                    self.gate.sent(dest, digest)
                raise
            pr["entered"] = True
            self.last_sent[key] = digest
            save_state(self.state_path, self.last_sent)
            self.gate.sent(dest, digest)          # now it is dest's turn; its reply is awaited after the cooldown
            if ho.get("when") == "after_send":
                self.hand_off(dest, "step", f"the profile asks you to act in {self.nm(dest)} after sending", ho.get("note", ""), skippable=False)
        finally:
            self.gate.end()
            if snap is not None and pr["copied"]:
                uia.clip_restore(snap, self.log)

    def relay_once(self, src, dest, rnd, timeout):
        """transfer(), but a Skip at the paste prompt (or a hand-off step) waits for new text in src and offers it again."""
        while True:
            try:
                return self.transfer(src, dest, rnd)
            except Echo:
                self.log.info("  the newest text in %s is the message CPR sent it, not a reply - waiting for the reply", self.nm(src))
                self.wait_changed(src, timeout)
                self.wait_state(src, "done", timeout, self.w["stable_polls"])
            except Skip:
                self.log.info("skipped by you - waiting for new text in %s", self.nm(src))
                self.phase = "a_change" if src == "a" else "wait_b"
                self.wait_changed(src, timeout)
                self.wait_state(src, "done", timeout, self.w["stable_polls"])
                self.phase = "to_b" if dest == "b" else "to_a"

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
                self.relay_once("a", "b", n, ta)
                if self.two_way:
                    self.phase = "b_start"
                    self.wait_reply("b", w["busy_start_timeout_s"])
            if self.two_way:
                self.phase = "wait_b"
                self.wait_state("b", "done", tb, w["stable_polls"])
                self.phase = "to_a"
                self.relay_once("b", "a", n, tb)
                self.completed_rounds = n
                if n < rounds:                   # after the last round there is no next reply to wait for
                    self.phase = "a_start"
                    self.wait_reply("a", w["busy_start_timeout_s"])
            else:
                self.completed_rounds = n
                if n < rounds:
                    self.phase = "a_change"
                    self.wait_changed("a", ta)
        self.phase = "finished"
        self.log.info("max_rounds (%d) reached - stopping.", rounds)

    # ---- dry run
    def preview_text(self, role, r):
        """Read-only guess of the text the next transfer would take (Copy is never pressed in Dry-run)."""
        cp, items = self.ep[role]["copy"], r["items"]
        if cp["mode"] == "ocr":
            t, why = self.ocr_text(role, r)
            return t, why, False
        if cp["mode"] == "last_text":
            t, why = uia.last_text(items, r["edit"], cp)
            return t, (f"read directly ({why})" if t else why), True
        item, why = (uia.last_writing_copy if cp["mode"] == "after_label" else uia.last_reply_copy)(items, cp)
        if not item:
            return None, why, False
        t, _ = uia.last_text(items, r["edit"], dict(cp, min_chars=1))
        return t, f"Copy button found ({item.name!r}); preview read directly, Copy is not pressed in Dry-run", False

    def rehearse(self):
        """Resolve every target read-only and say what the live loop would do. Touches nothing.
        Fills self.rehearsal for the GUI: per role window, message box, text preview and guard verdicts."""
        L = self.log
        L.info("DRY-RUN rehearsal for profile '%s' (nothing is clicked, copied, pasted or typed)", self.profile["name"])
        self.phase = "watching"
        looks, reh = {}, {}
        for r in ("a", "b"):
            try:
                looks[r] = self.look(r)
            except Halt as e:
                L.warning("%s - will keep watching and pick it up when it appears", e)
                reh[r] = dict(found=False, error=str(e))
        for role, r in looks.items():
            if r["n"] > 1:
                L.warning("%s: %d windows match - Step and Live will refuse to start until you choose one", self.nm(role), r["n"])
            L.info("%s %r: state=%s pixel=%s stop_btn=%s composer=%s empty=%s", self.nm(role), r["title"], r["state"],
                   r["pix"], r["stop"], r["edit"], not (r["edit"] and uia.edit_text(r["edit"])))
            if self.ep[role]["stop_text"]:
                L.info("%s current stop-text banner: %s", self.nm(role), r["banner"] or "none")
            text, how, exact = self.preview_text(role, r)
            dest = OTHER[role]
            ver = self.verdicts(dest, text) if text else []
            if text:
                L.info("WOULD take %d chars from %s (%s)", len(text), self.nm(role), how)
                for v in ver:
                    L.info("  check %-38s %s", v["label"], "ok" if v["ok"] else "WOULD STOP (" + (v["detail"] or v["code"]) + ")")
            else:
                L.info("WOULD take text from %s: nothing now (%s)", self.nm(role), how)
            reh[role] = dict(found=True, title=r["title"], exe=r["exe"], n=r["n"], state=r["state"],
                             composer=(r["edit"].name or "(unnamed)") if r["edit"] else None,
                             composer_empty=not (r["edit"] and uia.edit_text(r["edit"])),
                             text=text or "", preview=guards.preview(text or ""), how=how, exact=exact, verdicts=ver,
                             banner=r["banner"], time=time.time(),
                             elevated=detect.is_elevated(r["hwnd"]), self_elevated=detect.is_elevated())
            if reh[role]["elevated"] and not reh[role]["self_elevated"]:
                L.warning("%s runs as administrator - CPR can't read or control it (run CPR as administrator too, or run that app normally)", self.nm(role))
        if len(looks) == 2:
            L.info("WOULD paste into %s Edit %s then Enter%s", self.nm("b"), looks["b"]["edit"],
                   f"; into {self.nm('a')} Edit {looks['a']['edit']} then Enter" if self.two_way else " (one-way profile)")
        self.rehearsal = reh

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


def fmt_dur(s):
    s = int(s); h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def run_session(relay, start_at, seconds=0):
    """Run one session in the current thread (CLI or GUI worker). Returns None, or the HALT reason.
    relay.halt = dict(code, reason, extra, progress, time) describes a halt for the GUI's halt report."""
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
        relay.halt = dict(code=e.code, reason=reason, extra=dict(e.extra), progress=dict(relay.progress), time=time.time())
        if e.code == "user_stop":
            pr = relay.progress
            log.warning("STOPPED by you. %s", "Nothing was in progress." if not pr else
                        f"Last transfer: copied={bool(pr.get('copied'))} pasted={pr.get('pasted')} Enter={bool(pr.get('entered'))}.")
        else:
            log.critical("HALT: %s", e)
    except Exception as e:
        reason = f"unexpected error: {e!r}"
        relay.halt = dict(code="internal", reason=reason, extra={}, progress=dict(relay.progress), time=time.time())
        log.exception("unexpected error - halting")
    relay.phase = "idle"
    log.info("Stopped.")
    return reason


def load_cfg(path, max_rounds=None, profile=None, home=None, strict=True):
    """config.json + a profile (name in profiles\\, or a path to a .json file, or an already-loaded dict).
    strict=False skips profile validation (the GUI can still show and edit an incomplete profile)."""
    cfg = json.load(open(path, encoding="utf-8"))
    if max_rounds:
        cfg["safety"]["max_rounds"] = max_rounds
    cfg["safety"] = {**SAFETY_DEFAULTS, **cfg.get("safety", {})}
    cfg["privacy"] = {**PRIVACY_DEFAULTS, **cfg.get("privacy", {})}
    p = profile if isinstance(profile, dict) else profiles.load(home or HERE, profile or profiles.preferred_id(home or HERE))
    return profiles.compile_cfg(cfg, p, strict)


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


def selfcheck(out_path):
    """Packaging self-check (dev aid, env CPR_SELFCHECK=<result file>): imports every lazily loaded part and runs the
    read-only pieces a trimmed build could lose (UI Automation, clipboard read, Tk, OCR, hashing, log rotation).
    Never clicks, types, pastes or writes the clipboard. CPR_SELFCHECK_OCR=<window title> also OCRs that window."""
    res = {}
    def step(name, fn):
        try: res[name] = ["ok", str(fn())[:200]]
        except Exception as e: res[name] = ["FAIL", repr(e)[:300]]
    step("hash", lambda: hashlib.sha1(b"x", usedforsecurity=False).hexdigest()[:8] + hashlib.sha256(b"x").hexdigest()[:8])
    step("uia", lambda: len(uia.snapshot(ctypes.windll.user32.GetShellWindow(), 0)) >= 0)
    step("clipboard_read", lambda: type(uia.clip_get()).__name__)
    step("clipboard_snapshot", lambda: sorted((uia.clip_snapshot() or {}).keys()))
    def tk():
        import tkinter, tkinter.font, tkinter.ttk, tkinter.filedialog  # noqa: F401
        r = tkinter.Tk(); r.withdraw(); v = (r.tk.call("info", "patchlevel"), r.tk.call("encoding", "system"), len(tkinter.font.families(r)) > 0)
        r.destroy(); return v
    step("tk", tk)
    step("webbrowser", lambda: __import__("webbrowser").__name__)
    step("log_rotation", lambda: logging.handlers.RotatingFileHandler.__name__)
    def ocr():
        title = os.environ.get("CPR_SELFCHECK_OCR", "")
        hit = detect.find_window(dict(title_regex=[f"^{re.escape(title)}$"])) if title else None
        if not hit:
            from winrt.windows.media.ocr import OcrEngine
            return "engine " + str(OcrEngine.try_create_from_user_profile_languages() is not None)
        return [t for t, *_ in detect.ocr_lines(detect.capture(hit[0]))][:6]
    step("ocr", ocr)
    def ocr_bundled():
        if not ocrengine.bundled_available():
            raise RuntimeError(ocrengine.bundled_error())
        title = os.environ.get("CPR_SELFCHECK_OCR", "")
        hit = detect.find_window(dict(title_regex=[f"^{re.escape(title)}$"])) if title else None
        if hit:
            return [t for t, *_ in ocrengine.bundled_lines(detect.capture(hit[0]))][:6]
        return "bundled " + str(ocrengine.data_dir() is not None)
    step("ocr_bundled", ocr_bundled)
    json.dump(dict(version=__version__, frozen=bool(getattr(sys, "frozen", False)), results=res), open(out_path, "w", encoding="utf-8"), indent=1)
    return 0 if all(v[0] == "ok" for v in res.values()) else 1


def main():
    if os.environ.get("CPR_SELFCHECK"):
        sys.exit(selfcheck(os.environ["CPR_SELFCHECK"]))
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="default: read-only rehearsal + state watcher")
    g.add_argument("--live", action="store_true", help="copy and paste by itself (the main run)")
    g.add_argument("--step", action="store_true", help="alias for --live --ask (kept for old shortcuts and scripts)")
    ap.add_argument("--ask", action="store_true", help="Live: ask me before each paste and each Enter")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--profile", default=None, help="profile name in profiles\\ or a path to a .json (default: my_relay if present, else default_two_way)")
    ap.add_argument("--start-at", default="a", help="a | b | source | target | an endpoint display name")
    ap.add_argument("--max-rounds", type=int, help="override safety.max_rounds")
    ap.add_argument("--autostart", action="store_true", help="GUI: open the Safety check right away (Live: then a 5 s countdown); CLI: don't wait for the pause key")
    ap.add_argument("--version", action="version", version=f"CPR {__version__}")
    ap.add_argument("--seconds", type=float, default=0, help="dry-run: stop watching after N seconds")
    ap.add_argument("--cli", action="store_true", help="text mode in a console instead of the GUI")
    ap.add_argument("--screenshot", help="GUI: save a PNG of the window after --seconds (default 6) and exit")
    a = ap.parse_args()
    a.profile_explicit = a.profile is not None
    if sys.stdout is None:  # windowed exe has no console streams
        sys.stdout = sys.stderr = open(os.devnull, "w")
    os.chdir(HERE)
    a.profile = a.profile or profiles.preferred_id(HERE)
    mode = "live" if (a.live or a.step) else "dry-run"
    a.ask = bool(a.ask or a.step)
    try:
        config_fallback.ensure_config(a.config)
    except FileNotFoundError as e:
        if a.cli:
            print(e, file=sys.stderr)
        else:
            ctypes.windll.user32.MessageBoxW(0, str(e), "Copy-Paste Relay", 0x10)
        return 1
    if not a.cli:
        import gui
        return gui.run(a, mode, HERE)
    attach_console()
    cfg = load_cfg(a.config, a.max_rounds, a.profile)
    log = setup_log(cfg["paths"]["log"])
    log.info("CPR %s  project dir: %s  (frozen=%s)  profile: %s", __version__, HERE, getattr(sys, "frozen", False), cfg["profile"]["name"])
    os.makedirs(os.path.dirname(cfg["paths"]["state"]), exist_ok=True)
    prune_rounds(cfg, log)
    ev_pause, ev_stop, ev_confirm = threading.Event(), threading.Event(), threading.Event()
    mgr = hotkeys.HotkeyManager(log)
    keys = hotkeys.keys_from_cfg(cfg)
    start_hotkeys(mgr, cfg, ev_pause, ev_stop)
    ev_skip = threading.Event()
    if mode != "dry-run" and not mgr.is_ready("stop"):
        log.warning("the stop key %s is NOT available (%s) - stop with Ctrl+C in this console or close it",
                    hotkeys.label(keys["stop"]), mgr.status.get("stop", {}).get("error", "?"))
    relay = Relay(cfg, mode, log, ev_pause, ev_stop, paused=not a.autostart, ev_confirm=ev_confirm, ev_skip=ev_skip, hotkey_mgr=mgr, ask=a.ask)
    start_at = resolve_role(a.start_at, cfg)
    log.info("MODE=%s%s start_at=%s max_rounds=%d. %s", mode, " (ask before each paste)" if relay.ask else "", start_at, cfg["safety"]["max_rounds"],
             "Running." if a.autostart else f"Paused - {hotkeys.label(keys['pause'])} to start, {hotkeys.label(keys['stop'])} to stop.")
    n = int(cfg["safety"].get("autostart_countdown_s", 5)) if (a.autostart and mode == "live") else 0
    for i in range(n, 0, -1):
        log.warning("LIVE starts in %d s - press %s to cancel", i, hotkeys.label(keys["stop"]))
        time.sleep(1)
        if ev_stop.is_set():
            log.info("cancelled before anything was sent"); return
    try:
        run_session(relay, start_at, a.seconds)
    finally:
        mgr.unregister_all()


if __name__ == "__main__":
    sys.exit(main() or 0)
