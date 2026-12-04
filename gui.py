"""CPR GUI (tkinter / ttk, high contrast only - see theme.py). Main window: Relay, Settings and Log tabs, a pinned
control dock, and an always-on-top run bar (hud.py) while a run is active. Dialogs live in dialogs.py, the mouse
window picker in picker.py. Run modes: Dry-run (read-only preview) and Live (copies and pastes by itself); the
"Ask me before each paste" switch turns on the confirm-every-paste behaviour (0.6 Step mode)."""
import ctypes, json, logging, os, queue, re, shutil, sys, threading, time
import tkinter as tk
from tkinter import filedialog, ttk
import detect, guards, hotkeys, messages, picker, profiles, theme
import relay as R
from dialogs import AboutDialog, FirstRunGuide, ProbeDialog, ProfileEditor, TargetCheck, WindowPicker, run_bg
from hud import Badge, RunHud
from theme import C, F, px, lab, set_colour, Button, Card, Combo, Entry, Meter, NumberBox, ScrollFrame, Segmented, Toggle
from version import APP_LONG, APP_NAME, APP_TITLE, __version__

MODE_VERB = {"dry-run": "\u25b6  Start &Dry-run", "live": "\u25b6  Start &Live", "ask": "\u25b6  Start &Live (ask)"}
STATUS_ICON = {"success": "\u2713", "caution": "\u26a0", "critical": "\u2717", "text": "\u2139", "muted": "\u2139"}


class LogBridge(logging.Handler):
    """Log lines from any thread -> a queue the GUI drains on its timer."""
    def __init__(self):
        super().__init__(); self.q = queue.Queue()

    def emit(self, rec):
        try: self.q.put((rec.levelname, self.format(rec)))
        except Exception: pass


def redact(text):
    """Hide quoted text (window titles, message previews) for sharing a log."""
    text = re.sub(r"'[^'\n]{0,400}'", "'\u2039hidden\u203a'", text)
    text = re.sub(r'"[^"\n]{0,400}"', '"\u2039hidden\u203a"', text)
    return re.sub("\u201c[^\u201d\n]{0,400}\u201d", "\u201c\u2039hidden\u203a\u201d", text)


PILL = {"done": ("\u2713", "Finished"), "busy": ("\u25cc", "Working"), "unknown": ("?", "Unknown"), "not_found": ("\u2717", "Not found"),
        "idle": ("\u25cb", "Not watching"), "error": ("\u2717", "Error")}


class Panel(Card):
    """One window's live status: name, state pill (symbol + word), full title, matches, message box, stop text, time,
    and the window choice: Pick with mouse (optional) or Choose from list."""
    def __init__(self, parent, role, win):
        super().__init__(parent); self.role, self.win = role, win; b = self.body
        top = tk.Frame(b, bg=C["bg"]); top.pack(fill="x")
        self.head = lab(top, "-", "h2"); self.head.pack(side="left")
        self.pill = tk.Label(top, font=F["strong"], bg=C["bg"], fg=C["text"], bd=0, padx=px(8), pady=px(1), highlightthickness=1, highlightbackground=C["line"])
        self.pill.pack(side="right")
        self.sub = lab(b, "", "caption", "muted"); self.sub.pack(anchor="w")
        self.title = lab(b, "-", "mono"); self.title.pack(fill="x", pady=(px(4), 0))
        self.l1, self.l2, self.l3 = (lab(b, "", "caption", "muted", wrap=True) for _ in range(3))
        for l in (self.l1, self.l2, self.l3): l.pack(fill="x")
        self.asof = lab(b, "", "caption", "muted"); self.asof.pack(anchor="w")
        pr = tk.Frame(b, bg=C["bg"]); pr.pack(fill="x", pady=(px(8), 0))
        side = "source" if role == "a" else "target"
        self.b_mouse = Button(pr, "\u271b  Pick with mouse", lambda: win.pick_mouse(role), name=f"Pick the {side} window with the mouse",
                              tipt="Optional: click the window you mean. Choose from list does the same with the keyboard.", pad=(10, 4))
        self.b_list = Button(pr, "Choose from list\u2026", lambda: win.pick_list(role), name=f"Choose the {side} window from a list", pad=(10, 4))
        self.b_mouse.pack(side="left"); self.b_list.pack(side="left", padx=(px(8), 0))
        self.l_match = lab(b, "", "caption", "muted", wrap=True); self.l_match.pack(fill="x", pady=(px(4), 0))
        self.set_pill("idle")

    def set_names(self, name, sub):
        self.head.configure(text=name); self.sub.configure(text=sub)

    def set_pill(self, st):
        sym, word = PILL.get(st, ("?", st)); filled = st == "done"
        self.pill.configure(text=f"{sym} {word}", bg=C["text"] if filled else C["bg"], fg=C["bg"] if filled else C["text"])

    def set_match(self, text, colour):
        self.l_match.configure(text=text); set_colour(self.l_match, colour)

    def show_look(self, d, has_stop_text=False, running=False):
        set_colour(self.l3, "muted")
        if not d:
            self.set_pill("idle"); self.title.configure(text="Not watching. Start a Dry-run to look at this window.", font=F["caption"])
            for l in (self.l1, self.l2, self.l3, self.asof): l.configure(text="")
            return
        st = d["state"]; self.set_pill(st)
        t = d.get("title") or d.get("error") or "window not found"
        self.title.configure(text=t if len(t) < 90 else t[:89] + "\u2026", font=F["mono" if d.get("title") else "caption"])
        n = d.get("n", 1)
        self.l1.configure(text="" if st == "not_found" else (f"\u26a0 {n} windows match \u2014 you'll be asked which one" if n > 1 else "1 matching window"))
        set_colour(self.l1, "caution" if n > 1 else "muted")
        if st == "not_found":
            self.l2.configure(text="Open it and keep it on screen; CPR picks it up automatically.")
        elif not d.get("has_composer", True):
            self.l2.configure(text="\u2717 Message box not found")
        else:
            self.l2.configure(text="Message box: " + ("empty" if d.get("composer_empty") else "\u26a0 has text in it (CPR won't paste over it)"))
        if has_stop_text:
            if d.get("banner"):
                self.l3.configure(text="\u26a0 Stop message on screen: " + d["banner"][:50]); set_colour(self.l3, "critical")
            else:
                self.l3.configure(text="No stop message on screen")
        else:
            self.l3.configure(text="")
        tm = d.get("time")
        self.asof.configure(text=("Live" if running else "Last seen") + (f" \u00b7 as of {time.strftime('%H:%M:%S', time.localtime(tm))}" if tm else ""))

    def set_enabled(self, on):
        self.b_mouse.set_enabled(on); self.b_list.set_enabled(on)


class HaltCard(Card):
    """Persistent report after a halt: what happened, what was and wasn't done, and what to do next. Red 2 px edge."""
    LABELS = {"open_text": "Open the text", "open_log": "Open the log", "allow_once": "Allow this text once", "pick_window": "Choose the window",
              "edit_profile": "Edit profile", "test_profile": "Test this profile", "copy_details": "Copy details", "details": "Details"}

    def __init__(self, parent, action):
        super().__init__(parent, edge=C["critical"]); self.configure(highlightthickness=px(2)); self.action = action; b = self.body
        top = tk.Frame(b, bg=C["bg"]); top.pack(fill="x")
        self.title = lab(top, "", "h2", "critical"); self.title.pack(side="left", fill="x", expand=True)
        Button(top, "Dismiss", self.hide, kind="subtle", pad=(10, 4)).pack(side="right")
        self.when = lab(top, "", "caption", "muted"); self.when.pack(side="right", padx=px(8))
        self.text = lab(b, "", "body", wrap=True); self.text.pack(fill="x", pady=(px(4), 0))
        self.did = lab(b, "", "caption", wrap=True); self.did.pack(fill="x", pady=(px(4), 0))
        self.tech = lab(b, "", "mono", "muted", wrap=True)
        self.row = tk.Frame(b, bg=C["bg"]); self.row.pack(fill="x", pady=(px(8), 0)); self.shown = False

    def hide(self):
        self.pack_forget(); self.shown = False

    def show_halt(self, ex, ok=False, before=None):
        self.title.configure(text=("\u25a0 " if ok else "\u26a0 ") + ex["title"]); set_colour(self.title, "text" if ok else "critical")
        self.set_edge(C["line"] if ok else C["critical"])
        self.text.configure(text=ex["body"]); self.did.configure(text="\n".join(ex["did"]))
        self.tech.configure(text="Details: " + ex["technical"]); self.tech.pack_forget(); self.when.configure(text=time.strftime("%H:%M:%S"))
        for w in self.row.winfo_children(): w.destroy()
        for a in ex["actions"] + (["details"] if ex["technical"] else []):
            Button(self.row, self.LABELS[a], lambda k=a: self._act(k), pad=(10, 4)).pack(side="left", padx=(0, px(8)))
        if not self.shown:
            self.pack(fill="x", padx=(px(4), px(12)), pady=(0, px(8)), before=before) if before else self.pack(fill="x", pady=(0, px(8)))
        self.shown = True

    def _act(self, k):
        if k == "details":
            if self.tech.winfo_manager(): self.tech.pack_forget()
            else: self.tech.pack(fill="x", before=self.row)
        else:
            self.action(k)


class Steps(tk.Frame):
    """The loop as a row of steps: done ones get a check, the active one is filled (white) with an arrow."""
    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"]); self.labels, self.active = [], -1

    def set_names(self, names):
        for w in self.winfo_children(): w.destroy()
        self.labels = []
        for i, n in enumerate(names):
            l = tk.Label(self, text=n, font=F["caption"], bd=0, padx=px(8), pady=px(3), highlightthickness=1, highlightbackground=C["line"])
            l.grid(row=0, column=i * 2, sticky="w")
            if i < len(names) - 1: lab(self, "\u2192", "caption", "muted").grid(row=0, column=i * 2 + 1, padx=px(4))
            self.labels.append((l, n))
        self.set_active(self.active)

    def set_active(self, i):
        self.active = i
        for k, (l, n) in enumerate(self.labels):
            if k == i: l.configure(text="\u25b6 " + n, bg=C["text"], fg=C["bg"])
            elif 0 <= i and k < i: l.configure(text="\u2713 " + n, bg=C["bg"], fg=C["text"])
            else: l.configure(text=n, bg=C["bg"], fg=C["muted"])


class Window:
    def __init__(self, root, args, mode, home):
        self.root, self.args, self.home = root, args, home
        root.title(APP_TITLE); root.minsize(640, 480)
        try: root.iconphoto(True, theme.logo_image(root, 32), theme.logo_image(root, 16))
        except Exception: pass
        self.cfg_path = args.config
        self.file_cfg = json.load(open(self.cfg_path, encoding="utf-8"))
        ui = self.file_cfg.get("ui", {})
        pid = args.profile if getattr(args, "profile_explicit", True) else (ui.get("last_profile") or args.profile)
        if not os.path.exists(profiles.path_for(home, pid)): pid = args.profile
        self.cfg = R.load_cfg(self.cfg_path, profile=pid, home=home, strict=False)
        self.profile = self.cfg["profile"]
        self.ev_toggle, self.ev_stop, self.ev_confirm, self.ev_skip, self.ev_start = (threading.Event() for _ in range(5))
        self.relay, self.thread, self.started_at, self.phase_since, self.last_phase = None, None, 0, 0, "idle"
        self.result, self.start_role, self.allow_once, self.stopping, self.countdown_left = None, R.resolve_role(args.start_at, self.cfg), set(), False, 0
        self.done_q, self._alerted, self._count_job, self._dirty = queue.Queue(), False, None, False
        self.bridge = LogBridge(); self.raw_log = []
        self.log = R.setup_log(self.cfg["paths"]["log"], console=False, extra=self.bridge)
        self.hk = hotkeys.HotkeyManager(self.log)
        self.keys = hotkeys.keys_from_cfg(self.cfg)
        self.stop_status = self.hk.probe(self.keys["stop"])
        self.hud = RunHud(root, self.ev_confirm.set, self.ev_skip.set, self.stop, self.ev_toggle.set, self.bring_to_front)
        run = self.file_cfg.get("run", {})
        self.ask = bool(getattr(args, "ask", False) or run.get("ask_before_paste", False))
        if mode == "step": mode, self.ask = "live", True
        self.mode = mode
        self._build()
        self.log.info("CPR %s  project dir: %s  (frozen=%s)  profile: %s", __version__, home, getattr(sys, "frozen", False), self.profile["name"])
        if not self.stop_status[0]:
            self.log.warning("stop key %s is not available: %s", hotkeys.label(self.keys["stop"]), self.stop_status[1])
        R.prune_rounds(self.cfg, self.log)
        self.apply_profile(); self.register_idle_keys(); self.set_mode(self.mode)
        g = ui.get("geometry")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        if g and len(g) == 4 and 0 <= g[0] < sw - 80 and 0 <= g[1] < sh - 80:
            root.geometry(f"{max(640, g[2])}x{max(480, g[3])}+{g[0]}+{g[1]}")
        else:
            w, h = min(px(900), sw - 40), min(px(780), sh - 80); root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(10, (sh - h) // 3)}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()
        if args.autostart:
            root.after(600, self.request_start)
        elif not ui.get("first_run_done") and not os.path.exists(profiles.path_for(home, profiles.LOCAL_ID)) and not args.screenshot:
            root.after(700, self.first_run)

    def nA(self): return self.profile["a"]["name"]
    def nB(self): return self.profile["b"]["name"]

    # ---- layout
    def _build(self):
        r = self.root; outer = tk.Frame(r, bg=C["bg"]); outer.pack(fill="both", expand=True, padx=px(16), pady=(px(8), px(12)))
        head = tk.Frame(outer, bg=C["bg"]); head.pack(fill="x", pady=(0, px(8)))
        self.logo = tk.Label(head, image=theme.logo_image(r, px(44)), bg=C["bg"], bd=0); self.logo.pack(side="left", padx=(0, px(12)))
        self.logo.a11y = APP_NAME + " logo"
        lab(head, APP_NAME, "title").pack(side="left", padx=(0, px(12)))
        tcol = tk.Frame(head, bg=C["bg"]); tcol.pack(side="left", fill="x", expand=True)
        lab(tcol, APP_LONG, "body").pack(anchor="w"); self.l_sub = lab(tcol, "", "caption", "muted"); self.l_sub.pack(anchor="w")
        self.b_more = Button(head, "\u22ef", self.more_menu, kind="subtle", name="More options", tipt="More", pad=(10, 4)); self.b_more.pack(side="right")
        Button(head, "&Help", self.about, tipt="Guides, keyboard shortcuts, version and files (F1)", pad=(12, 4)).pack(side="right", padx=(px(8), 0))
        self.badge = Badge(head); self.badge.pack(side="right", padx=(px(8), 0))
        self.keywarn = Card(outer, edge=C["caution"]); self.keywarn_l = lab(self.keywarn.body, "", "body", "caution", wrap=True); self.keywarn_l.pack(fill="x")
        # the dock is packed before the tabs so Start / Stop always stay visible, even at 640 x 480
        dock = Card(outer); dock.pack(side="bottom", fill="x", pady=(px(8), 0)); d = dock.body
        mr = tk.Frame(d, bg=C["bg"]); mr.pack(fill="x"); mr.columnconfigure(0, weight=1, uniform="m"); mr.columnconfigure(1, weight=1, uniform="m")
        for col, (name, attr) in enumerate((("Rounds", "round"), ("Current wait", "wait"))):
            c = tk.Frame(mr, bg=C["bg"]); c.grid(row=0, column=col, sticky="ew", padx=(0, px(8)) if col == 0 else (px(8), 0))
            t = tk.Frame(c, bg=C["bg"]); t.pack(fill="x"); lab(t, name, "caption", "muted").pack(side="left")
            l = lab(t, "-", "caption"); l.pack(side="right"); setattr(self, "l_" + attr, l)
            m = Meter(c, name); m.pack(fill="x", pady=(px(4), 0)); setattr(self, "m_" + attr, m)
        br = tk.Frame(d, bg=C["bg"]); br.pack(fill="x", pady=(px(8), 0))
        self.b_start = Button(br, MODE_VERB["dry-run"], self.request_start, kind="primary", tipt="Ctrl+Enter", big=True)
        self.b_stop = Button(br, "\u25a0  S&top", self.stop, tipt="Stop the run (also the stop key, or Stop on the run bar)", big=True)
        self.b_pause = Button(br, "\u275a\u275a  &Pause", self.ev_toggle.set, tipt="Pause: CPR does nothing until you press Continue")
        self.b_confirm = Button(br, "\u25b6  &Continue", self.ev_confirm.set, tipt="Confirm a paste, or continue after you did something in a window")
        for b in (self.b_start, self.b_stop, self.b_pause, self.b_confirm): b.pack(side="left", padx=(0, px(8)))
        self.l_time = lab(br, "", "caption", "muted"); self.l_time.pack(side="right")
        sr = tk.Frame(d, bg=C["bg"]); sr.pack(fill="x", pady=(px(4), 0))
        self.ic_status = lab(sr, "\u2713", "strong", "success"); self.ic_status.pack(side="left", padx=(0, px(6)))
        self.l_keys = lab(sr, "", "caption", "muted"); self.l_keys.pack(side="right")
        self.l_status = lab(sr, "Ready.", "strong", "success", wrap=True); self.l_status.pack(side="left", fill="x", expand=True); self.l_status.a11y = "Status"
        self.tabs = ttk.Notebook(outer); self.tabs.pack(fill="both", expand=True)
        self.update_keywarn()
        self.relay_scroll = ScrollFrame(self.tabs); self._relay_page(self.relay_scroll.inner); self.tabs.add(self.relay_scroll, text="Relay")
        st = tk.Frame(self.tabs, bg=C["bg"])
        sb = tk.Frame(st, bg=C["bg"]); sb.pack(side="bottom", fill="x", pady=(px(8), px(4)), padx=(px(4), px(12)))
        self.b_save = Button(sb, "&Save as defaults", self.save_settings, kind="primary", tipt="Keep these settings for next time"); self.b_save.pack(side="right")
        self.b_revert = Button(sb, "Revert\u2026", self.revert_settings, tipt="Discard unsaved changes"); self.b_revert.pack(side="right", padx=(0, px(8)))
        self.l_dirty = lab(sb, "", "caption", "caution", wrap=True); self.l_dirty.pack(side="left", fill="x", expand=True)
        self.settings_scroll = ScrollFrame(st); self.settings_scroll.pack(fill="both", expand=True); self._settings_page(self.settings_scroll.inner)
        self.tabs.add(st, text="Settings")
        lg = tk.Frame(self.tabs, bg=C["bg"]); self._log_page(lg); self.tabs.add(lg, text="Log")
        for sc in (self.relay_scroll, self.settings_scroll): theme.follow_focus(sc)
        r.bind("<Control-Return>", lambda e: self.request_start()); r.bind("<F1>", lambda e: self.about())
        for i in range(3): r.bind(f"<Control-Key-{i + 1}>", lambda e, i=i: self.tabs.select(i))
        self.show_dirty(); self.update_keys_hint(); self.b_start.focus_set()

    def more_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        for txt, fn in (("Open logs folder", lambda: self.open_path(os.path.join(self.home, "logs"))), ("Open config.json", lambda: self.open_path(self.cfg_path)),
                        ("Open profiles folder", lambda: self.open_path(os.path.join(self.home, "profiles"))), (None, None),
                        ("Setup guide\u2026", self.first_run), ("About CPR\u2026", self.about)):
            if txt is None: m.add_separator()
            else: m.add_command(label=txt, command=fn)
        b = self.b_more; m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _relay_page(self, v):
        pad = dict(fill="x", padx=(px(4), px(12)))
        pr = tk.Frame(v, bg=C["bg"]); pr.pack(pady=(px(8), px(4)), **pad)
        lab(pr, "Profile", "h2").pack(side="left", padx=(0, px(8)))
        self.b_manage = Button(pr, "Manage \u25be", self.manage_menu, name="Manage profiles", pad=(12, 4)); self.b_manage.pack(side="right", padx=(px(8), 0))
        self.b_edit = Button(pr, "&Edit\u2026", self.edit_profile, pad=(12, 4)); self.b_edit.pack(side="right", padx=(px(8), 0))
        self.b_new = Button(pr, "&New\u2026", self.new_profile, pad=(12, 4)); self.b_new.pack(side="right", padx=(px(8), 0))
        self.cb_profile = Combo(pr, [], 0, "Profile", 30); self.cb_profile.pack(side="left", fill="x", expand=True); self.cb_profile.ids = []
        self.tag = lab(v, "", "caption", "caution", wrap=True); self.tag.pack(**pad)
        self.reload_profiles(self.profile["id"]); self.cb_profile.bind("<<ComboboxSelected>>", lambda e: self.profile_changed())
        self.l_desc = lab(v, "", "caption", "muted", wrap=True); self.l_desc.pack(pady=(0, px(8)), **pad)
        self.halt = HaltCard(v, self.halt_action)
        self.panels = tk.Frame(v, bg=C["bg"]); self.panels.pack(pady=(0, px(8)), **pad)
        self.p_a, self.p_b = Panel(self.panels, "a", self), Panel(self.panels, "b", self)
        self._pwide = None; self.panels.bind("<Configure>", self._panels_layout); self._panels_layout()
        self.reh_card = Card(v, "Dry-run result: what the next transfer would take (nothing was sent)")
        self.reh_lines = lab(self.reh_card.body, "", "caption", wrap=True); self.reh_lines.pack(fill="x")
        self.run_hdr = theme.section_header(v, "Run"); self.run_hdr.pack(pady=(px(4), px(8)), **pad)
        mr = tk.Frame(v, bg=C["bg"]); mr.pack(**pad)
        lab(mr, "Mode", "body", "muted").pack(side="left", padx=(0, px(8)))
        self.seg_mode = Segmented(mr, [("dry-run", "Dry-run"), ("live", "Live")], self.mode, self.set_mode, "Mode"); self.seg_mode.pack(side="left")
        lab(mr, "Start with", "body", "muted").pack(side="left", padx=(px(16), px(8)))
        self.seg_start = Segmented(mr, [("a", "Source"), ("b", "Target")], self.start_role, self.set_start, "Start with"); self.seg_start.pack(side="left")
        self.l_modehint = lab(v, "", "caption", "muted", wrap=True); self.l_modehint.pack(pady=(px(4), px(4)), **pad)
        opts = Card(v); opts.pack(pady=(px(4), px(4)), **pad); o = opts.body
        self.t_ask = Toggle(o, "Ask me before each paste", self.ask, self.ask_changed, "Ask me before each paste")
        self.t_ask.grid(row=0, column=0, sticky="w")
        lab(o, "On: you confirm every paste and every Enter on the run bar (the old Step mode). Off: Live copies and pastes by itself.", "caption", "muted", wrap=True).grid(row=0, column=1, sticky="ew", padx=(px(12), 0))
        self.t_wait = Toggle(o, "Wait for me when I need to click something", self.profile.get("wait_for_me", True), self.wait_changed, "Wait for me when I need to click something")
        self.t_wait.grid(row=1, column=0, sticky="w", pady=(px(8), 0))
        lab(o, "If an app doesn't finish in time, CPR pauses and asks you to act, then goes on when you press Continue. Saved in the profile.", "caption", "muted", wrap=True).grid(row=1, column=1, sticky="ew", padx=(px(12), 0), pady=(px(8), 0))
        o.columnconfigure(1, weight=1)
        rr = tk.Frame(v, bg=C["bg"]); rr.pack(pady=(px(4), 0), **pad)
        lab(rr, "Max rounds", "body", "muted").pack(side="left", padx=(0, px(8)))
        self.s_rounds = NumberBox(rr, 1, 500, self.args.max_rounds or self.cfg["safety"]["max_rounds"], 1, 0, "", "Max rounds"); self.s_rounds.pack(side="left")
        self.l_starthint = lab(rr, "", "caption", "muted", wrap=True); self.l_starthint.pack(side="left", fill="x", expand=True, padx=(px(16), 0))
        theme.section_header(v, "Loop").pack(pady=(px(12), px(8)), **pad)
        self.steps = Steps(v); self.steps.pack(**pad)
        self.l_phase = lab(v, "Idle", "body", wrap=True); self.l_phase.pack(pady=(px(8), 0), **pad); self.l_phase.a11y = "Current step"
        self.l_guards = lab(v, "", "caption", "muted", wrap=True); self.l_guards.pack(**pad)
        lr = tk.Frame(v, bg=C["bg"]); lr.pack(pady=(px(8), px(12)), **pad)
        lab(lr, "Last text sent", "body", "muted").pack(side="left", padx=(0, px(8)))
        Button(lr, "Folder", lambda: self.open_path(os.path.join(self.home, "logs", "rounds")), tipt="Open the folder with saved texts", pad=(10, 4)).pack(side="right")
        self.b_open_last = Button(lr, "Open", lambda: self.relay and self.relay.last_saved and self.open_path(self.relay.last_saved), tipt="Open the saved text", pad=(10, 4))
        self.b_open_last.pack(side="right", padx=(0, px(8)))
        self.l_last = lab(lr, "-", "caption", wrap=True); self.l_last.pack(side="left", fill="x", expand=True)

    def _panels_layout(self, e=None):
        wide = (e.width if e else 900) >= px(600)
        if wide == self._pwide: return
        self._pwide = wide
        for p in (self.p_a, self.p_b): p.grid_forget()
        if wide:
            self.panels.columnconfigure(0, weight=1, uniform="p"); self.panels.columnconfigure(1, weight=1, uniform="p")
            self.p_a.grid(row=0, column=0, sticky="nsew", padx=(0, px(4))); self.p_b.grid(row=0, column=1, sticky="nsew", padx=(px(4), 0))
        else:
            self.panels.columnconfigure(1, weight=0, uniform="")
            self.p_a.grid(row=0, column=0, sticky="ew", pady=(0, px(8))); self.p_b.grid(row=1, column=0, sticky="ew")

    def manage_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        for txt, fn in (("Duplicate\u2026", self.dup_profile), ("Rename\u2026", self.rename_profile), ("Delete\u2026", self.delete_profile), (None, None),
                        ("Import\u2026", self.import_profile), ("Export\u2026", self.export_profile), ("Restore the example profile", self.restore_example)):
            if txt is None: m.add_separator()
            else: m.add_command(label=txt, command=fn)
        b = self.b_manage; m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    # defaults for "Reset to defaults" in each Settings section (the values shipped in config.json)
    DEFAULTS = {"timing": {"poll": 2.0, "a_to": 30, "b_to": 240, "busy_to": 90, "stable": 3},
                "safety": {"max_chars": 60000, "countdown": 5, "t_sensitive": True, "t_user": True},
                "hotkeys": {"key_stop": "F9", "key_pause": "F8", "key_confirm": "F7", "key_start": ""},
                "privacy": {"keep_days": 30, "t_save_text": True, "t_log_text": False, "t_restore": True, "t_history": True},
                "display": {"scale": 0},
                "advanced": {"t_pixel": True, "t_click": True, "t_value": True}}

    def _settings_page(self, v):
        """Settings as grouped cards: name, description, control on the right. Reset per section (with a confirm)."""
        c_, wt, keys = self.cfg, self.cfg["waits"], hotkeys.keys_from_cfg(self.cfg)
        pad = dict(fill="x", padx=(px(4), px(12)))
        lab(v, "Changes apply to the next Start. Save as defaults to keep them for next time. Display settings apply right away.", "caption", "muted", wrap=True).pack(pady=(px(8), px(4)), **pad)
        self.fields, self.toggles, self.section_hdrs = {}, {}, {}
        state = {"card": None, "n": 0}

        def section(title, key):
            hr = tk.Frame(v, bg=C["bg"]); hr.pack(pady=(px(12), px(4)), **pad)
            if key:
                Button(hr, "Reset to defaults\u2026", lambda k=key, t=title: self.reset_section(k, t), kind="subtle", name=f"Reset {title.lower()} settings to defaults", pad=(8, 2)).pack(side="right")
            theme.section_header(hr, title).pack(side="left", fill="x", expand=True); self.section_hdrs[title.lower()] = hr
            state["card"] = Card(v, pad=(12, 4)); state["card"].pack(**pad); state["card"].body.columnconfigure(0, weight=1); state["n"] = 0

        def card(key, title, desc, make, dirty=True):
            b = state["card"].body; n = state["n"]
            if n: tk.Frame(b, bg=C["hover"], height=1).grid(row=n * 2 - 1, column=0, columnspan=2, sticky="ew")
            t = tk.Frame(b, bg=C["bg"]); t.grid(row=n * 2, column=0, sticky="ew", pady=px(8))
            lab(t, title, "body").pack(anchor="w")
            if desc: lab(t, desc, "caption", "muted", wrap=True).pack(fill="x")
            w = make(b); w.grid(row=n * 2, column=1, sticky="e", padx=(px(12), 0), pady=px(8)); state["n"] += 1
            if key: self.fields[key] = w
            if dirty: self.watch(w)
            return w, t

        def toggle(attr, title, desc, on):
            w, _ = card(None, title, desc, lambda b: Toggle(b, "", on, None, title), dirty=False); setattr(self, attr, w); self.toggles[attr] = w; self.watch(w); return w

        section("Timing", "timing")
        card("poll", "Check every (seconds)", "How often CPR looks at the windows.", lambda b: NumberBox(b, 0.5, 30, c_["poll_interval_s"], 0.5, 1, " s", "Check every"))
        card("a_to", "Source may take up to (minutes)", "Then CPR waits for you, or stops if Wait for me is off.", lambda b: NumberBox(b, 1, 1440, wt.get("a_timeout_s", 1800) / 60, 5, 0, " min", "Source timeout"))
        card("b_to", "Target may take up to (minutes)", "Then CPR waits for you, or stops if Wait for me is off.", lambda b: NumberBox(b, 1, 2880, wt.get("b_timeout_s", 14400) / 60, 15, 0, " min", "Target timeout"))
        card("busy_to", "Time for the app to start working (seconds)", "After sending, the app should start working within this time.",
             lambda b: NumberBox(b, 10, 600, wt["busy_start_timeout_s"], 10, 0, " s", "Start working timeout"))
        card("stable", "Quiet checks before \u201cfinished\u201d", "How many checks in a row must show finished.", lambda b: NumberBox(b, 1, 10, wt["stable_polls"], 1, 0, "", "Quiet checks"))
        section("Safety", "safety")
        self.e_regex, _ = card("ab", "Text sent A \u2192 B must match", "A pattern checked against the first 300 characters. Saved in the profile.",
                               lambda b: Entry(b, "", "Text sent A to B must match", mono=True, placeholder="blank = any text"))
        self.e_regex_ba, _ = card("ba", "Text sent B \u2192 A must match", "Two-way profiles only. Saved in the profile.",
                                  lambda b: Entry(b, "", "Text sent B to A must match", mono=True, placeholder="blank = any text"))
        card("max_chars", "Largest text to send (characters)", "Longer texts stop the run.", lambda b: NumberBox(b, 100, 1_000_000, c_["safety"]["max_chars"], 1000, 0, " characters", "Largest text"))
        card("countdown", "Countdown before an auto-started Live run (seconds)", "Time to cancel a Live run started by a shortcut.",
             lambda b: NumberBox(b, 0, 30, c_["safety"].get("autostart_countdown_s", 5), 1, 0, " s", "Countdown"))
        toggle("t_sensitive", "Secrets check", "Stop before sending text that looks like a password, key or card number.", c_["safety"].get("sensitive_guard", True))
        toggle("t_user", "Wait while I'm using the keyboard or mouse", "Live types only after you stop for 2 seconds.", c_["safety"].get("pause_on_user_activity", True))
        section("Hotkeys", "hotkeys")
        self.key_edits, self.key_status = {}, {}
        for k, text, tp in (("stop", "Stop", "Works in any app, only while a run is active."),
                            ("pause", "Pause / resume", "Works in any app while a run is active. While paused, use your windows freely."),
                            ("confirm", "Confirm / Continue", "Confirms a paste, or continues after you did something. Only while CPR waits for you. Pause never confirms."),
                            ("start", "Start (optional)", "Opens the Target check from any app. Leave blank to keep it off.")):
            def mk(b, k=k, text=text):
                f = tk.Frame(b, bg=C["bg"]); e = Entry(f, keys[k], text, mono=True, width=14); e.pack(side="left")
                st = lab(f, "", "caption", "muted", width=24); st.pack(side="left", padx=(px(8), 0)); self.key_edits[k], self.key_status[k] = e, st
                e.var.trace_add("write", lambda *_: self.check_key_fields()); self.watch(e); return f
            card(None, text, tp, mk, dirty=False)
        self.b_testkey, t = card(None, "Test the stop key", "", lambda b: Button(b, "Test the stop key", self.test_stop_key, tipt="Press the stop key within 10 seconds to check that CPR receives it"), dirty=False)
        self.l_testkey = lab(t, "Press it within 10 seconds to check that CPR receives it.", "caption", "muted", wrap=True); self.l_testkey.pack(fill="x")
        section("Privacy", "privacy")
        pv = c_["privacy"]
        toggle("t_save_text", "Save each relayed text", "Kept in logs\\rounds so you can check what was sent.", pv["save_full_text"])
        card("keep_days", "Delete saved texts after (days)", "0 keeps them.", lambda b: NumberBox(b, 0, 3650, pv["keep_days"], 1, 0, " days", "Delete saved texts after"))
        toggle("t_log_text", "Write the first line of each text to relay.log", "Off by default.", pv["log_text_preview"])
        toggle("t_restore", "Put my clipboard back after each transfer", "Text only; other clipboard content is cleared.", pv["restore_clipboard"])
        toggle("t_history", "Keep relayed text out of clipboard history", "Also keeps it out of the cloud clipboard.", pv["hide_from_clipboard_history"])
        card(None, "Delete saved texts now", "Removes every file in logs\\rounds. Can't be undone.",
             lambda b: Button(b, "Delete\u2026", self.clear_rounds, name="Delete saved texts now", tipt="Delete all saved texts now (asks first)"), dirty=False)
        section("Display", "display")
        ui = self.file_cfg.get("ui", {})
        card(None, "Colours", "CPR is always high contrast (six colours, readable in black and white). When high contrast is on in Windows, CPR uses your Windows colours.",
             lambda b: lab(b, "\u25d1 High contrast" + (" (Windows)" if theme.STATE["hc"] else ""), "strong"), dirty=False)
        self.t_motion, _ = card(None, "Reduce animations", "Animations are also off when animation effects are off in Windows.",
                                lambda b: Toggle(b, "", bool(ui.get("reduce_motion", False)), self.motion_changed, "Reduce animations"), dirty=False)
        cur = {1.0: 0, 1.15: 1, 1.3: 2, 1.5: 3}.get(round(float(c_.get("ui", {}).get("text_scale", 1.0)), 2), 0)
        self.cb_scale, _ = card("scale", "Text size", "Takes effect the next time CPR starts.", lambda b: Combo(b, ["100%", "115%", "130%", "150%"], cur, "Text size", 8))
        section("Advanced", "advanced")
        toggle("t_pixel", "Also check the app's round send/stop button", "Only for profiles that use pixel checks.", c_["pixel_check"])
        toggle("t_click", "Click the Copy button if Copy doesn't reach the clipboard", "Uses the mouse on the Copy button the profile names (never anything else).", c_["uia"]["copy_click_fallback"])
        toggle("t_value", "Fill the message box directly if pasting can't be confirmed", "A fallback for apps that ignore paste.", c_["uia"]["paste_value_fallback"])
        tk.Frame(v, bg=C["bg"], height=px(16)).pack()
        self._dirty = False; self.check_key_fields()

    def watch(self, w):
        """Mark Settings as changed when w changes."""
        if isinstance(w, Toggle):
            old = w.command; w.command = lambda val, old=old: (old and old(val), self.mark_dirty())
        elif isinstance(w, (NumberBox, Entry)):
            w.var.trace_add("write", lambda *_: self.mark_dirty())
        elif isinstance(w, Combo):
            w.bind("<<ComboboxSelected>>", lambda e: self.mark_dirty(), add="+")

    def reset_section(self, key, title):
        if self.running(): return
        if not theme.ask(self.root, "Reset to defaults", f"Reset the {title.lower()} settings to their defaults? Nothing is saved until you press Save as defaults.", "Reset"):
            return
        for k, val in self.DEFAULTS[key].items():
            if k.startswith("t_"): getattr(self, k).set(val)
            elif k.startswith("key_"): self.key_edits[k[4:]].set_text(val)
            elif k == "scale": self.cb_scale.current(val)
            else: self.fields[k].set_value(val)
        self.mark_dirty(); self.flash(f"{title} settings reset. Save as defaults to keep them.", "text")

    def motion_changed(self, on):
        theme.STATE["reduce_motion"] = bool(on); self.write_cfg(lambda c: c.setdefault("ui", {}).update(reduce_motion=bool(on)))

    def ask_changed(self, on):
        if self.running():
            self.t_ask.set(self.ask); return
        self.ask = bool(on); self.write_cfg(lambda c: c.setdefault("run", {}).update(ask_before_paste=self.ask)); self.set_mode(self.mode)

    def wait_changed(self, on):
        if self.running():
            self.t_wait.set(self.profile.get("wait_for_me", True)); return
        try:
            p = profiles.load(self.home, self.profile["id"]); p["wait_for_me"] = bool(on); profiles.save(self.home, p)
            self.profile["wait_for_me"] = bool(on); self.cfg["profile"]["wait_for_me"] = bool(on)
            self.flash("Wait for me is " + ("on" if on else "off") + " for this profile.", "text")
        except Exception as e:
            self.flash(f"Couldn't save the profile: {e}", "critical")

    def _log_page(self, w):
        h = tk.Frame(w, bg=C["bg"]); h.pack(fill="x", padx=(px(4), px(12)), pady=(px(8), px(8)))
        lab(h, "Saved to", "caption", "muted").pack(side="left", padx=(0, px(8)))
        Button(h, "Open folder", lambda: self.open_path(os.path.join(self.home, "logs")), pad=(10, 4)).pack(side="right")
        Button(h, "Copy log for sharing", self.copy_log, tipt="Copies the log with titles and message text hidden", pad=(10, 4)).pack(side="right", padx=(0, px(8)))
        self.t_showtext = Toggle(h, "Show window titles and text", False, lambda val: self.rerender_log(), "Show window titles and text"); self.t_showtext.pack(side="right", padx=(0, px(8)))
        p = os.path.join(self.home, "logs", "relay.log"); pl = lab(h, p if len(p) < 48 else "\u2026" + p[-46:], "mono", "muted"); pl.pack(side="left", fill="x", expand=True); theme.tip(pl, p)
        box = tk.Frame(w, bg=C["line"]); box.pack(fill="both", expand=True, padx=(px(4), px(12)), pady=(0, px(4)))
        self.log_view = tk.Text(box, font=F["mono"], bg=C["bg"], fg=C["text"], bd=0, highlightthickness=0, wrap="word", padx=px(8), pady=px(6),
                                insertbackground=C["text"], selectbackground=C["accent"], selectforeground=C["onAccent"])
        sb = ttk.Scrollbar(box, orient="vertical", command=self.log_view.yview); self.log_view.configure(yscrollcommand=sb.set)
        self.log_view.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1); sb.pack(side="right", fill="y", pady=1)
        self.log_view.a11y = "Log"
        for tag, col in (("ts", "muted"), ("text", "text"), ("caution", "caution"), ("critical", "critical")): self.log_view.tag_configure(tag, foreground=C[col])
        self.log_view.configure(state="disabled")

    # ---- window, keys, help
    def bring_to_front(self):
        r = self.root
        try:
            r.deiconify(); r.lift(); r.focus_force()
        except tk.TclError: pass

    def update_keywarn(self):
        ok, err = self.stop_status
        self.keywarn_l.configure(text=f"\u26a0 The stop key {hotkeys.label(self.keys['stop'])} isn't available" + (f" ({err})" if err else "")
                                 + ". Change it in Settings \u203a Hotkeys. Until then, stop a run with the Stop button on the run bar.")
        if ok: self.keywarn.pack_forget()
        elif not self.keywarn.winfo_manager(): self.keywarn.pack(fill="x", pady=(0, px(8)), before=self.tabs) if hasattr(self, "tabs") else self.keywarn.pack(fill="x", pady=(0, px(8)))

    def update_keys_hint(self):
        k = self.keys
        parts = [f"{hotkeys.label(k['stop'])} stop"] + ([f"{hotkeys.label(k['pause'])} pause"] if k["pause"] else []) + ([f"{hotkeys.label(k['confirm'])} continue"] if k["confirm"] else [])
        self.l_keys.configure(text="While running: " + " \u00b7 ".join(parts))

    def register_idle_keys(self):
        if self.keys.get("start"):
            self.hk.register("start", self.keys["start"], self.ev_start.set)

    def check_key_fields(self):
        for k, e in self.key_edits.items():
            try:
                pk = hotkeys.parse(e.text()); txt, col = ("off" if pk is None else "\u2713 valid"), ("muted" if pk is None else "success")
                if pk is None and k == "stop": txt, col = "\u2717 the stop key can't be off", "critical"
            except ValueError as ex:
                txt, col = "\u2717 " + str(ex), "critical"
            self.key_status[k].configure(text=txt); set_colour(self.key_status[k], col)
        sk = self.key_edits["stop"].text().strip()
        if sk and hotkeys.label(sk) == hotkeys.label(self.keys["stop"]) and not self.stop_status[0]:
            self.key_status["stop"].configure(text="\u2717 not available: " + self.stop_status[1]); set_colour(self.key_status["stop"], "critical")

    def test_stop_key(self):
        if self.running(): return
        spec = self.key_edits["stop"].text().strip(); got = threading.Event()
        if not self.hk.register("_test", spec, got.set):
            self.l_testkey.configure(text="\u2717 Can't use " + hotkeys.label(spec) + ": " + self.hk.status.get("_test", {}).get("error", "?")); self.hk.unregister("_test"); return
        self.l_testkey.configure(text=f"Press {hotkeys.label(spec)} now (in any app)\u2026"); self.b_testkey.set_enabled(False); t0 = time.time()

        def poll():
            if got.is_set() or time.time() - t0 > 10:
                self.hk.unregister("_test"); self.b_testkey.set_enabled(True); ok = got.is_set()
                self.l_testkey.configure(text=f"\u2713 Received {hotkeys.label(spec)}." if ok else "\u2717 Didn't receive it within 10 seconds.")
                set_colour(self.l_testkey, "success" if ok else "critical")
                if ok and hotkeys.label(spec) == hotkeys.label(self.keys["stop"]): self.stop_status = (True, ""); self.update_keywarn()
            else:
                self.root.after(150, poll)
        poll()

    def about(self):
        st = dict(self.hk.status)
        if "stop" not in st:
            st["stop"] = dict(spec=self.keys["stop"], ok=self.stop_status[0], error="" if self.stop_status[0] else self.stop_status[1])
        AboutDialog(self.root, self.home, st).exec()

    def first_run(self):
        if self.running(): return
        d = FirstRunGuide(self.root, self.home, self.stop_status, self.cfg_path); ok = d.exec()
        self.write_cfg(lambda c: c.setdefault("ui", {}).update(first_run_done=True))
        if ok and getattr(d, "made", None):
            self.reload_profiles(d.made); self.profile_changed(); self.set_mode("dry-run")
            self.flash("Profile saved. Running a Dry-run \u2014 nothing will be sent.", "success"); self.root.after(300, self.request_start)

    def write_cfg(self, fn):
        try:
            c = json.load(open(self.cfg_path, encoding="utf-8")); fn(c)
            with open(self.cfg_path, "w", encoding="utf-8") as f: json.dump(c, f, indent=2)
            return True
        except PermissionError:
            self.flash("Couldn't save: the CPR folder is read-only. Move CPR to a folder you can write to (for example Documents).", "critical")
        except Exception as e:
            self.flash(f"Couldn't save the settings: {e}", "critical")
        return False

    # ---- choosing windows (mouse picker or list)
    def pick_mouse(self, role):
        if self.running() or self.countdown_left: return
        if not picker.available():
            self.flash("Pick with mouse works on Windows only. Use Choose from list.", "caution"); return
        self.flash("Click the window to use (Esc cancels).", "text")
        own = os.getpid()
        picker.pick(self.root, [self.root, self.hud], lambda hit: self.window_chosen(role, hit, "mouse"),
                    hit_test=lambda x, y: detect.window_at(x, y, own_pid=own))

    def pick_list(self, role):
        if self.running() or self.countdown_left: return
        d = WindowPicker(self.root, f"Choose the {'source' if role == 'a' else 'target'} window ({self.profile[role]['name']})")
        if d.exec() and d.choice: self.window_chosen(role, d.choice, "list")

    def window_chosen(self, role, hit, how):
        """Save the exact window (title + program) for this side of the profile, then show how many windows match."""
        if not hit:
            self.flash("No window chosen. Nothing changed.", "muted"); return
        other = "b" if role == "a" else "a"
        ow = self.profile[other]["window"]
        if ow.get("title_regex") and any(h["hwnd"] == hit.get("hwnd") for h in detect.find_windows(ow)):
            self.flash(f"That window is already the {'target' if other == 'b' else 'source'}. Choose a different one.", "critical"); return
        spec = picker.spec_for(hit)
        try:
            pid = self.profile["id"]
            if pid == profiles.DEFAULT_ID:            # keep the example as it ships; save your windows in your own profile
                base = profiles.load(self.home, pid); base["id"] = profiles.LOCAL_ID
                if not os.path.exists(profiles.path_for(self.home, profiles.LOCAL_ID)):
                    base["name"] = "My relay"; base.pop("tested_info", None); profiles.save(self.home, base)
                pid = profiles.LOCAL_ID
            p = profiles.load(self.home, pid); p[role]["window"].update(spec); p.pop("tested_info", None); profiles.save(self.home, p)
            self.log.info("window chosen with the %s for %s", how, self.profile[role]["name"])
            self.reload_profiles(pid); self.profile_changed()
        except Exception as e:
            self.flash(f"Couldn't save the window choice: {e}", "critical"); return
        self.show_match(role)
        txt, col = picker.match_text(spec, detect.find_windows(spec) if sys.platform == "win32" else [hit])
        self.flash(f"{self.profile[role]['name']}: window saved to the profile. {txt}", "success" if col == "success" else col)
        try: picker.Outline(self.root).show_rect(hit.get("rect"), 1200) if theme.motion_on() else None
        except Exception: pass

    def show_match(self, role):
        spec = self.profile[role]["window"]; panel = self.p_a if role == "a" else self.p_b
        if sys.platform != "win32":
            return panel.set_match("", "muted")

        def work():
            return detect.find_windows(spec) if spec.get("title_regex") else []
        run_bg(self.root, work, lambda hits, err: panel.set_match(*picker.match_text(spec, hits or [])) if not err else panel.set_match("\u2717 " + err, "critical"))

    # ---- profiles
    def reload_profiles(self, select):
        ids, names = [], []
        for n in profiles.list_profiles(self.home):
            try: names.append(profiles.load(self.home, n)["name"])
            except Exception: names.append(n + " (can't be read)")
            ids.append(n)
        self.cb_profile.configure(values=names); self.cb_profile.ids = ids
        if ids: self.cb_profile.current(ids.index(select) if select in ids else 0)

    def profile_changed(self):
        if self.running():
            self.reload_profiles(self.profile["id"]); return
        i = self.cb_profile.current(); pid = self.cb_profile.ids[i] if 0 <= i < len(self.cb_profile.ids) else profiles.DEFAULT_ID
        try:
            self.cfg = R.load_cfg(self.cfg_path, profile=pid, home=self.home, strict=False); self.profile = self.cfg["profile"]; self.apply_profile()
            self.log.info("profile selected: %s", self.profile["name"]); self.halt.hide(); self.reh_card.pack_forget()
            self.write_cfg(lambda c: c.setdefault("ui", {}).update(last_profile=pid))
        except Exception as e:
            self.flash(f"This profile can't be read ({e}). Use Manage \u203a Restore the example profile, or fix the file in the profiles folder.", "critical")
            self.reload_profiles(self.profile["id"])

    def apply_profile(self):
        p, two = self.profile, self.profile["direction"] == "two_way"; a, b = p["a"], p["b"]
        self.p_a.set_names(a["name"] or "Source window", "Source (A)" + (" \u00b7 " + a["subtitle"] if a.get("subtitle") else ""))
        self.p_b.set_names(b["name"] or "Target window", "Target (B)" + (" \u00b7 " + b["subtitle"] if b.get("subtitle") else ""))
        arrow = "\u21c4" if two else "\u2192"; self.l_sub.configure(text=f"{a['name']} {arrow} {b['name']}")
        self.l_desc.configure(text=p.get("description") or "Watches two app windows, copies the finished output from one and pastes it into the other.")
        errs = profiles.validate(p); tested = profiles.is_tested(p)
        self.tag.configure(text=("\u26a0 Needs attention: " + "; ".join(errs)) if errs else (("\u2713 " if tested else "\u25cb ") + profiles.tested_text(p)))
        set_colour(self.tag, "critical" if errs else "success" if tested else "caution")
        self.steps.set_names([f"{a['name']} finishes", f"Copy to {b['name']}", f"{b['name']} works", f"Copy back to {a['name']}"] if two
                             else [f"{a['name']} ready", f"Copy to {b['name']}", f"{b['name']} received"])
        self.seg_start.show_key("b", two)
        if not two: self.start_role = "a"
        self.e_regex.set_text(p["a_to_b"]["must_match"]); self.e_regex_ba.set_text(p["b_to_a"]["must_match"])
        self.e_regex_ba.state(["!disabled"] if two else ["disabled"])
        self.t_wait.set(p.get("wait_for_me", True))
        self._dirty = False; self.show_dirty()
        self.set_start(self.start_role); self.set_mode(self.mode); self.update_guards()
        for r in ("a", "b"): self.show_match(r)

    def update_guards(self):
        two = self.profile["direction"] == "two_way"
        ab, ba = self.e_regex.text() or "any text", self.e_regex_ba.text() or "any text"
        try: mc = int(self.fields["max_chars"].value())
        except Exception: mc = self.cfg["safety"]["max_chars"]
        self.l_guards.configure(text=f"Checks: A\u2192B must match \u201c{ab}\u201d" + (f" \u00b7 B\u2192A must match \u201c{ba}\u201d" if two else "")
                                + f" \u00b7 at most {mc:,} characters \u00b7 never the same text twice"
                                + (" \u00b7 secrets check on" if self.t_sensitive.get() else " \u00b7 secrets check off") + "  (change in Settings)")

    def _editor(self, p, is_new, test=False):
        d = ProfileEditor(self.root, self.home, p, is_new, self.cfg_path, saved=self.profile_saved)
        if test: self.root.after(200, d.test)
        d.exec()

    def new_profile(self):
        self._editor(profiles.normalize({"name": "New profile", "direction": "two_way", "description": "", "a": {"name": "Source window"}, "b": {"name": "Target window"}}), True)

    def edit_profile(self):
        self._editor(self.profile, False)

    def profile_saved(self, pid):
        self.reload_profiles(pid); self.profile_changed(); self.flash(f"Profile '{pid}' saved.", "success"); self.log.info("profile saved: %s", pid)

    def dup_profile(self):
        name = theme.ask_text(self.root, "Duplicate profile", "Name for the copy:", self.profile["name"] + " (copy)")
        if name and name.strip(): self.profile_saved(profiles.duplicate(self.home, self.profile["id"], name.strip()))

    def rename_profile(self):
        name = theme.ask_text(self.root, "Rename profile", "New name:", self.profile["name"])
        if name and name.strip():
            p = profiles.load(self.home, self.profile["id"]); p["name"] = name.strip(); profiles.save(self.home, p); self.profile_saved(p["id"])

    def delete_profile(self):
        pid = self.profile["id"]
        if pid == profiles.DEFAULT_ID:
            self.flash("The example profile can't be deleted.", "caution"); return
        extra = " Shortcuts that start CPR with this profile will stop working." if pid == profiles.LOCAL_ID else ""
        if not theme.ask(self.root, "Delete profile", f"Delete \u201c{self.profile['name']}\u201d? It is moved to profiles\\.deleted and can be restored from there.{extra}", "Delete", danger=True):
            return
        profiles.delete(self.home, pid); self.reload_profiles(profiles.preferred_id(self.home)); self.profile_changed()
        self.flash("Profile deleted (kept in profiles\\.deleted).", "text")

    def import_profile(self):
        path = filedialog.askopenfilename(parent=self.root, title="Import a profile", initialdir=self.home, filetypes=[("Profiles", "*.json")])
        if not path: return
        try:
            p = profiles.normalize(json.load(open(path, encoding="utf-8"))); p.pop("tested_info", None)
            p["id"] = profiles.unique_id(self.home, profiles.slug(p.get("name") or os.path.splitext(os.path.basename(path))[0]))
            profiles.save(self.home, p); self.profile_saved(p["id"])
        except Exception as e:
            self.flash(f"Couldn't import that file: {e}", "critical")

    def export_profile(self):
        path = filedialog.asksaveasfilename(parent=self.root, title="Export the profile", initialdir=os.path.expanduser("~"),
                                            initialfile=self.profile["id"] + ".json", defaultextension=".json", filetypes=[("Profiles", "*.json")])
        if path:
            try: shutil.copyfile(profiles.path_for(self.home, self.profile["id"]), path); self.flash("Profile exported.", "success")
            except Exception as e: self.flash(f"Couldn't export: {e}", "critical")

    def restore_example(self):
        profiles.save(self.home, profiles.DEFAULT_PROFILE); self.profile_saved(profiles.DEFAULT_ID)

    def open_path(self, p):
        try:
            os.makedirs(p if os.path.splitext(p)[1] == "" else os.path.dirname(p), exist_ok=True); os.startfile(p)
        except Exception as e: self.log.warning("could not open %s: %s", p, e)

    # ---- modes
    def set_mode(self, m):
        if self.running() or self.countdown_left: m = self.mode
        if m == "step": m, self.ask = "live", True
        self.mode = m; self.seg_mode.set(m)
        key = "ask" if (m == "live" and self.ask) else m
        self.badge.set_mode(key); self.b_start.set_text(MODE_VERB[key])
        self.l_modehint.configure(text={"dry-run": "Dry-run: a safe preview. Nothing is clicked, copied, pasted or typed. Shows the text it would send.",
                                        "live": "Live: copies and pastes by itself until the round limit or Stop. CPR shows a Target check first.",
                                        "ask": "Live with Ask me before each paste: real actions, but you confirm every paste and every Enter on the run bar."}[key])
        self.refresh_buttons()

    def set_start(self, k):
        if self.running(): k = self.start_role
        self.start_role = k; self.seg_start.set(k)
        a, b = self.nA(), self.nB()
        self.l_starthint.configure(text=f"First: wait for {a} to finish, then send its text to {b}." if k == "a"
                                   else f"First: wait for {b} to finish, then send its text back to {a}.")

    def running(self): return self.thread is not None and self.thread.is_alive()

    def refresh_buttons(self):
        if not hasattr(self, "b_open_last"): return
        run = self.running(); r = self.relay; aw = bool(r and r.awaiting and run); cd = bool(self.countdown_left); busy = run or cd
        paused = bool(r and r.paused and run)
        self.b_start.set_enabled(not busy); self.b_stop.set_enabled(busy)
        self.b_stop.set_kind("danger" if busy else "secondary")        # red is for Stop only; one primary per view (Start, or Stop while running)
        self.b_start.set_kind("primary" if not busy else "secondary")
        self.b_pause.set_enabled(run and not aw and not paused and self.mode != "dry-run")
        can_go = aw or paused
        self.b_confirm.set_enabled(can_go)
        hand = aw and r.awaiting.get("action") == "handoff"
        self.b_confirm.set_text("\u25b6  &Continue" if (hand or paused or not aw) else "\u2713  &Confirm")
        self.b_confirm.set_kind("primary" if can_go else "secondary")
        for w in (self.b_new, self.b_edit, self.b_manage, self.b_testkey, self.p_a, self.p_b, self.seg_mode, self.seg_start, self.t_ask, self.t_wait):
            w.set_enabled(not busy)
        for w in (self.s_rounds, self.cb_profile):
            w.state(["disabled"] if busy else ["!disabled"])
        if not busy: self.cb_profile.state(["readonly"])
        self.b_open_last.set_enabled(bool(r and r.last_saved))

    # ---- settings
    def mark_dirty(self, *_):
        if not hasattr(self, "l_dirty"): return
        self._dirty = True; self.show_dirty(); self.update_guards()

    def show_dirty(self):
        if not hasattr(self, "l_dirty"): return
        try: self.tabs.tab(1, text="Settings \u25cf" if self._dirty else "Settings")
        except tk.TclError: pass
        self.l_dirty.configure(text="\u26a0 Unsaved changes \u2014 they apply to the next Start. Save as defaults to keep them." if self._dirty else "")
        self.b_revert.set_enabled(self._dirty)

    def apply_settings(self, cfg):
        """Settings tab values -> a loaded cfg (used by Start and by Save as defaults)."""
        f = self.fields
        cfg["poll_interval_s"] = float(f["poll"].value()); w = cfg.setdefault("waits", {})
        w["a_timeout_s"] = int(f["a_to"].value() * 60); w["b_timeout_s"] = int(f["b_to"].value() * 60)
        w["busy_start_timeout_s"] = int(f["busy_to"].value()); w["stable_polls"] = int(f["stable"].value())
        s = cfg.setdefault("safety", {}); s["max_chars"] = int(f["max_chars"].value()); s["autostart_countdown_s"] = int(f["countdown"].value())
        s["sensitive_guard"] = self.t_sensitive.get(); s["pause_on_user_activity"] = self.t_user.get()
        cfg.setdefault("privacy", {}).update(save_full_text=self.t_save_text.get(), log_text_preview=self.t_log_text.get(),
                                             restore_clipboard=self.t_restore.get(), hide_from_clipboard_history=self.t_history.get(),
                                             keep_days=int(f["keep_days"].value()))
        cfg["pixel_check"] = self.t_pixel.get(); u = cfg.setdefault("uia", {})
        u["copy_click_fallback"] = self.t_click.get(); u["paste_value_fallback"] = self.t_value.get()
        hk = cfg.setdefault("hotkeys", {})
        for k, e in self.key_edits.items():
            try:
                hotkeys.parse(e.text()); hk[k] = e.text().strip()
            except ValueError:
                pass
        hk.pop("start_pause", None)
        if not hk.get("stop"): hk["stop"] = "F9"
        cfg.setdefault("ui", {})["text_scale"] = [1.0, 1.15, 1.3, 1.5][max(0, self.cb_scale.current())]
        cfg.setdefault("run", {})["ask_before_paste"] = bool(self.ask)
        return cfg

    def profile_guards(self, p):
        p = dict(p); p["a_to_b"] = {"must_match": self.e_regex.text()}; p["b_to_a"] = {"must_match": self.e_regex_ba.text()}
        p["wait_for_me"] = self.t_wait.get(); return p

    def save_settings(self):
        for e in (self.e_regex, self.e_regex_ba):
            try: re.compile(e.text())
            except re.error as ex:
                self.flash(f"That check pattern has an error ({ex}). Nothing was saved.", "critical"); return
        try:
            for k in ("poll", "a_to", "b_to", "busy_to", "stable", "max_chars", "countdown", "keep_days"): self.fields[k].value()
        except Exception:
            self.flash("A number in Settings isn't valid. Nothing was saved.", "critical"); return
        if not self.write_cfg(self.apply_settings):
            return
        try:
            p = json.load(open(profiles.path_for(self.home, self.profile["id"]), encoding="utf-8"))
            if (p.get("a_to_b", {}).get("must_match", ""), p.get("b_to_a", {}).get("must_match", "")) != (self.e_regex.text(), self.e_regex_ba.text()):
                profiles.save(self.home, self.profile_guards(p))
            self.profile = profiles.load(self.home, self.profile["id"]); self.cfg["profile"] = self.profile
        except PermissionError:
            self.flash("Couldn't save the profile: the folder is read-only.", "critical"); return
        except Exception as e:
            self.flash(f"Couldn't save the profile checks: {e}", "critical"); return
        self.keys = hotkeys.keys_from_cfg(json.load(open(self.cfg_path, encoding="utf-8")))
        self.hk.unregister("start"); self.register_idle_keys(); self.stop_status = self.hk.probe(self.keys["stop"]); self.update_keywarn(); self.update_keys_hint()
        self._dirty = False; self.show_dirty(); self.check_key_fields(); self.log.info("Settings saved to %s", self.cfg_path); self.flash("Settings saved.", "success")

    def revert_settings(self):
        if self.running(): return
        if theme.ask(self.root, "Revert settings", "Discard your unsaved changes?", "Discard"):
            self.cfg = R.load_cfg(self.cfg_path, profile=self.profile["id"], home=self.home, strict=False)
            for w in self.settings_scroll.inner.winfo_children(): w.destroy()
            self._settings_page(self.settings_scroll.inner); self.apply_profile(); self.show_dirty(); self.flash("Settings reverted.", "caution")

    def clear_rounds(self):
        d = os.path.join(self.home, "logs", "rounds")
        n = len(os.listdir(d)) if os.path.isdir(d) else 0
        if not n:
            self.flash("There are no saved texts.", "text"); return
        if theme.ask(self.root, "Delete saved texts", f"Delete {n} saved text file(s) in logs\\rounds? This can't be undone.", "Delete", danger=True):
            for f in os.listdir(d):
                try: os.remove(os.path.join(d, f))
                except OSError: pass
            self.flash("Saved texts deleted.", "success")

    def flash(self, text, colour):
        """Status line: a symbol + words + colour (the symbol carries the meaning, colour only repeats it)."""
        self.l_status.configure(text=text); set_colour(self.l_status, colour)
        self.ic_status.configure(text=STATUS_ICON.get(colour, "\u2139")); set_colour(self.ic_status, colour)

    # ---- run control
    def build_run_cfg(self):
        cfg = R.load_cfg(self.cfg_path, int(self.s_rounds.value()), profile=self.profile_guards(self.profile), home=self.home)
        cfg = self.apply_settings(cfg); cfg["safety"]["max_rounds"] = int(self.s_rounds.value())
        return cfg

    def request_start(self):
        """Start button / Ctrl+Enter / start hotkey / --autostart. Live goes through the Target check first."""
        if self.running() or self.countdown_left: return
        try:
            cfg = self.build_run_cfg()
        except Exception as e:
            self.flash(f"The profile needs attention before it can run: {e}", "critical"); self.tabs.select(0); return
        self.keys = hotkeys.keys_from_cfg(cfg); pins = {}
        if self.mode == "live":
            self.stop_status = self.hk.probe(self.keys["stop"]); self.update_keywarn()
            d = TargetCheck(self.root, self.cfg_path, self.home, cfg["profile"], self.mode, cfg["safety"]["max_rounds"], self.stop_status, cfg, ask=self.ask)
            if not d.exec():
                self.flash("Not started. Nothing was sent.", "muted"); return
            pins = d.pins
            if self.args.autostart and not self.ask and cfg["safety"].get("autostart_countdown_s", 5) > 0:
                return self.start_countdown(cfg, pins)
        self.begin(cfg, pins)

    def start_countdown(self, cfg, pins):
        self._pending = (cfg, pins); self.countdown_left = int(cfg["safety"].get("autostart_countdown_s", 5))
        self.ev_stop.clear(); R.start_hotkeys(self.hk, cfg, self.ev_toggle, self.ev_stop)
        self.hud.countdown(self.countdown_left)
        self.flash(f"Live starts in {self.countdown_left} s \u2014 press Stop or {hotkeys.label(self.keys['stop'])} to cancel.", "caution")
        self._count_job = self.root.after(1000, self.count_tick); self.refresh_buttons()

    def count_tick(self):
        self._count_job = None
        if self.ev_stop.is_set():
            return self.cancel_countdown()
        self.countdown_left -= 1
        if self.countdown_left <= 0:
            self.countdown_left = 0; cfg, pins = self._pending; self.begin(cfg, pins, keys_done=True)
        else:
            self.hud.countdown(self.countdown_left); self._count_job = self.root.after(1000, self.count_tick)

    def cancel_countdown(self):
        if self._count_job:
            self.root.after_cancel(self._count_job); self._count_job = None
        self.countdown_left = 0; self.ev_stop.clear()
        for k in ("stop", "pause"): self.hk.unregister(k)
        self.hud.stopped("Live start cancelled \u2014 nothing was sent.", ok=True); self.flash("Live start cancelled. Nothing was sent.", "text"); self.refresh_buttons()

    def begin(self, cfg, pins, keys_done=False):
        self.cfg = cfg; self.profile = cfg["profile"]
        for e in (self.ev_stop, self.ev_toggle, self.ev_confirm, self.ev_skip): e.clear()
        self.result, self.stopping = None, False; self.halt.hide(); self.reh_card.pack_forget()
        if not keys_done:
            R.start_hotkeys(self.hk, cfg, self.ev_toggle, self.ev_stop)
        ask = self.ask and self.mode == "live"
        self.relay = R.Relay(cfg, self.mode, self.log, self.ev_toggle, self.ev_stop, paused=False, ev_confirm=self.ev_confirm, ev_skip=self.ev_skip,
                             pins=pins, hotkey_mgr=self.hk, allow_once=self.allow_once, ask=ask, wait_for_me=self.t_wait.get())
        self.log.info("MODE=%s%s profile=%s start_at=%s max_rounds=%d wait_for_me=%s stop key=%s", self.mode, " (ask before each paste)" if ask else "",
                      self.profile["name"], self.start_role, cfg["safety"]["max_rounds"], self.t_wait.get(), "ready" if self.hk.is_ready("stop") else "NOT available")
        secs = self.args.seconds if self.mode == "dry-run" else 0
        self.started_at = self.phase_since = time.time(); self.last_phase = "idle"; relay, start = self.relay, self.start_role

        def work():
            try:
                import pythoncom; pythoncom.CoInitialize()
            except Exception: pass
            try: res = R.run_session(relay, start, secs)
            except Exception as e: res = f"internal error: {e}"
            self.done_q.put(res)
        self.thread = threading.Thread(target=work, daemon=True); self.thread.start()
        if self.mode != "dry-run":
            self.hud.running()
        self.flash("Dry-run running \u2014 nothing will be sent." if self.mode == "dry-run" else
                   "Live run started \u2014 confirm each paste on the run bar." if ask else "Live run started.", "caution")
        self.refresh_buttons()

    def stop(self):
        if self.countdown_left:
            return self.cancel_countdown()
        if self.running():
            self.ev_stop.set(); self.stopping = True; self.flash("Stopping\u2026 (finishing the current check)", "caution")

    def on_done(self, reason):
        self.result = reason
        for k in ("stop", "pause", "confirm"): self.hk.unregister(k)
        r = self.relay; h = (r.halt if r else None) or {}; code = h.get("code")
        names = r.names() if r else {"a": self.nA(), "b": self.nB()}
        if self.mode == "dry-run" and r is not None and r.rehearsal:
            self.show_rehearsal(r.rehearsal)
        if self.mode == "live" and r is not None and r.ask and r.completed_rounds >= 1 and os.path.exists(profiles.path_for(self.home, self.profile["id"])):
            try:
                profiles.mark_tested(self.home, self.profile["id"], r.completed_rounds); self.profile = profiles.load(self.home, self.profile["id"])
                self.log.info("profile marked as tested (%d round(s) with Ask me before each paste)", r.completed_rounds); self.apply_profile()
            except Exception as e:
                self.log.warning("could not mark the profile as tested: %s", e)
        if reason:
            ex = messages.explain(code, reason, names, h.get("progress"), h.get("extra"))
            ok = code == "user_stop"; pr = h.get("progress") or {}
            if ok and pr:
                ex["body"] = "You pressed Stop. " + ("Enter was pressed, so the last text was sent." if pr.get("entered") is True else
                                                     "The last text was pasted but Enter was not pressed \u2014 it is still in the message box." if pr.get("pasted") else
                                                     "Nothing was pasted.")
            self.halt.show_halt(ex, ok, before=self.panels)
            self.flash("Stopped by you." if ok else "Stopped: " + ex["title"] + ". See the report on the Relay tab.", "text" if ok else "critical")
            if self.mode != "dry-run":
                self.hud.stopped(("\u25a0 Stopped by you" if ok else "\u26a0 Stopped: " + ex["title"]), ok)
                self.root.after(8000, lambda: (not self.running()) and self.hud.hide())
                if not ok: self.set_mode("dry-run")
            if not ok: theme.flash_taskbar(self.root)
            self.tabs.select(0); self.relay_scroll.see(self.halt)
        else:
            msg = "Finished: all rounds done." if self.mode != "dry-run" else "Dry-run finished. Nothing was sent."
            self.flash(msg, "success")
            if self.mode != "dry-run":
                self.hud.stopped("\u2713 " + msg, True); self.root.after(6000, lambda: (not self.running()) and self.hud.hide())
        self.stopping = False; self.register_idle_keys(); self.refresh_buttons()
        if self.args.seconds and not self.args.screenshot and self.mode == "dry-run": self.root.after(400, self.close)

    def show_rehearsal(self, reh):
        out = []
        for role in ("a", "b"):
            d = reh.get(role) or {}; nm = self.profile[role]["name"]
            if not d.get("found"):
                out.append(f"{nm}: \u2717 {d.get('error', 'not found')}"); continue
            line = f"{nm} \u2014 \u201c{d['title'][:80]}\u201d" + (f"  \u26a0 {d['n']} windows match" if d.get("n", 1) > 1 else "")
            line += "\nMessage box: " + (("found, " + ("empty" if d["composer_empty"] else "has text")) if d["composer"] else "\u2717 not found")
            if d["text"]:
                line += f"\nWould take {len(d['text']):,} characters: {d['preview'][:300]}\n"
                line += " \u00b7 ".join(("\u2713 " if v["ok"] else "\u2717 ") + v["label"] for v in d["verdicts"])
            else:
                line += f"\nNothing to take right now ({d['how']})"
            out.append(line)
        self.reh_lines.configure(text="\n\n".join(out))
        if not self.reh_card.winfo_manager(): self.reh_card.pack(fill="x", padx=(px(4), px(12)), pady=(0, px(8)), before=self.run_hdr)

    def halt_action(self, k):
        r = self.relay; h = (r.halt if r else None) or {}
        if k == "open_log": self.open_path(os.path.join(self.home, "logs", "relay.log"))
        elif k == "open_text" and (h.get("progress") or {}).get("saved"): self.open_path(h["progress"]["saved"])
        elif k == "allow_once" and (h.get("extra") or {}).get("hash"):
            self.allow_once.add(h["extra"]["hash"]); self.flash("Allowed once. Press Start to send it.", "text"); self.halt.hide()
        elif k in ("pick_window", "edit_profile"): self.edit_profile()
        elif k == "test_profile": self._editor(self.profile, False, test=True)
        elif k == "copy_details":
            self.root.clipboard_clear()
            self.root.clipboard_append(f"{APP_TITLE} {__version__}\n{self.halt.title.cget('text')}\n{self.halt.text.cget('text')}\n{self.halt.did.cget('text')}\n{h.get('reason', '')}")
            self.flash("Details copied.", "success")

    # ---- log
    def on_log(self, level, text):
        self.raw_log.append((level, text)); self.raw_log = self.raw_log[-3000:]
        if hasattr(self, "log_view"): self._append_log(level, text)

    def _append_log(self, level, text):
        tag = {"WARNING": "caution", "ERROR": "critical", "CRITICAL": "critical"}.get(level, "text")
        mark = {"caution": "\u26a0 ", "critical": "\u2717 "}.get(tag, "")
        if not self.t_showtext.get(): text = redact(text)
        ts, rest = (text[:19], text[19:]) if len(text) > 20 else ("", text)
        v = self.log_view; end = v.yview()[1] > 0.98
        v.configure(state="normal"); v.insert("end", ts, "ts"); v.insert("end", " " + mark + rest.lstrip() + "\n", tag)
        n = int(v.index("end-1c").split(".")[0])
        if n > 3000: v.delete("1.0", f"{n - 3000}.0")
        v.configure(state="disabled")
        if end: v.see("end")

    def rerender_log(self):
        v = self.log_view; v.configure(state="normal"); v.delete("1.0", "end"); v.configure(state="disabled")
        for lv, t in self.raw_log: self._append_log(lv, t)

    def copy_log(self):
        self.root.clipboard_clear(); self.root.clipboard_append("\n".join(redact(t) for _, t in self.raw_log))
        self.flash("Log copied with titles and text hidden.", "success")

    # ---- periodic refresh
    def phase_text(self, ph):
        A, B = self.nA(), self.nB()
        return {"idle": "Idle", "watching": "Watching both windows (Dry-run: nothing is sent)",
                "wait_a": f"Waiting for {A} to finish", "to_b": f"Taking {A}'s text and pasting it into {B}",
                "b_start": f"Waiting for {B} to start working", "wait_b": f"Waiting for {B} to finish",
                "to_a": f"Taking {B}'s text and pasting it into {A}", "a_start": f"Waiting for {A} to start replying",
                "a_change": f"Waiting for new text in {A}", "finished": "Finished all rounds"}.get(ph, ph)

    def tick(self):
        try:
            self._tick()
        finally:
            self.root.after(250, self.tick)

    def _tick(self):
        while True:
            try: lv, t = self.bridge.q.get_nowait()
            except queue.Empty: break
            self.on_log(lv, t)
        while True:
            try: res = self.done_q.get_nowait()
            except queue.Empty: break
            self.thread.join(timeout=1); self.on_done(res)
        if not self.running() and not self.countdown_left:
            if self.ev_start.is_set(): self.ev_start.clear(); self.bring_to_front(); self.request_start()
            if self.ev_stop.is_set(): self.ev_stop.clear()
        r = self.relay; look = r.last_look if r else {}; run = self.running()
        self.p_a.show_look(look.get("a") if r else None, bool(self.profile["a"]["stop_text"]), run)
        self.p_b.show_look(look.get("b") if r else None, bool(self.profile["b"]["stop_text"]), run)
        two = self.profile["direction"] == "two_way"
        ph = r.phase if (r and run) else "idle"
        if ph != self.last_phase: self.last_phase, self.phase_since = ph, time.time()
        txt = self.phase_text(ph); aw = r.awaiting if (r and run) else None
        ck = hotkeys.label(r.continue_key()) if (r and run and r.continue_key()) else ""
        if aw and aw.get("action") == "handoff":
            txt = f"Waiting for you: do the action in {aw.get('dest')}, then press Continue" + (f" ({ck})" if ck else "")
        elif aw:
            txt = "Waiting for you: confirm on the run bar (or the Confirm button)"
        elif r and r.paused and run:
            txt = "Paused \u2014 use your windows freely, then press Continue" + (f" ({ck})" if ck else "")
        elif r and run and r.waiting_for_user:
            txt = "Waiting \u2014 you're using the keyboard or mouse; CPR types when you stop"
        if self.stopping and run: txt = "Stopping\u2026"
        self.l_phase.configure(text=txt)
        step = ({"wait_a": 0, "a_start": 0, "to_b": 1, "b_start": 2, "wait_b": 2, "to_a": 3} if two else {"wait_a": 0, "a_change": 0, "to_b": 1}).get(ph, -1)
        if step != self.steps.active: self.steps.set_active(step)
        frac = ({"wait_a": 0.0, "to_b": 0.25, "b_start": 0.4, "wait_b": 0.5, "to_a": 0.75, "a_start": 0.9, "finished": 1.0} if two
                else {"wait_a": 0.0, "to_b": 0.5, "a_change": 0.85, "finished": 1.0})
        rtxt = ""
        if r and run and ph in frac:
            n = max(1, r.cfg["safety"]["max_rounds"]); rtxt = f"Round {r.round} / {n}"
            self.m_round.set_value(((r.round - 1) + frac[ph]) / n * 100); self.l_round.configure(text=rtxt)
        elif not run: self.l_round.configure(text="Dry-run: no rounds" if self.mode == "dry-run" else "-")
        lim = {"wait_a": "a_timeout_s", "wait_b": "b_timeout_s", "b_start": "busy_start_timeout_s", "a_start": "busy_start_timeout_s", "a_change": "a_timeout_s"}.get(ph)
        if r and run and lim and not aw:
            el, tot = time.time() - self.phase_since, r.w.get(lim, 1800)
            self.m_wait.set_value(el / max(1, tot) * 100); self.l_wait.configure(text=f"{R.fmt_dur(el)} / {R.fmt_dur(tot)}")
        else:
            self.m_wait.set_value(0); self.l_wait.configure(text="-")
        if r and r.last_saved:
            pv = (r.progress or {}).get("preview", "")
            self.l_last.configure(text=(pv[:160] if (pv and self.t_showtext.get()) else "Saved") + f"  ({os.path.basename(r.last_saved)})")
        self.l_time.configure(text=f"Running {R.fmt_dur(time.time() - self.started_at)}" if run else "")
        if run and self.mode != "dry-run":
            self.hud.set_run(self.mode, rtxt, txt, bool(r.paused), True, ask=r.ask)
            self.hud.set_prompt(aw, r.continue_key(), bool(r.paused), self.keys.get("pause", ""))
            want = bool(aw) or bool(r.paused)
            if want and not self._alerted: theme.flash_taskbar(self.root)
            self._alerted = want
        self.refresh_buttons()

    def close(self):
        if self.running():
            if not theme.ask(self.root, "Stop and quit?", "A run is active. Stop it and quit CPR?", "Stop and quit", danger=True):
                return
            self.ev_stop.set(); self.thread.join(timeout=3)
        if not self.args.screenshot:
            r = self.root
            if r.state() == "normal":
                g = [r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height()]
                self.write_cfg(lambda c: c.setdefault("ui", {}).update(geometry=g))
        self.hk.unregister_all()
        try: self.hud.destroy()
        except tk.TclError: pass
        self.root.destroy()


# ------------------------------------------------------------------ start-up
_MUTEX = []


def single_instance(home):
    """True if this is the only CPR window for this folder; otherwise bring the other one to the front."""
    if sys.platform != "win32":
        return True
    import hashlib
    name = "Local\\CPR-" + hashlib.sha1(os.path.abspath(home).lower().encode()).hexdigest()[:12]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    h = k32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        hw = ctypes.windll.user32.FindWindowW(None, APP_TITLE)
        if hw:
            ctypes.windll.user32.ShowWindow(hw, 9); ctypes.windll.user32.SetForegroundWindow(hw)
        return False
    _MUTEX.append(h); return True


def save_shot(top, path):
    """Save a PNG of a Tk toplevel (dev aid for docs screenshots): the screen area it covers (it is kept on top)."""
    top.update_idletasks(); top.update()
    x, y = top.winfo_rootx(), top.winfo_rooty(); r = (x, y, x + top.winfo_width(), y + top.winfo_height())
    if sys.platform == "win32":
        if not top.overrideredirect():
            try:                                            # the visible frame incl. title bar, without the invisible resize borders
                import ctypes.wintypes as wt
                rc = wt.RECT()
                if ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(theme.hwnd_of(top)), 9, ctypes.byref(rc), ctypes.sizeof(rc)) == 0 and rc.right > rc.left:
                    r = (rc.left, rc.top, rc.right, rc.bottom)
            except Exception: pass
        detect.capture_screen(r).to_png(path)
    else:
        import subprocess
        try: subprocess.run(["import", "-window", "root", "-crop", f"{r[2] - r[0]}x{r[3] - r[1]}+{r[0]}+{r[1]}", path], check=False)
        except OSError: pass


def make_root(args):
    try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CopyPasteRelay.App")
    except Exception: pass
    try: ui = json.load(open(args.config, encoding="utf-8")).get("ui", {})
    except Exception: ui = {}
    root = tk.Tk(className="CPR"); root.withdraw()
    theme.init(root, ui.get("text_scale", 1.0), ui.get("reduce_motion", False))
    return root


def run(args, mode, home):
    if not args.screenshot and not single_instance(home):
        return 0
    root = make_root(args)
    win = Window(root, args, mode, home)
    if args.screenshot:     # dev aid: keep the window on top (and away from the screen edge) so a screen capture shows only CPR
        root.attributes("-topmost", True)
        root.geometry("+160+80")
    root.deiconify()
    win.log.info("colours: %s, animations: %s", "Windows high contrast" if theme.STATE["hc"] else "CPR high contrast", "on" if theme.motion_on() else "off")
    dev_aids(win, args, home)
    root.mainloop()
    return 0


def dev_aids(win, args, home):
    """Environment switches used to make the docs screenshots and by the smoke tests. None of them writes a profile."""
    root, env = win.root, os.environ
    tab = int(env.get("CPR_TAB", "0") or 0)
    if tab: win.tabs.select(tab)
    size = env.get("CPR_SIZE", "")
    if "x" in size:
        w, h = [int(x) for x in size.split("x")]; root.geometry(f"{w}x{h}")
    scroll_to = env.get("CPR_SCROLL", "")
    if scroll_to:
        def do_scroll():
            h = win.section_hdrs.get(scroll_to)
            if h is not None: win.settings_scroll.see(h)
        root.after(600, do_scroll)
    demo = env.get("CPR_DEMO", "")
    if demo == "halt":
        win.halt.show_halt(messages.explain("composer_not_empty", "destination composer is not empty (would clobber a draft)", {"a": win.nA(), "b": win.nB()},
                                            {"src": "a", "dest": "b", "copied": True, "saved": "x"}), before=win.panels)
    delay = int((args.seconds or 6) * 1000)
    if demo == "pick" and args.screenshot:
        # lw_pick: point at a window (CPR_PICK_TITLE), show the picker over it, capture that area; then show the result in the main window
        title = env.get("CPR_PICK_TITLE", ""); role = env.get("CPR_ROLE", "b")
        hits = [w for w in detect.list_windows() if title and title in w["title"]] if sys.platform == "win32" else []

        def start():
            if not hits: win.log.warning("demo: no window titled %r", title); return
            r = detect.window_rect(hits[0]["hwnd"]); cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            ctypes.windll.user32.SetCursorPos(cx, cy)
            # a plain backdrop (CPR's own window, so the picker ignores it) right under the picked window, so nothing
            # else on the screen ends up in the shot
            m = px(24); bd = tk.Toplevel(root); bd.overrideredirect(True); bd.configure(bg=C["bg"])
            bd.geometry(f"{r[2] - r[0] + 2 * m}x{r[3] - r[1] + 2 * m}+{r[0] - m}+{r[1] - m}"); bd.update_idletasks()
            u32 = ctypes.windll.user32; u32.SetWindowPos(u32.GetAncestor(bd.winfo_id(), 2), hits[0]["hwnd"], 0, 0, 0, 0, 0x13)
            own = os.getpid()
            p = picker.pick(root, [root, win.hud], lambda hit: None, hit_test=lambda x, y: detect.window_at(x, y, own_pid=own))

            def grab():
                area = (max(r[0] - m, 0), max(r[1] - m, 0), r[2] + m, r[3] + m)
                detect.capture_screen(area).to_png(args.screenshot.replace(".png", "_hover.png"))
                hit = p.hit; p.finish(None); bd.destroy()
                if hit:
                    spec = picker.spec_for(hit); panel = win.p_a if role == "a" else win.p_b
                    panel.set_match(*picker.match_text(spec, detect.find_windows(spec)))
                    win.flash(f"{win.profile[role]['name']}: window saved to the profile. " + picker.match_text(spec, detect.find_windows(spec))[0], "success")
            root.after(1500, grab)
        root.after(800, start)
    dlg = env.get("CPR_DIALOG", "")
    if dlg:
        def open_dlg():
            d, target = None, None
            hud = win.hud
            ex_prev = guards.preview("Here is the example text that would be pasted. It is shown so you can check it before anything is sent.")
            if dlg == "editor": d = ProfileEditor(root, home, win.profile, False, args.config)
            elif dlg == "picker": d = WindowPicker(root)
            elif dlg == "about": d = AboutDialog(root, home, win.hk.status)
            elif dlg == "guide": d = FirstRunGuide(root, home, win.stop_status, args.config)
            elif dlg == "target":
                cfg = win.build_run_cfg()
                d = TargetCheck(root, args.config, home, cfg["profile"], "live", cfg["safety"]["max_rounds"], win.stop_status, cfg, ask=env.get("CPR_ASK") == "1")
                if env.get("CPR_ACK") == "1":       # show the switches turned on (for the enabled-start screenshot)
                    for k, t in (("untested", d.ack_untested), ("stop", d.ack_stop)):
                        if d.ack_shown.get(k): t.set(True, notify=True)
            elif dlg in ("hud", "hud_prompt", "wait", "wait_timeout", "paused"):
                target = hud; hud.running()
                if dlg == "hud":
                    hud.set_run("live", "Round 1 / 3", f"Waiting for {win.nB()} to finish", False, True)
                elif dlg == "hud_prompt":
                    hud.set_run("live", "Round 1 / 3", f"Taking {win.nA()}'s text and pasting it into {win.nB()}", False, True, ask=True)
                    hud.set_prompt(dict(action="paste", dest=win.nB(), title="Example target window", chars=1234, composer="Message", preview=ex_prev), "F7")
                elif dlg == "wait":
                    note = env.get("CPR_NOTE", "Click Approve in the example window.")
                    hud.set_run("live", "Round 1 / 3", f"Waiting for you: do the action in {win.nB()}, then press Continue (F7)", False, True)
                    hud.set_prompt(dict(action="handoff", kind="step", dest=win.nB(), role="b", title="Example target window",
                                        why="This profile hands off to you before CPR pastes here.", note=note, skippable=True), "F7")
                elif dlg == "wait_timeout":
                    hud.set_run("live", "Round 2 / 3", f"Waiting for you: do the action in {win.nB()}, then press Continue (F7)", False, True)
                    hud.set_prompt(dict(action="handoff", kind="timeout", dest=win.nB(), role="b", title="Example target window",
                                        why=f"{win.nB()} didn't show it was finished within 4 min. It may need you to click something.", note="", skippable=True), "F7")
                else:
                    hud.set_run("live", "Round 1 / 3", "Paused \u2014 use your windows freely, then press Continue (F7)", True, True)
                    hud.set_prompt(None, "F7", True, "F8")
                hud.place(); hud.show()
            else:
                ro = env.get("CPR_ROLE", "b"); f = detect.find_window(win.profile[ro]["window"])
                d = ProbeDialog(root, f[0], f[1], win.profile[ro])
            target = target or d
            ds = env.get("CPR_DLG_SIZE", "")
            if "x" in ds and d is not None: d.minsize(1, 1); d.geometry(ds)
            if d is not None: d.attributes("-topmost", True)

            def shot():
                save_shot(target, args.screenshot.replace(".png", f"_{dlg}.png"))
                try: target.destroy() if d is not None else hud.hide()
                except tk.TclError: pass
            root.after(int(float(env.get("CPR_DIALOG_WAIT", "4")) * 1000), shot)
        root.after(300, open_dlg)
    if args.screenshot:
        def shot():
            save_shot(root, args.screenshot); win.log.info("screenshot saved: %s", args.screenshot)
            win.hk.unregister_all(); root.destroy()
        root.after(delay + (2500 if demo == "pick" else 0), shot)
