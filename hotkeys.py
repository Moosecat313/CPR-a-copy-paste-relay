"""Global hotkeys (Windows RegisterHotKey) whose registration is checked and reported.

Every registration returns True/False and the manager keeps a status per hotkey, so the GUI can say
"Stop key F9: ready" or "Stop key F9: not available (another program uses it)" instead of failing silently.
Hotkeys are registered on one background thread that owns a message queue (RegisterHotKey needs that)."""
import ctypes, queue, re, sys, threading

MODS = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}
MOD_NOREPEAT, WM_HOTKEY, WM_APP = 0x4000, 0x0312, 0x8000
NAMED = {"pause": 0x13, "enter": 0x0D, "space": 0x20, "insert": 0x2D, "home": 0x24, "end": 0x23,
         "pageup": 0x21, "pagedown": 0x22, "scrolllock": 0x91}
ERRORS = {1409: "another program already uses this key", 0: "unknown reason"}


def parse(spec):
    """'F9' / 'Ctrl+Alt+S' / 'Ctrl+Shift+F9' -> (modifiers, virtual key). '' -> None. Raises ValueError."""
    spec = (spec or "").strip()
    if not spec:
        return None
    parts = [p.strip().lower() for p in re.split(r"\s*\+\s*", spec) if p.strip()]
    mods, key = 0, None
    for p in parts:
        if p in MODS:
            mods |= MODS[p]
        elif key is None:
            key = p
        else:
            raise ValueError(f"'{spec}': more than one key")
    if key is None:
        raise ValueError(f"'{spec}': no key")
    m = re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", key)
    if m:
        return mods, 0x70 + int(m.group(1)) - 1
    if key in NAMED:
        return mods, NAMED[key]
    if re.fullmatch(r"[a-z0-9]", key):
        if not mods:
            raise ValueError(f"'{spec}': a letter or digit needs Ctrl, Alt or Win")
        return mods, ord(key.upper())
    raise ValueError(f"'{spec}': unknown key")


def label(spec):
    """Normalised display text for a hotkey spec ('' -> 'off')."""
    spec = (spec or "").strip()
    if not spec:
        return "off"
    out = []
    for p in re.split(r"\s*\+\s*", spec):
        lp = p.lower()
        out.append({"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}.get(lp, p.upper() if len(p) <= 3 else p.capitalize()))
    return "+".join(out)


def keys_from_cfg(cfg):
    """Hotkey specs from config.json, accepting the pre-0.5 layout ({'start_pause': 'F8', 'stop': 'F9'})."""
    hk = dict(cfg.get("hotkeys", {}))
    out = {"stop": hk.get("stop", "F9"), "pause": hk.get("pause", hk.get("start_pause", "F8")),
           "confirm": hk.get("confirm", "F7"), "start": hk.get("start", "Ctrl+Alt+F9")}
    return {k: (v or "").strip() for k, v in out.items()}


class HotkeyManager:
    """Register / unregister named global hotkeys from any thread; callbacks run on the hotkey thread."""

    def __init__(self, log=None):
        self.log, self.status, self._ids, self._cbs = log, {}, {}, {}
        self._q, self._tid, self._ready, self._next = queue.Queue(), None, threading.Event(), 100
        self.available = sys.platform == "win32"
        if self.available:
            threading.Thread(target=self._loop, daemon=True, name="hotkeys").start()
            self._ready.wait(3)

    # ---- public
    def register(self, name, spec, callback):
        """True when the key is now registered. status[name] = dict(spec, ok, error)."""
        self.unregister(name)
        try:
            pk = parse(spec)
        except ValueError as e:
            self.status[name] = dict(spec=spec, ok=False, error=str(e)); return False
        if pk is None:
            self.status[name] = dict(spec="", ok=False, error="off"); return False
        if not self.available:
            self.status[name] = dict(spec=spec, ok=False, error="global hotkeys need Windows"); return False
        ok, err = self._call("reg", name, pk, callback)
        self.status[name] = dict(spec=spec, ok=ok, error="" if ok else ERRORS.get(err, f"Windows error {err}"))
        if self.log:
            what = "key check" if name == "_probe" else f"{name} key"
            (self.log.info if ok else self.log.warning)("%s %s: %s", what, label(spec), "available" if ok else self.status[name]["error"])
        return ok

    def unregister(self, name):
        if name in self._ids and self.available:
            self._call("unreg", name, None, None)
        self.status.pop(name, None)

    def unregister_all(self):
        for n in list(self._ids):
            self.unregister(n)

    def is_ready(self, name):
        return bool(self.status.get(name, {}).get("ok"))

    def probe(self, spec):
        """Can this key be registered right now? Registers and immediately releases it. Returns (ok, error)."""
        ok = self.register("_probe", spec, lambda: None)
        err = self.status.get("_probe", {}).get("error", "")
        self.unregister("_probe")
        return ok, err

    # ---- hotkey thread
    def _call(self, op, name, pk, cb):
        done, box = threading.Event(), {}
        self._q.put((op, name, pk, cb, done, box))
        ctypes.windll.user32.PostThreadMessageW(self._tid, WM_APP, 0, 0)
        done.wait(3)
        return box.get("ok", False), box.get("err", 0)

    def _drain(self, u):
        while True:
            try:
                op, name, pk, cb, done, box = self._q.get_nowait()
            except queue.Empty:
                return
            if op == "reg":
                hid = self._next; self._next += 1
                ok = bool(u.RegisterHotKey(None, hid, pk[0] | MOD_NOREPEAT, pk[1]))
                box["err"] = ctypes.get_last_error() if not ok else 0
                if ok:
                    self._ids[name], self._cbs[hid] = hid, cb
                box["ok"] = ok
            else:
                hid = self._ids.pop(name, None)
                if hid is not None:
                    u.UnregisterHotKey(None, hid); self._cbs.pop(hid, None)
                box["ok"] = True
            done.set()

    def _loop(self):
        import ctypes.wintypes as wt
        u = ctypes.WinDLL("user32", use_last_error=True)
        msg = wt.MSG()
        u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)          # make sure this thread has a message queue
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId(); self._ready.set()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                cb = self._cbs.get(msg.wParam)
                if cb:
                    try:
                        cb()
                    except Exception:
                        pass
            elif msg.message == WM_APP:
                self._drain(u)
