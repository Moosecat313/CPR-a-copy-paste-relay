"""CPR GUI (PySide6) - house-style theme (Light / Dark / High contrast, see theme.py). Main window: Relay, Settings and Log tabs, a pinned control dock,
and an always-on-top run bar (hud.py) while a run is active. Dialogs live in dialogs.py, widgets in theme.py."""
import ctypes, html, json, logging, os, re, shutil, sys, threading, time
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QMenu,
                               QMessageBox, QPlainTextEdit, QScrollArea, QSystemTrayIcon, QTabWidget, QVBoxLayout, QWidget)
import detect, guards, hotkeys, messages, profiles, theme
import relay as R
from dialogs import AboutDialog, FirstRunGuide, ProbeDialog, ProfileEditor, TargetCheck, WindowPicker
from hud import Badge, RunHud
from theme import (CAUTION, CRITICAL, MARK, MUTED, SUCCESS, TEXT, Card, GoldButton, InfoBar, Meter, NumberBox, Pill, SegButton,
                   SettingsCard, Steps, Toggle, announce, clamp_to_screen, combo, edit_line, elide, lab, section_header, set_role, type_font)
from version import APP_LONG, APP_NAME, APP_TITLE, __version__

MODE_VERB = {"dry-run": "\u25b6  Start &Dry-run", "step": "\u25b6  Start &Step run", "live": "\u25b6  Start &Live"}


class LogBridge(logging.Handler, QObject):
    line = Signal(str, str)

    def __init__(self):
        logging.Handler.__init__(self); QObject.__init__(self)

    def emit(self, rec):
        try: self.line.emit(rec.levelname, self.format(rec))
        except Exception: pass


def redact(text):
    """Hide quoted text (window titles, message previews) for sharing a log."""
    text = re.sub(r"'[^'\n]{0,400}'", "'\u2039hidden\u203a'", text)
    text = re.sub(r'"[^"\n]{0,400}"', '"\u2039hidden\u203a"', text)
    return re.sub("\u201c[^\u201d\n]{0,400}\u201d", "\u201c\u2039hidden\u203a\u201d", text)


class Panel(Card):
    """One window's live status: name, state pill, full title (elided, tooltip), matches, message box, stop text, time."""
    def __init__(self, role):
        super().__init__(); self.role = role
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 12, 16, 12); lay.setSpacing(4)
        top = QHBoxLayout(); self.head = lab("-", "h2", TEXT); top.addWidget(self.head); top.addStretch()
        self.pill = Pill("Source window" if role == "a" else "Target window"); top.addWidget(self.pill); lay.addLayout(top)
        self.sub = lab("", "small", MUTED); lay.addWidget(self.sub)
        self.title = lab("-", "mono", TEXT); self.title.setMinimumWidth(10); lay.addWidget(self.title)
        self.l1, self.l2, self.l3 = lab("", "small", MUTED), lab("", "small", MUTED), lab("", "small", MUTED)
        for l in (self.l1, self.l2, self.l3): lay.addWidget(l)
        self.asof = lab("", "small", MUTED); lay.addWidget(self.asof)

    def set_names(self, name, sub):
        self.head.setText(name); self.sub.setText(sub); self.pill.who = name

    def show_look(self, d, has_stop_text=False, running=False):
        set_role(self.l3, MUTED)
        if not d:
            self.pill.set_state("idle"); self.title.setFont(type_font("caption")); self.title.setText("Not watching. Start a Dry-run to look at this window."); self.l1.setText(""); self.l2.setText("")
            self.l3.setText(""); self.asof.setText(""); return
        st = d["state"]; self.pill.set_state(st)
        self.title.setFont(type_font("mono" if d.get("title") else "caption"))
        elide(self.title, d.get("title") or d.get("error") or "window not found", self.width() - 40)
        n = d.get("n", 1)
        self.l1.setText("" if st == "not_found" else (f"\u26a0 {n} windows match \u2014 you'll be asked which one" if n > 1 else "1 matching window"))
        set_role(self.l1, (CAUTION if n > 1 else MUTED))
        if st == "not_found":
            self.l2.setText("Open it and keep it on screen; CPR picks it up automatically.")
        elif not d.get("has_composer", True):
            self.l2.setText("\u2717 Message box not found")
        else:
            self.l2.setText("Message box: " + ("empty" if d.get("composer_empty") else "\u26a0 has text in it (CPR won't paste over it)"))
        if has_stop_text:
            if d.get("banner"):
                self.l3.setText("\u26a0 Stop message on screen: " + d["banner"][:50]); set_role(self.l3, CRITICAL)
            else:
                self.l3.setText("No stop message on screen")
        else:
            self.l3.setText("")
        t = d.get("time")
        self.asof.setText(("Live" if running else "Last seen") + (f" \u00b7 as of {time.strftime('%H:%M:%S', time.localtime(t))}" if t else ""))


class HaltCard(Card):
    """Persistent report after a halt: what happened, what was and wasn't done, and what to do next."""
    action = Signal(str)
    LABELS = {"open_text": "Open the text", "open_log": "Open the log", "allow_once": "Allow this text once", "pick_window": "Choose the window",
              "edit_profile": "Edit profile", "test_profile": "Test this profile", "copy_details": "Copy details", "details": "Details"}

    def __init__(self):
        super().__init__(border=CRITICAL)
        v = QVBoxLayout(self); v.setContentsMargins(20, 12, 16, 12); v.setSpacing(4)
        top = QHBoxLayout(); self.title = lab("", "h2", CRITICAL); top.addWidget(self.title, 1)
        self.when = lab("", "small", MUTED); top.addWidget(self.when)
        x = GoldButton("Dismiss", False, 90, 32, kind="subtle"); x.clicked.connect(self.hide); top.addWidget(x); v.addLayout(top)
        self.body = lab("", "body", TEXT, wrap=True); v.addWidget(self.body)
        self.did = lab("", "small", TEXT, wrap=True); v.addWidget(self.did)
        self.tech = lab("", "mono", MUTED, wrap=True); self.tech.setTextInteractionFlags(Qt.TextSelectableByMouse); self.tech.hide(); v.addWidget(self.tech)
        self.row = QHBoxLayout(); self.row.setSpacing(8); v.addLayout(self.row); self.btns = []

    def show_halt(self, ex, ok=False):
        self.title.setText(("\u25a0 " if ok else "\u26a0 ") + ex["title"]); set_role(self.title, (TEXT if ok else CRITICAL))
        self.border = MUTED if ok else CRITICAL
        self.body.setText(ex["body"]); self.did.setText("\n".join(ex["did"])); self.did.setVisible(bool(ex["did"]))
        self.tech.setText("Details: " + ex["technical"]); self.tech.hide(); self.when.setText(time.strftime("%H:%M:%S"))
        while self.row.count():
            it = self.row.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        self.btns = []
        for a in ex["actions"] + (["details"] if ex["technical"] else []):
            b = GoldButton(self.LABELS[a], False, None, 32); b.clicked.connect(lambda _=False, k=a: self._act(k))
            self.row.addWidget(b); self.btns.append(b)
        self.row.addStretch(); self.show(); self.update(); announce(self.title, ex["title"] + ". " + ex["body"])

    def _act(self, k):
        if k == "details": self.tech.setVisible(not self.tech.isVisible())
        else: self.action.emit(k)


class Window(QWidget):
    done = Signal(object)

    def __init__(self, args, mode, home):
        super().__init__()
        self.args, self.home = args, home
        self.setWindowTitle(APP_TITLE); self.setMinimumSize(640, 480)
        self.setWindowIcon(QApplication.instance().windowIcon())       # themed; follows the Windows theme (theme.app_icon)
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
        self.bridge = LogBridge(); self.bridge.line.connect(self.on_log)
        self.raw_log = []
        self.log = R.setup_log(self.cfg["paths"]["log"], console=False, extra=self.bridge)
        self.hk = hotkeys.HotkeyManager(self.log)
        self.keys = hotkeys.keys_from_cfg(self.cfg)
        self.stop_status = self.hk.probe(self.keys["stop"])
        self.hud = RunHud()
        self.hud.confirm.connect(self.ev_confirm.set); self.hud.skip.connect(self.ev_skip.set); self.hud.stop.connect(self.stop)
        self.hud.pause.connect(self.ev_toggle.set); self.hud.show_main.connect(self.bring_to_front)
        self._mica = False
        if theme.STATE["mica"] and theme.mica_available() and theme.STATE["mode"] != "hc" and os.environ.get("CPR_MICA", "1") != "0":
            self.setAttribute(Qt.WA_TranslucentBackground)       # lets the Mica backdrop show through the window background
        self._build(mode)
        theme.signals().changed.connect(self.on_theme)
        theme.signals().icon.connect(lambda ic: getattr(self, "tray", None) is not None and self.tray.setIcon(ic))
        self.log.info("CPR %s  project dir: %s  (frozen=%s)  profile: %s", __version__, home, getattr(sys, "frozen", False), self.profile["name"])
        if not self.stop_status[0]:
            self.log.warning("stop key %s is not available: %s", hotkeys.label(self.keys["stop"]), self.stop_status[1])
        R.prune_rounds(self.cfg, self.log)
        self.apply_profile(); self.register_idle_keys()
        self.done.connect(self.on_done)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(400)
        self.count_timer = QTimer(self); self.count_timer.timeout.connect(self.count_tick)
        self._tray()
        g = ui.get("geometry")
        if g and len(g) == 4:
            self.setGeometry(*g)
            scr = (self.screen() or QApplication.primaryScreen()).availableGeometry()
            if not scr.intersects(self.frameGeometry()): clamp_to_screen(self, 900, 780)
        else:
            clamp_to_screen(self, 900, 780)
        if args.autostart:
            QTimer.singleShot(600, self.request_start)
        elif not ui.get("first_run_done") and not os.path.exists(profiles.path_for(home, profiles.LOCAL_ID)) and not args.screenshot:
            QTimer.singleShot(700, self.first_run)

    def nA(self): return self.profile["a"]["name"]
    def nB(self): return self.profile["b"]["name"]

    # ---- layout
    def _build(self, mode):
        root = QVBoxLayout(self); root.setContentsMargins(16, 8, 16, 12); root.setSpacing(8)
        head = QHBoxLayout(); head.setContentsMargins(0, 0, 0, 0); head.setSpacing(12)
        self.logo = theme.LogoMark(44); self.logo.setAccessibleName(APP_NAME + " logo"); head.addWidget(self.logo, 0, Qt.AlignVCenter)   # themed, swaps live
        t = lab(APP_NAME, "subtitle", MARK); t.setAccessibleName(APP_NAME); head.addWidget(t)       # the brand mark (navy / gold)
        tcol = QVBoxLayout(); tcol.setSpacing(0); tcol.addStretch(); self.l_long = lab(APP_LONG, "body", TEXT); tcol.addWidget(self.l_long)
        self.l_sub = lab("", "small", MUTED); tcol.addWidget(self.l_sub); tcol.addStretch()
        head.addLayout(tcol, 1)
        self.badge = Badge(); head.addWidget(self.badge, 0, Qt.AlignVCenter)
        hb = GoldButton("&Help", False, 72, 32, tip="Keyboard shortcuts, version and files (F1)"); hb.clicked.connect(self.about); head.addWidget(hb)
        mb = GoldButton("\u22ef", False, 40, 32, kind="subtle", tip="More"); mb.setAccessibleName("More options"); head.addWidget(mb)
        m = QMenu(self)
        for txt, fn in (("Open logs folder", lambda: self.open_path(os.path.join(self.home, "logs"))), ("Open config.json", lambda: self.open_path(self.cfg_path)),
                        ("Open profiles folder", lambda: self.open_path(os.path.join(self.home, "profiles"))), (None, None),
                        ("Setup guide\u2026", self.first_run), ("About CPR\u2026", self.about)):
            if txt is None: m.addSeparator()
            else:
                a = QAction(txt, self); a.triggered.connect(fn); m.addAction(a)
        mb.setMenu(m); root.addLayout(head)
        self.keywarn = InfoBar("warning", "Stop key not available"); root.addWidget(self.keywarn)
        self.update_keywarn()
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.setFont(type_font("body"))
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(self._relay_page(mode)); sc.setFrameShape(QScrollArea.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.settings_scroll = sc2 = QScrollArea(); sc2.setWidgetResizable(True); sc2.setFrameShape(QScrollArea.NoFrame); sc2.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        st = QWidget(); stv = QVBoxLayout(st); stv.setContentsMargins(0, 0, 0, 0); stv.setSpacing(8); stv.addWidget(sc2, 1)
        sb = QHBoxLayout(); sb.setSpacing(8); sb.setContentsMargins(4, 0, 12, 4); self.l_dirty = lab("", "small", CAUTION, wrap=True); sb.addWidget(self.l_dirty, 1)
        self.b_revert = GoldButton("Revert\u2026", False, 96, 32, tip="Discard unsaved changes"); self.b_revert.clicked.connect(self.revert_settings); sb.addWidget(self.b_revert)
        self.b_save = GoldButton("&Save as defaults", False, 150, 32, tip="Keep these settings for next time"); self.b_save.clicked.connect(self.save_settings); sb.addWidget(self.b_save)
        stv.addLayout(sb)
        sc2.setWidget(self._settings_page())
        self.tabs.addTab(sc, "Relay"); self.tabs.addTab(st, "Settings"); self.tabs.addTab(self._log_page(), "Log")
        self.card = Card("layer"); cl = QVBoxLayout(self.card); cl.setContentsMargins(12, 4, 4, 8); cl.addWidget(self.tabs)
        root.addWidget(self.card, 1)
        dock = Card(); dl = QVBoxLayout(dock); dl.setContentsMargins(16, 8, 16, 8); dl.setSpacing(4)
        mr = QHBoxLayout(); mr.setSpacing(16)
        c1 = QVBoxLayout(); c1.setSpacing(4); r1 = QHBoxLayout(); r1.addWidget(lab("Rounds", "small", MUTED)); r1.addStretch(); self.l_round = lab("-", "small", TEXT); r1.addWidget(self.l_round); c1.addLayout(r1)
        self.m_round = Meter(name="Round progress"); c1.addWidget(self.m_round); mr.addLayout(c1, 1)
        c2 = QVBoxLayout(); c2.setSpacing(4); r2 = QHBoxLayout(); r2.addWidget(lab("Current wait", "small", MUTED)); r2.addStretch(); self.l_wait = lab("-", "small", TEXT); r2.addWidget(self.l_wait); c2.addLayout(r2)
        self.m_wait = Meter(name="Current wait"); c2.addWidget(self.m_wait); mr.addLayout(c2, 1); dl.addLayout(mr)
        br = QHBoxLayout(); br.setSpacing(8)
        self.b_stop = GoldButton("\u25a0  S&top", False, 96, 36, tip="Stop the run (also the stop key, or Stop on the run bar)")
        self.b_start = GoldButton(MODE_VERB["dry-run"], True, 160, 36, tip="Ctrl+Enter")
        self.b_pause = GoldButton("\u275a\u275a  &Pause", False, 104, 36)
        self.b_confirm = GoldButton("\u2713  &Confirm", False, 112, 36, tip="Step mode: do the action shown on the run bar")
        for b in (self.b_start, self.b_stop, self.b_pause, self.b_confirm): br.addWidget(b)
        br.addStretch(); self.l_time = lab("", "small", MUTED); br.addWidget(self.l_time); dl.addLayout(br)
        sr = QHBoxLayout(); sr.setSpacing(6); self.ic_status = theme.IconLabel("done", SUCCESS, 14); sr.addWidget(self.ic_status, 0, Qt.AlignTop)
        self.l_status = lab("Ready.", "strong", SUCCESS); self.l_status.setAccessibleName("Status"); self.l_status.setWordWrap(True)
        sr.addWidget(self.l_status, 1); self.l_keys = lab("", "small", MUTED); sr.addWidget(self.l_keys); dl.addLayout(sr)
        root.addWidget(dock)
        self.b_start.clicked.connect(self.request_start); self.b_stop.clicked.connect(self.stop)
        self.b_pause.clicked.connect(self.ev_toggle.set); self.b_confirm.clicked.connect(self.ev_confirm.set)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.request_start)
        QShortcut(QKeySequence("F1"), self, activated=self.about)
        for i in range(3):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.tabs.setCurrentIndex(i))
        self.update_keys_hint(); self.refresh_buttons(); self.b_start.setFocus()

    def _relay_page(self, mode):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(4, 6, 10, 6); v.setSpacing(8)
        pr = QHBoxLayout(); pr.setSpacing(8)
        self.cb_profile = QComboBox(); self.cb_profile.setMinimumWidth(int(120 * theme.SCALE[0])); self.cb_profile.setAccessibleName("Profile")
        pr.addWidget(lab("P&rofile", "h2", TEXT, buddy=self.cb_profile)); pr.addWidget(self.cb_profile, 1)
        self.b_new, self.b_edit = GoldButton("&New\u2026", False, 72, 32), GoldButton("&Edit\u2026", False, 72, 32)
        self.b_manage = GoldButton("Manage \u25be", False, 96, 32); self.b_manage.setAccessibleName("Manage profiles")
        for b in (self.b_new, self.b_edit, self.b_manage): pr.addWidget(b)
        v.addLayout(pr)
        mm = QMenu(self)
        for txt, fn in (("Duplicate\u2026", self.dup_profile), ("Rename\u2026", self.rename_profile), ("Delete\u2026", self.delete_profile), (None, None),
                        ("Import\u2026", self.import_profile), ("Export\u2026", self.export_profile), ("Restore the example profile", self.restore_example)):
            if txt is None: mm.addSeparator()
            else:
                a = QAction(txt, self); a.triggered.connect(fn); mm.addAction(a)
        self.b_manage.setMenu(mm)
        self.tag = lab("", "small", CAUTION, wrap=True); v.addWidget(self.tag)
        self.reload_profiles(self.profile["id"]); self.cb_profile.currentIndexChanged.connect(self.profile_changed)
        self.b_new.clicked.connect(self.new_profile); self.b_edit.clicked.connect(self.edit_profile)
        self.l_desc = lab("", "small", MUTED, wrap=True); v.addWidget(self.l_desc)
        self.halt = HaltCard(); self.halt.hide(); self.halt.action.connect(self.halt_action); v.addWidget(self.halt)
        self.p_a, self.p_b = Panel("a"), Panel("b")
        v.addWidget(theme.Responsive([(self.p_a, 1), (self.p_b, 1)], 600))
        self.reh_card = Card(); rl = QVBoxLayout(self.reh_card); rl.setContentsMargins(16, 12, 16, 12); rl.setSpacing(4)
        rl.addWidget(lab("Dry-run result: what the next transfer would take (nothing was sent)", "h2", TEXT))
        self.reh_lines = lab("", "small", TEXT, wrap=True); self.reh_lines.setTextInteractionFlags(Qt.TextSelectableByMouse); rl.addWidget(self.reh_lines)
        self.reh_card.hide(); v.addWidget(self.reh_card)
        v.addWidget(section_header("Run"))
        mr = QHBoxLayout(); mr.setSpacing(8); mr.addWidget(lab("Mode", "body", MUTED)); sr_ = QHBoxLayout(); sr_.setSpacing(8)
        self.mode_btns = {}
        for key, txt, tip in (("dry-run", "Dry-run", "Read-only: nothing is clicked, copied, pasted or typed"),
                              ("step", "Step", "Real actions; you confirm every paste and every Enter"),
                              ("live", "Live", "Fully automatic until the round limit or Stop")):
            b = SegButton(txt, 96, tip); b.group = "mode"; b.setChecked(key == mode); b.clicked.connect(lambda _=False, k=key: self.set_mode(k)); self.mode_btns[key] = b; mr.addWidget(b)
        sr_.addWidget(lab("Start with", "body", MUTED))
        self.start_btns = {}
        for key, tip in (("a", "Begin by waiting for the source to finish"), ("b", "Begin by waiting for the target (its reply goes back to the source first)")):
            b = SegButton("-", 100, tip); b.group = "start"; b.clicked.connect(lambda _=False, k=key: self.set_start(k)); self.start_btns[key] = b; sr_.addWidget(b)
        mr.addStretch(); sr_.addStretch(); v.addWidget(theme.Responsive([(mr, 0), (sr_, 1)], 640, 16))
        self.l_modehint = lab("", "small", MUTED, wrap=True); v.addWidget(self.l_modehint)
        rr = QHBoxLayout(); self.s_rounds = NumberBox(1, 500, self.args.max_rounds or self.cfg["safety"]["max_rounds"], 1, 0, "", "Max rounds")
        rr.addWidget(lab("Max &rounds", "body", MUTED, buddy=self.s_rounds)); rr.addWidget(self.s_rounds); rr.addSpacing(16)
        self.l_starthint = lab("", "small", MUTED, wrap=True); rr.addWidget(self.l_starthint, 1); v.addLayout(rr)
        # the run settings sit right under the windows so they're above the fold at the default size; Loop (status) follows
        v.addWidget(section_header("Loop")); self.steps = Steps(); v.addWidget(self.steps)
        self.l_phase = lab("Idle", "body", TEXT, wrap=True); self.l_phase.setAccessibleName("Current step"); v.addWidget(self.l_phase)
        self.l_guards = lab("", "small", MUTED, wrap=True); v.addWidget(self.l_guards)
        lr = QHBoxLayout(); lr.setSpacing(8); lr.addWidget(lab("Last text sent", "body", MUTED)); self.l_last = lab("-", "small", TEXT); self.l_last.setWordWrap(True); lr.addWidget(self.l_last, 1)
        self.b_open_last = GoldButton("Open", False, 72, 32, tip="Open the saved text")
        self.b_open_last.clicked.connect(lambda: self.relay and self.relay.last_saved and self.open_path(self.relay.last_saved))
        ob = GoldButton("Folder", False, 72, 32, tip="Open the folder with saved texts"); ob.clicked.connect(lambda: self.open_path(os.path.join(self.home, "logs", "rounds")))
        lr.addWidget(self.b_open_last); lr.addWidget(ob); v.addLayout(lr)
        v.addStretch(); self.mode = mode; self.start_role = self.start_role; return w

    # defaults for "Reset to defaults" in each Settings section (the values shipped in config.json)
    DEFAULTS = {"timing": {"poll": 2.0, "a_to": 30, "b_to": 240, "busy_to": 90, "stable": 3},
                "safety": {"max_chars": 60000, "countdown": 5, "t_sensitive": True, "t_user": True},
                "hotkeys": {"key_stop": "F9", "key_pause": "F8", "key_confirm": "F7", "key_start": ""},
                "privacy": {"keep_days": 30, "t_save_text": True, "t_log_text": False, "t_restore": True, "t_history": True},
                "display": {"scale": 0},
                "advanced": {"t_pixel": True, "t_click": True, "t_value": True}}

    def _settings_page(self):
        """Settings as grouped cards: icon, name, description, control on the right. Reset per section (with a confirm)."""
        w = QWidget(); outer = QHBoxLayout(w); outer.setContentsMargins(0, 0, 0, 0)
        body = QWidget(); body.setMaximumWidth(int(1000 * theme.SCALE[0])); outer.addWidget(body, 1); outer.addStretch(0)
        v = QVBoxLayout(body); v.setContentsMargins(4, 8, 12, 16); v.setSpacing(4)
        c_, wt, keys = self.cfg, self.cfg["waits"], hotkeys.keys_from_cfg(self.cfg)
        v.addWidget(lab("Changes apply to the next Start. Save as defaults to keep them for next time. Display settings apply right away.", "small", MUTED, wrap=True))
        self.fields, self.field_labels, self.dirty_widgets = {}, {}, []

        self.section_hdrs = {}

        def section(title, key):
            hr = QHBoxLayout(); hr.setContentsMargins(0, 0, 0, 0); sh = section_header(title); hr.addWidget(sh, 1); self.section_hdrs[title.lower()] = sh
            if key:
                rb = GoldButton("Reset to defaults\u2026", False, 0, 32, kind="subtle", tip=f"Reset the {title.lower()} settings to their defaults")
                rb.setAccessibleName(f"Reset {title.lower()} settings to defaults"); rb.clicked.connect(lambda _=False, k=key, t=title: self.reset_section(k, t))
                hr.addWidget(rb, 0, Qt.AlignBottom)
            v.addLayout(hr)

        def card(key, icon, title, desc, widget, dirty=True):
            sc = SettingsCard(icon, title, desc, widget); v.addWidget(sc)
            if key:
                self.field_labels[key] = sc.l_title; self.fields[key] = widget
            if dirty: self.dirty_widgets.append(widget)
            return sc

        def toggle(attr, icon, title, desc, on):
            t = Toggle(); t.setChecked(on); t.setAccessibleName(title); setattr(self, attr, t); card(None, icon, title, desc, t); return t

        section("Timing", "timing")
        card("poll", "clock", "Check every", "How often CPR looks at the windows.", NumberBox(0.5, 30, c_["poll_interval_s"], 0.5, 1, " s", "Check every"))
        card("a_to", "clock", "Source may take up to", "CPR stops if the source hasn't finished by then.", NumberBox(1, 1440, wt.get("a_timeout_s", 1800) / 60, 5, 0, " min", "Source timeout"))
        card("b_to", "clock", "Target may take up to", "CPR stops if the target hasn't finished by then.", NumberBox(1, 2880, wt.get("b_timeout_s", 14400) / 60, 15, 0, " min", "Target timeout"))
        card("busy_to", "sync", "Time for the app to start working", "After sending, the app should start working within this time.",
             NumberBox(10, 600, wt["busy_start_timeout_s"], 10, 0, " s", "Start working timeout"))
        card("stable", "done", "Quiet checks before \u201cfinished\u201d", "How many checks in a row must show finished.", NumberBox(1, 10, wt["stable_polls"], 1, 0, "", "Quiet checks"))

        section("Safety", "safety")
        self.e_regex, self.e_regex_ba = edit_line("", "blank = any text", "Text sent A to B must match"), edit_line("", "blank = any text", "Text sent B to A must match")
        for e in (self.e_regex, self.e_regex_ba): e.setMinimumWidth(int(200 * theme.SCALE[0])); e.setFont(type_font("mono"))
        card("ab", "shield", "Text sent A \u2192 B must match", "A pattern checked against the first 300 characters. Saved in the profile.", self.e_regex)
        card("ba", "shield", "Text sent B \u2192 A must match", "Two-way profiles only. Saved in the profile.", self.e_regex_ba)
        card("max_chars", "font", "Largest text to send", "Longer texts stop the run.", NumberBox(100, 1_000_000, c_["safety"]["max_chars"], 1000, 0, " characters", "Largest text"))
        card("countdown", "clock", "Countdown before an auto-started Live run", "Time to cancel a Live run started by a shortcut.",
             NumberBox(0, 30, c_["safety"].get("autostart_countdown_s", 5), 1, 0, " s", "Countdown"))
        toggle("t_sensitive", "lock", "Secrets check", "Stop before sending text that looks like a password, key or card number.", c_["safety"].get("sensitive_guard", True))
        toggle("t_user", "keyboard", "Wait while I'm using the keyboard or mouse", "Live mode types only after you stop for 2 seconds.", c_["safety"].get("pause_on_user_activity", True))

        section("Hotkeys", "hotkeys")
        self.key_edits, self.key_status = {}, {}
        for k, text, tip, ic in (("stop", "Stop", "Works in any app, only while a run is active.", "stop"),
                                 ("pause", "Pause / resume", "Works in any app, only while a run is active.", "pause"),
                                 ("confirm", "Confirm (Step mode)", "Only while a Step prompt is waiting. Pause never confirms.", "check"),
                                 ("start", "Start (optional)", "Opens the Target check from any app. Leave blank to keep it off.", "play")):
            e = edit_line(keys[k], "off" if k == "start" else "", text); e.setMaximumWidth(int(160 * theme.SCALE[0])); e.setFont(type_font("mono"))
            st = lab("", "small", MUTED); st.setMinimumWidth(int(90 * theme.SCALE[0]))
            sc = card("key_" + k, ic, text, tip, e); sc.add(st); self.key_edits[k], self.key_status[k] = e, st
            e.textChanged.connect(self.check_key_fields)
        self.b_testkey = GoldButton("Test the stop key", False, 150, 32, tip="Press the stop key within 10 seconds to check that CPR receives it")
        self.b_testkey.clicked.connect(self.test_stop_key)
        self.l_testkey = lab("Press it within 10 seconds to check that CPR receives it.", "small", MUTED, wrap=True)
        tc = SettingsCard("keyboard", "Test the stop key", "", self.b_testkey); tc.l_desc.hide(); tc.text_box.addWidget(self.l_testkey); v.addWidget(tc)

        section("Privacy", "privacy")
        pv = c_["privacy"]
        toggle("t_save_text", "folder", "Save each relayed text", "Kept in logs\\rounds so you can check what was sent.", pv["save_full_text"])
        card("keep_days", "delete", "Delete saved texts after", "0 keeps them.", NumberBox(0, 3650, pv["keep_days"], 1, 0, " days", "Delete saved texts after"))
        toggle("t_log_text", "edit", "Write the first line of each text to relay.log", "Off by default.", pv["log_text_preview"])
        toggle("t_restore", "copy", "Put my clipboard back after each transfer", "Text only; other clipboard content is cleared.", pv["restore_clipboard"])
        toggle("t_history", "eye", "Keep relayed text out of clipboard history", "Also keeps it out of the cloud clipboard.", pv["hide_from_clipboard_history"])
        dl_ = GoldButton("Delete\u2026", False, 96, 32, kind="danger", tip="Delete all saved texts now (asks first)"); dl_.setAccessibleName("Delete saved texts now")
        dl_.clicked.connect(self.clear_rounds); card(None, "delete", "Delete saved texts now", "Removes every file in logs\\rounds. Can't be undone.", dl_, dirty=False)

        section("Display", "display")
        ui = self.file_cfg.get("ui", {})
        self.cb_theme = combo(["System", "Light", "Dark"], {"light": 1, "dark": 2}.get(str(ui.get("theme", "system")).lower(), 0), "App theme")
        self.cb_theme.currentIndexChanged.connect(self.theme_changed)
        card(None, "color", "App theme", "System follows Windows. High contrast is used whenever it is on in Windows. Applies right away.", self.cb_theme, dirty=False)
        self.t_motion = Toggle(); self.t_motion.setChecked(bool(ui.get("reduce_motion", False))); self.t_motion.setAccessibleName("Reduce animations")
        self.t_motion.toggled.connect(self.motion_changed)
        card(None, "motion", "Reduce animations", "Animations are also off when animation effects are off in Windows.", self.t_motion, dirty=False)
        cur = {1.0: 0, 1.15: 1, 1.3: 2, 1.5: 3}.get(round(float(c_.get("ui", {}).get("text_scale", 1.0)), 2), 0)
        self.cb_scale = combo(["100%", "115%", "130%", "150%"], cur, "Text size")
        card("scale", "font", "Text size", "Takes effect the next time CPR starts.", self.cb_scale)

        section("Advanced", "advanced")
        toggle("t_pixel", "eye", "Also check the app's round send/stop button", "Only for profiles that use pixel checks.", c_["pixel_check"])
        toggle("t_click", "copy", "Click the Copy button if Copy doesn't reach the clipboard", "Uses the mouse on the Copy button.", c_["uia"]["copy_click_fallback"])
        toggle("t_value", "edit", "Fill the message box directly if pasting can't be confirmed", "A fallback for apps that ignore paste.", c_["uia"]["paste_value_fallback"])
        for t in (self.t_sensitive, self.t_user, self.t_save_text, self.t_log_text, self.t_restore, self.t_history, self.t_pixel, self.t_click, self.t_value):
            if t not in self.dirty_widgets: self.dirty_widgets.append(t)
        v.addStretch()
        for wdg in self.dirty_widgets:
            for sig in ("valueChanged", "toggled", "textChanged", "currentIndexChanged"):
                if hasattr(wdg, sig):
                    getattr(wdg, sig).connect(self.mark_dirty); break
        self._dirty = False; self.check_key_fields()
        if hasattr(self, "b_save"): self.show_dirty()
        return w

    def reset_section(self, key, title):
        if self.running(): return
        if QMessageBox.question(self, "Reset to defaults", f"Reset the {title.lower()} settings to their defaults? Nothing is saved until you press Save as defaults.",
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
            return
        for k, val in self.DEFAULTS[key].items():
            if k.startswith("t_"): getattr(self, k).setChecked(val)
            elif k.startswith("key_"): self.key_edits[k[4:]].setText(val)
            elif k == "scale": self.cb_scale.setCurrentIndex(val)
            else: self.fields[k].setValue(val)
        self.flash(f"{title} settings reset. Save as defaults to keep them.", TEXT)

    def theme_changed(self, i):
        setting = ["system", "light", "dark"][i]
        theme.apply_theme(QApplication.instance(), setting)
        self.write_cfg(lambda c: c.setdefault("ui", {}).update(theme=setting))

    def motion_changed(self, on):
        theme.STATE["reduce_motion"] = bool(on); self.write_cfg(lambda c: c.setdefault("ui", {}).update(reduce_motion=bool(on)))

    def on_theme(self, mode):
        """Theme changed (Settings, Windows colour mode or high contrast): redraw what isn't styled by the style sheet."""
        if hasattr(self, "log_view"): self.rerender_log()
        if self.relay is not None and self.relay.rehearsal and self.reh_card.isVisible(): self.show_rehearsal(self.relay.rehearsal)
        theme.window_chrome(self); self.hud.update(); self.update()

    def _log_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(4, 8, 12, 4); v.setSpacing(8)
        h = QHBoxLayout(); h.setSpacing(8); pl = theme.ElideLabel(os.path.join(self.home, "logs", "relay.log"), "mono", MUTED)   # cut with … in narrow windows
        pl.setMinimumWidth(40); h.addWidget(lab("Saved to", "small", MUTED)); h.addWidget(pl, 1)
        self.t_showtext = Toggle("Show window titles and text"); self.t_showtext.setChecked(False); h.addWidget(self.t_showtext)
        cp = GoldButton("Copy log for sharing", False, 160, 32, tip="Copies the log with titles and message text hidden"); cp.clicked.connect(self.copy_log); h.addWidget(cp)
        ob = GoldButton("Open folder", False, 110, 32); ob.clicked.connect(lambda: self.open_path(os.path.join(self.home, "logs"))); h.addWidget(ob); v.addLayout(h)
        self.log_view = QPlainTextEdit(); self.log_view.setFont(type_font("mono")); self.log_view.setReadOnly(True); self.log_view.setMaximumBlockCount(3000)
        self.log_view.setAccessibleName("Log"); v.addWidget(self.log_view, 1)
        for lv, t in self.raw_log: self._append_log(lv, t)
        self.t_showtext.toggled.connect(self.rerender_log); return w

    # ---- tray, keys, misc
    def _tray(self):
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self); self.tray.setToolTip(APP_TITLE)
            m = QMenu(self); a1, a2 = QAction("Show CPR", self), QAction("Stop the run", self); a1.triggered.connect(self.bring_to_front); a2.triggered.connect(self.stop)
            m.addAction(a1); m.addAction(a2); self.tray.setContextMenu(m); self.tray.activated.connect(lambda *_: self.bring_to_front()); self.tray.show()

    def bring_to_front(self):
        self.showNormal(); self.raise_(); self.activateWindow()

    def update_keywarn(self):
        ok, err = self.stop_status
        self.keywarn.set(title=f"The stop key {hotkeys.label(self.keys['stop'])} isn't available" + (f" ({err})" if err else ""),
                         message="" if ok else "Change it in Settings \u203a Hotkeys. Until then, stop a run with the Stop button on the floating run bar.")
        self.keywarn.setVisible(not ok)

    def update_keys_hint(self):
        k = self.keys
        parts = [f"{hotkeys.label(k['stop'])} stop"] + ([f"{hotkeys.label(k['pause'])} pause"] if k["pause"] else []) + ([f"{hotkeys.label(k['confirm'])} confirm"] if k["confirm"] else [])
        self.l_keys.setText("While running: " + " \u00b7 ".join(parts))

    def register_idle_keys(self):
        if self.keys.get("start"):
            self.hk.register("start", self.keys["start"], self.ev_start.set)

    def check_key_fields(self):
        for k, e in self.key_edits.items():
            try:
                pk = hotkeys.parse(e.text()); txt, col = ("off" if pk is None else "\u2713 valid"), (MUTED if pk is None else SUCCESS)
                if pk is None and k == "stop": txt, col = "\u2717 the stop key can't be off", CRITICAL
            except ValueError as ex:
                txt, col = "\u2717 " + str(ex), CRITICAL
            self.key_status[k].setText(txt); set_role(self.key_status[k], col)
        sk = self.key_edits["stop"].text().strip()
        if sk and hotkeys.label(sk) == hotkeys.label(self.keys["stop"]) and not self.stop_status[0]:
            self.key_status["stop"].setText("\u2717 not available: " + self.stop_status[1]); set_role(self.key_status["stop"], CRITICAL)

    def test_stop_key(self):
        if self.running(): return
        spec = self.key_edits["stop"].text().strip(); got = threading.Event()
        if not self.hk.register("_test", spec, got.set):
            self.l_testkey.setText("\u2717 Can't use " + hotkeys.label(spec) + ": " + self.hk.status.get("_test", {}).get("error", "?")); self.hk.unregister("_test"); return
        self.l_testkey.setText(f"Press {hotkeys.label(spec)} now (in any app)\u2026"); self.b_testkey.setEnabled(False); t0 = time.time()

        def poll():
            if got.is_set() or time.time() - t0 > 10:
                self.hk.unregister("_test"); self.b_testkey.setEnabled(True)
                ok = got.is_set(); self.l_testkey.setText(f"\u2713 Received {hotkeys.label(spec)}." if ok else "\u2717 Didn't receive it within 10 seconds.")
                set_role(self.l_testkey, (SUCCESS if ok else CRITICAL))
                if ok and hotkeys.label(spec) == hotkeys.label(self.keys["stop"]): self.stop_status = (True, ""); self.update_keywarn()
            else:
                QTimer.singleShot(150, poll)
        poll()

    def about(self):
        st = {k: v for k, v in self.hk.status.items()}
        if "stop" not in st:
            st["stop"] = dict(spec=self.keys["stop"], ok=self.stop_status[0], error="" if self.stop_status[0] else self.stop_status[1])
        AboutDialog(self, self.home, st).exec()

    def first_run(self):
        if self.running(): return
        d = FirstRunGuide(self, self.home, self.stop_status, self.cfg_path); ok = d.exec()
        self.write_cfg(lambda c: c.setdefault("ui", {}).update(first_run_done=True))
        if ok and d.made:
            self.reload_profiles(d.made); self.profile_changed(); self.set_mode("dry-run"); self.flash("Profile saved. Running a Dry-run \u2014 nothing will be sent.", SUCCESS)
            QTimer.singleShot(300, self.request_start)

    def write_cfg(self, fn):
        try:
            c = json.load(open(self.cfg_path, encoding="utf-8")); fn(c)
            json.dump(c, open(self.cfg_path, "w", encoding="utf-8"), indent=2); return True
        except PermissionError:
            self.flash("Couldn't save: the CPR folder is read-only. Move CPR to a folder you can write to (for example Documents).", CRITICAL)
        except Exception as e:
            self.flash(f"Couldn't save the settings: {e}", CRITICAL)
        return False

    # ---- profiles
    def reload_profiles(self, select):
        self.cb_profile.blockSignals(True); self.cb_profile.clear()
        for n in profiles.list_profiles(self.home):
            try: self.cb_profile.addItem(profiles.load(self.home, n)["name"], n)
            except Exception: self.cb_profile.addItem(n + " (can't be read)", n)
        i = self.cb_profile.findData(select); self.cb_profile.setCurrentIndex(max(i, 0)); self.cb_profile.blockSignals(False)

    def profile_changed(self):
        if self.running():
            self.reload_profiles(self.profile["id"]); return
        pid = self.cb_profile.currentData()
        try:
            self.cfg = R.load_cfg(self.cfg_path, profile=pid, home=self.home, strict=False); self.profile = self.cfg["profile"]; self.apply_profile()
            self.log.info("profile selected: %s", self.profile["name"]); self.halt.hide(); self.reh_card.hide()
            self.write_cfg(lambda c: c.setdefault("ui", {}).update(last_profile=pid))
        except Exception as e:
            self.flash(f"This profile can't be read ({e}). Use Manage \u203a Restore the example profile, or fix the file in the profiles folder.", CRITICAL)
            self.reload_profiles(self.profile["id"])

    def apply_profile(self):
        p, two = self.profile, self.profile["direction"] == "two_way"; a, b = p["a"], p["b"]
        self.p_a.set_names(a["name"] or "Source window", "Source (A)" + (" \u00b7 " + a["subtitle"] if a.get("subtitle") else ""))
        self.p_b.set_names(b["name"] or "Target window", "Target (B)" + (" \u00b7 " + b["subtitle"] if b.get("subtitle") else ""))
        arrow = "\u21c4" if two else "\u2192"
        self.l_sub.setText(f"{a['name']} {arrow} {b['name']}")
        self.l_desc.setText(p.get("description") or "Watches two app windows, copies the finished output from one and pastes it into the other.")
        errs = profiles.validate(p); tested = profiles.is_tested(p)
        self.tag.setText(("\u26a0 Needs attention: " + "; ".join(errs)) if errs else (("\u2713 " if tested else "\u25cb ") + profiles.tested_text(p)))
        set_role(self.tag, (CRITICAL if errs else SUCCESS if tested else CAUTION))
        self.steps.set_names([f"{a['name']} finishes", f"Copy to {b['name']}", f"{b['name']} works", f"Copy back to {a['name']}"] if two
                             else [f"{a['name']} ready", f"Copy to {b['name']}", f"{b['name']} received"])
        self.start_btns["a"].setText("Source"); self.start_btns["b"].setText("Target"); self.start_btns["b"].setVisible(two)
        if not two: self.start_role = "a"
        self.e_regex.blockSignals(True); self.e_regex_ba.blockSignals(True)
        self.e_regex.setText(p["a_to_b"]["must_match"]); self.e_regex_ba.setText(p["b_to_a"]["must_match"]); self.e_regex_ba.setEnabled(two)
        self.e_regex.blockSignals(False); self.e_regex_ba.blockSignals(False)
        self.set_start(self.start_role); self.set_mode(self.mode); self.update_guards()

    def update_guards(self):
        two = self.profile["direction"] == "two_way"
        ab, ba = self.e_regex.text() or "any text", self.e_regex_ba.text() or "any text"
        self.l_guards.setText(f"Checks: A\u2192B must match \u201c{ab}\u201d" + (f" \u00b7 B\u2192A must match \u201c{ba}\u201d" if two else "")
                              + f" \u00b7 at most {int(self.fields['max_chars'].value()):,} characters \u00b7 never the same text twice"
                              + (" \u00b7 secrets check on" if self.t_sensitive.isChecked() else " \u00b7 secrets check off") + "  (change in Settings)")

    def new_profile(self):
        p = profiles.normalize({"name": "New profile", "direction": "two_way", "description": "", "a": {"name": "Source window"}, "b": {"name": "Target window"}})
        d = ProfileEditor(self, self.home, p, True, self.cfg_path); d.saved.connect(self.profile_saved); d.exec()

    def edit_profile(self):
        d = ProfileEditor(self, self.home, self.profile, False, self.cfg_path); d.saved.connect(self.profile_saved); d.exec()

    def profile_saved(self, pid):
        self.reload_profiles(pid); self.profile_changed(); self.flash(f"Profile '{pid}' saved.", SUCCESS); self.log.info("profile saved: %s", pid)

    def dup_profile(self):
        name, ok = QInputDialog.getText(self, "Duplicate profile", "Name for the copy:", text=self.profile["name"] + " (copy)")
        if ok and name.strip():
            self.profile_saved(profiles.duplicate(self.home, self.profile["id"], name.strip()))

    def rename_profile(self):
        name, ok = QInputDialog.getText(self, "Rename profile", "New name:", text=self.profile["name"])
        if ok and name.strip():
            p = profiles.load(self.home, self.profile["id"]); p["name"] = name.strip(); profiles.save(self.home, p); self.profile_saved(p["id"])

    def delete_profile(self):
        pid = self.profile["id"]
        if pid == profiles.DEFAULT_ID:
            self.flash("The example profile can't be deleted.", CAUTION); return
        extra = "\n\nShortcuts that start CPR with this profile will stop working." if pid == profiles.LOCAL_ID else ""
        if QMessageBox.question(self, "Delete profile", f"Delete \u201c{self.profile['name']}\u201d? It is moved to profiles\\.deleted and can be restored from there.{extra}",
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
            return
        profiles.delete(self.home, pid); self.reload_profiles(profiles.preferred_id(self.home)); self.profile_changed()
        self.flash("Profile deleted (kept in profiles\\.deleted).", TEXT)

    def import_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a profile", self.home, "Profiles (*.json)")
        if not path: return
        try:
            p = profiles.normalize(json.load(open(path, encoding="utf-8"))); p.pop("tested_info", None)
            p["id"] = profiles.unique_id(self.home, profiles.slug(p.get("name") or os.path.splitext(os.path.basename(path))[0]))
            profiles.save(self.home, p); self.profile_saved(p["id"])
        except Exception as e:
            self.flash(f"Couldn't import that file: {e}", CRITICAL)

    def export_profile(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export the profile", os.path.join(os.path.expanduser("~"), self.profile["id"] + ".json"), "Profiles (*.json)")
        if path:
            try: shutil.copyfile(profiles.path_for(self.home, self.profile["id"]), path); self.flash("Profile exported.", SUCCESS)
            except Exception as e: self.flash(f"Couldn't export: {e}", CRITICAL)

    def restore_example(self):
        profiles.save(self.home, profiles.DEFAULT_PROFILE); self.profile_saved(profiles.DEFAULT_ID)

    # ---- behaviour
    def open_path(self, p):
        try:
            os.makedirs(p if os.path.splitext(p)[1] == "" else os.path.dirname(p), exist_ok=True); os.startfile(p)
        except Exception as e: self.log.warning("could not open %s: %s", p, e)

    def set_mode(self, m):
        if self.running() or self.countdown_left: m = self.mode
        self.mode = m
        for k, b in self.mode_btns.items(): b.setChecked(k == m)
        self.badge.set_mode(m); self.b_start.setText(MODE_VERB[m])
        self.l_modehint.setText({"dry-run": "Dry-run: read-only. Nothing is clicked, copied, pasted or typed. Shows the text it would send.",
                                 "step": "Step: real actions, but you confirm every paste and every Enter on the floating run bar.",
                                 "live": "Live: fully automatic until the round limit or Stop. CPR shows a Target check first."}[m])
        self.refresh_buttons()

    def set_start(self, k):
        if self.running(): k = self.start_role
        self.start_role = k
        for kk, b in self.start_btns.items(): b.setChecked(kk == k)
        a, b = self.nA(), self.nB()
        self.l_starthint.setText(f"First: wait for {a} to finish, then send its text to {b}." if k == "a"
                                 else f"First: wait for {b} to finish, then send its text back to {a}.")

    def running(self): return self.thread is not None and self.thread.is_alive()

    def refresh_buttons(self):
        run = self.running(); aw = bool(self.relay and self.relay.awaiting and run); cd = bool(self.countdown_left); busy = run or cd
        self.b_start.setEnabled(not busy); self.b_stop.setEnabled(busy); self.b_pause.setEnabled(run and not aw)
        self.b_stop.kind = "danger" if busy else "secondary"          # red is for Stop only; one primary per view (Start, or Stop while running)
        self.b_start.kind = "primary" if not busy else "secondary"
        self.b_confirm.setEnabled(aw); self.b_confirm.kind = "secondary"
        for b in (self.b_stop, self.b_start, self.b_confirm): b.update()
        self.b_pause.setText("\u25b6  Resume" if (self.relay and self.relay.paused and run) else "\u275a\u275a  &Pause")
        for w in (self.s_rounds, self.cb_profile, self.b_new, self.b_edit, self.b_manage, self.b_testkey): w.setEnabled(not busy)
        for b in list(self.mode_btns.values()) + list(self.start_btns.values()): b.setEnabled(not busy)
        self.b_open_last.setEnabled(bool(self.relay and self.relay.last_saved))

    # ---- settings
    def mark_dirty(self, *_):
        self._dirty = True; self.show_dirty(); self.update_guards()

    def show_dirty(self):
        self.tabs.setTabText(1, "Settings \u25cf" if self._dirty else "Settings")
        self.l_dirty.setText("\u26a0 Unsaved changes \u2014 they apply to the next Start. Save as defaults to keep them." if self._dirty else "")
        self.b_revert.setEnabled(self._dirty)

    def apply_settings(self, cfg):
        """Settings tab values -> a loaded cfg (used by Start and by Save as defaults)."""
        f = self.fields
        cfg["poll_interval_s"] = float(f["poll"].value()); w = cfg.setdefault("waits", {})
        w["a_timeout_s"] = int(f["a_to"].value() * 60); w["b_timeout_s"] = int(f["b_to"].value() * 60)
        w["busy_start_timeout_s"] = int(f["busy_to"].value()); w["stable_polls"] = int(f["stable"].value())
        s = cfg.setdefault("safety", {}); s["max_chars"] = int(f["max_chars"].value()); s["autostart_countdown_s"] = int(f["countdown"].value())
        s["sensitive_guard"] = self.t_sensitive.isChecked(); s["pause_on_user_activity"] = self.t_user.isChecked()
        cfg.setdefault("privacy", {}).update(save_full_text=self.t_save_text.isChecked(), log_text_preview=self.t_log_text.isChecked(),
                                             restore_clipboard=self.t_restore.isChecked(), hide_from_clipboard_history=self.t_history.isChecked(),
                                             keep_days=int(f["keep_days"].value()))
        cfg["pixel_check"] = self.t_pixel.isChecked(); cfg["uia"]["copy_click_fallback"] = self.t_click.isChecked(); cfg["uia"]["paste_value_fallback"] = self.t_value.isChecked()
        hk = cfg.setdefault("hotkeys", {})
        for k, e in self.key_edits.items():
            try:
                hotkeys.parse(e.text()); hk[k] = e.text().strip()
            except ValueError:
                pass
        hk.pop("start_pause", None)
        if not hk.get("stop"): hk["stop"] = "F9"
        cfg.setdefault("ui", {})["text_scale"] = [1.0, 1.15, 1.3, 1.5][self.cb_scale.currentIndex()]
        return cfg

    def profile_guards(self, p):
        p = dict(p); p["a_to_b"] = {"must_match": self.e_regex.text()}; p["b_to_a"] = {"must_match": self.e_regex_ba.text()}; return p

    def save_settings(self):
        for e in (self.e_regex, self.e_regex_ba):
            try: re.compile(e.text())
            except re.error as ex:
                self.flash(f"That check pattern has an error ({ex}). Nothing was saved.", CRITICAL); return
        if not self.write_cfg(self.apply_settings):
            return
        try:
            p = json.load(open(profiles.path_for(self.home, self.profile["id"]), encoding="utf-8"))
            if (p.get("a_to_b", {}).get("must_match", ""), p.get("b_to_a", {}).get("must_match", "")) != (self.e_regex.text(), self.e_regex_ba.text()):
                profiles.save(self.home, self.profile_guards(p))
            self.profile = profiles.load(self.home, self.profile["id"]); self.cfg["profile"] = self.profile
        except PermissionError:
            self.flash("Couldn't save the profile: the folder is read-only.", CRITICAL); return
        except Exception as e:
            self.flash(f"Couldn't save the profile checks: {e}", CRITICAL); return
        self.keys = hotkeys.keys_from_cfg(json.load(open(self.cfg_path, encoding="utf-8")))
        self.hk.unregister("start"); self.register_idle_keys(); self.stop_status = self.hk.probe(self.keys["stop"]); self.update_keywarn(); self.update_keys_hint()
        self._dirty = False; self.show_dirty(); self.check_key_fields(); self.log.info("Settings saved to %s", self.cfg_path); self.flash("Settings saved.", SUCCESS)

    def revert_settings(self):
        if self.running(): return
        if QMessageBox.question(self, "Revert settings", "Discard your unsaved changes?", QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Yes:
            self.cfg = R.load_cfg(self.cfg_path, profile=self.profile["id"], home=self.home, strict=False)
            self.settings_scroll.setWidget(self._settings_page()); self.apply_profile(); self.show_dirty(); self.flash("Settings reverted.", CAUTION)

    def clear_rounds(self):
        d = os.path.join(self.home, "logs", "rounds")
        n = len(os.listdir(d)) if os.path.isdir(d) else 0
        if not n:
            self.flash("There are no saved texts.", TEXT); return
        if QMessageBox.question(self, "Delete saved texts", f"Delete {n} saved text file(s) in logs\\rounds? This can't be undone.",
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Yes:
            for f in os.listdir(d):
                try: os.remove(os.path.join(d, f))
                except OSError: pass
            self.flash("Saved texts deleted.", SUCCESS)

    STATUS_ICON = {"success": "done", "caution": "warning", "critical": "error"}

    def flash(self, text, color):
        """Status line: colour + icon + words (the icon follows the colour: done, warning, error, or info)."""
        self.l_status.setText(text); set_role(self.l_status, color)
        self.ic_status.set_icon(self.STATUS_ICON.get(getattr(color, "key", str(color)), "info"), color)
        if color in (CRITICAL, CAUTION): announce(self.l_status, text)

    # ---- run control
    def build_run_cfg(self):
        cfg = R.load_cfg(self.cfg_path, int(self.s_rounds.value()), profile=self.profile_guards(self.profile), home=self.home)
        cfg = self.apply_settings(cfg); cfg["safety"]["max_rounds"] = int(self.s_rounds.value())
        return cfg

    def request_start(self):
        """Start button / Ctrl+Enter / start hotkey / --autostart. Step and Live go through the Target check first."""
        if self.running() or self.countdown_left: return
        try:
            cfg = self.build_run_cfg()
        except Exception as e:
            self.flash(f"The profile needs attention before it can run: {e}", CRITICAL); self.tabs.setCurrentIndex(0); return
        self.keys = hotkeys.keys_from_cfg(cfg); pins = {}
        if self.mode in ("step", "live"):
            self.stop_status = self.hk.probe(self.keys["stop"]); self.update_keywarn()
            d = TargetCheck(self, self.cfg_path, self.home, cfg["profile"], self.mode, cfg["safety"]["max_rounds"], self.stop_status, cfg)
            if not d.exec():
                self.flash("Not started. Nothing was sent.", MUTED); return
            pins = d.pins
            if self.mode == "live" and self.args.autostart and cfg["safety"].get("autostart_countdown_s", 5) > 0:
                return self.start_countdown(cfg, pins)
        self.begin(cfg, pins)

    def start_countdown(self, cfg, pins):
        self._pending = (cfg, pins); self.countdown_left = int(cfg["safety"].get("autostart_countdown_s", 5))
        self.ev_stop.clear(); R.start_hotkeys(self.hk, cfg, self.ev_toggle, self.ev_stop)
        self.hud.countdown(self.countdown_left)
        self.flash(f"Live starts in {self.countdown_left} s \u2014 press Cancel or {hotkeys.label(self.keys['stop'])} to cancel.", CAUTION)
        self.count_timer.start(1000); self.refresh_buttons()

    def count_tick(self):
        if self.ev_stop.is_set():
            return self.cancel_countdown()
        self.countdown_left -= 1
        if self.countdown_left <= 0:
            self.count_timer.stop(); self.countdown_left = 0; cfg, pins = self._pending; self.begin(cfg, pins, keys_done=True)
        else:
            self.hud.countdown(self.countdown_left)

    def cancel_countdown(self):
        self.count_timer.stop(); self.countdown_left = 0; self.ev_stop.clear()
        for k in ("stop", "pause"): self.hk.unregister(k)
        self.hud.stopped("Live start cancelled \u2014 nothing was sent.", ok=True); self.flash("Live start cancelled. Nothing was sent.", TEXT); self.refresh_buttons()

    def begin(self, cfg, pins, keys_done=False):
        self.cfg = cfg; self.profile = cfg["profile"]
        for e in (self.ev_stop, self.ev_toggle, self.ev_confirm, self.ev_skip): e.clear()
        self.result, self.stopping = None, False; self.halt.hide(); self.reh_card.hide()
        if not keys_done:
            R.start_hotkeys(self.hk, cfg, self.ev_toggle, self.ev_stop)
        self.relay = R.Relay(cfg, self.mode, self.log, self.ev_toggle, self.ev_stop, paused=False, ev_confirm=self.ev_confirm, ev_skip=self.ev_skip,
                             pins=pins, hotkey_mgr=self.hk, allow_once=self.allow_once)
        self.log.info("MODE=%s profile=%s start_at=%s max_rounds=%d stop key=%s", self.mode, self.profile["name"], self.start_role,
                      cfg["safety"]["max_rounds"], "ready" if self.hk.is_ready("stop") else "NOT available")
        secs = self.args.seconds if self.mode == "dry-run" else 0
        self.started_at = self.phase_since = time.time(); self.last_phase = "idle"; relay, start = self.relay, self.start_role

        def work():
            try:
                import pythoncom; pythoncom.CoInitialize()
            except Exception: pass
            self.done.emit(R.run_session(relay, start, secs))
        self.thread = threading.Thread(target=work, daemon=True); self.thread.start()
        if self.mode != "dry-run":
            self.hud.running()
        self.flash({"dry-run": "Dry-run running \u2014 nothing will be sent.", "step": "Step run started \u2014 confirm each action on the run bar.",
                    "live": "Live run started."}[self.mode], CAUTION)
        self.refresh_buttons()

    def stop(self):
        if self.countdown_left:
            return self.cancel_countdown()
        if self.running():
            self.ev_stop.set(); self.stopping = True; self.flash("Stopping\u2026 (finishing the current check)", CAUTION)

    def on_done(self, reason):
        self.result = reason
        for k in ("stop", "pause", "confirm"): self.hk.unregister(k)
        r = self.relay; h = (r.halt if r else None) or {}; code = h.get("code")
        names = r.names() if r else {"a": self.nA(), "b": self.nB()}
        if self.mode == "dry-run" and r is not None and r.rehearsal:
            self.show_rehearsal(r.rehearsal)
        if self.mode == "step" and r is not None and r.completed_rounds >= 1 and os.path.exists(profiles.path_for(self.home, self.profile["id"])):
            try:
                profiles.mark_tested(self.home, self.profile["id"], r.completed_rounds); self.profile = profiles.load(self.home, self.profile["id"])
                self.log.info("profile marked as tested (%d Step round(s) completed)", r.completed_rounds); self.apply_profile()
            except Exception as e:
                self.log.warning("could not mark the profile as tested: %s", e)
        if reason:
            ex = messages.explain(code, reason, names, h.get("progress"), h.get("extra"))
            ok = code == "user_stop"
            pr = h.get("progress") or {}
            if ok and pr:
                ex["body"] = "You pressed Stop. " + ("Enter was pressed, so the last text was sent." if pr.get("entered") is True else
                                                     "The last text was pasted but Enter was not pressed \u2014 it is still in the message box." if pr.get("pasted") else
                                                     "Nothing was pasted.")
            self.halt.show_halt(ex, ok)
            self.flash("Stopped by you." if ok else "Stopped: " + ex["title"] + ". See the report on the Relay tab.", TEXT if ok else CRITICAL)
            if self.mode != "dry-run":
                self.hud.stopped(("\u25a0 Stopped by you" if ok else "\u26a0 Stopped: " + ex["title"]), ok)
                QTimer.singleShot(8000, lambda: (not self.running()) and self.hud.hide())
                if not ok: self.set_mode("dry-run")
            if not ok:
                QApplication.alert(self, 0)
                if self.tray and not self.isActiveWindow():
                    self.tray.showMessage(APP_NAME + " stopped", ex["title"] + ". " + ex["body"], QSystemTrayIcon.Warning, 8000)
            self.tabs.setCurrentIndex(0)
        else:
            msg = "Finished: all rounds done." if self.mode != "dry-run" else "Dry-run finished. Nothing was sent."
            self.flash(msg, SUCCESS)
            if self.mode != "dry-run":
                self.hud.stopped("\u2713 " + msg, True); QTimer.singleShot(6000, lambda: (not self.running()) and self.hud.hide())
        self.stopping = False; self.register_idle_keys(); self.refresh_buttons()
        if self.args.seconds and not self.args.screenshot and self.mode == "dry-run": QTimer.singleShot(400, self.close)

    def show_rehearsal(self, reh):
        out = []
        for role in ("a", "b"):
            d = reh.get(role) or {}; nm = html.escape(self.profile[role]["name"])
            if not d.get("found"):
                out.append(f"<b>{nm}</b>: \u2717 {html.escape(d.get('error', 'not found'))}"); continue
            line = f"<b>{nm}</b> \u2014 <span style='font-family:Cascadia Mono,Consolas,monospace'>\u201c{html.escape(d['title'][:80])}\u201d</span>"
            if d.get("n", 1) > 1: line += f" <span style='color:{theme.T['caution']}'>\u26a0 {d['n']} windows match</span>"
            line += "<br>Message box: " + (("found, " + ("empty" if d["composer_empty"] else "has text")) if d["composer"] else "\u2717 not found")
            if d["text"]:
                line += f"<br>Would take {len(d['text']):,} characters: <span style='font-family:Cascadia Mono,Consolas,monospace'>{html.escape(d['preview'][:300])}</span><br>"
                line += " \u00b7 ".join(("\u2713 " + html.escape(v["label"])) if v["ok"] else (f"<span style='color:{theme.T['critical']}'>\u2717 " + html.escape(v["label"]) + "</span>") for v in d["verdicts"])
            else:
                line += f"<br>Nothing to take right now ({html.escape(d['how'])})"
            out.append(line)
        self.reh_lines.setText("<br><br>".join(out)); self.reh_card.show()

    def halt_action(self, k):
        r = self.relay; h = (r.halt if r else None) or {}
        if k == "open_log": self.open_path(os.path.join(self.home, "logs", "relay.log"))
        elif k == "open_text" and (h.get("progress") or {}).get("saved"): self.open_path(h["progress"]["saved"])
        elif k == "allow_once" and (h.get("extra") or {}).get("hash"):
            self.allow_once.add(h["extra"]["hash"]); self.flash("Allowed once. Press Start to send it.", TEXT); self.halt.hide()
        elif k in ("pick_window", "edit_profile"): self.edit_profile()
        elif k == "test_profile":
            d = ProfileEditor(self, self.home, self.profile, False, self.cfg_path); d.saved.connect(self.profile_saved); QTimer.singleShot(200, d.test); d.exec()
        elif k == "copy_details":
            QApplication.clipboard().setText(f"{APP_TITLE} {__version__}\n{self.halt.title.text()}\n{self.halt.body.text()}\n{self.halt.did.text()}\n{h.get('reason', '')}")
            self.flash("Details copied.", SUCCESS)

    # ---- log
    def on_log(self, level, text):
        self.raw_log.append((level, text)); self.raw_log = self.raw_log[-3000:]
        if hasattr(self, "log_view"):  # lines logged while the window is still being built are shown once the Log tab exists
            self._append_log(level, text)

    def _append_log(self, level, text):
        col = {"WARNING": CAUTION, "ERROR": CRITICAL, "CRITICAL": CRITICAL}.get(level, TEXT)
        if not self.t_showtext.isChecked(): text = redact(text)
        ts, rest = (text[:19], text[19:]) if len(text) > 20 else ("", text)
        self.log_view.appendHtml(f'<span style="color:{MUTED.name()}">{html.escape(ts)}</span>'
                                 f'<span style="color:{col.name()}">{html.escape(rest).replace("  ", "&nbsp;&nbsp;")}</span>')

    def rerender_log(self):
        self.log_view.clear()
        for lv, t in self.raw_log: self._append_log(lv, t)

    def copy_log(self):
        QApplication.clipboard().setText("\n".join(redact(t) for _, t in self.raw_log)); self.flash("Log copied with titles and text hidden.", SUCCESS)

    # ---- periodic refresh
    def phase_text(self, ph):
        A, B = self.nA(), self.nB()
        return {"idle": "Idle", "watching": "Watching both windows (Dry-run: nothing is sent)",
                "wait_a": f"Waiting for {A} to finish", "to_b": f"Taking {A}'s text and pasting it into {B}",
                "b_start": f"Waiting for {B} to start working", "wait_b": f"Waiting for {B} to finish",
                "to_a": f"Taking {B}'s text and pasting it into {A}", "a_start": f"Waiting for {A} to start replying",
                "a_change": f"Waiting for new text in {A}", "finished": "Finished all rounds"}.get(ph, ph)

    def tick(self):
        if not self.running() and not self.countdown_left:
            if self.ev_start.is_set(): self.ev_start.clear(); self.bring_to_front(); self.request_start()
            if self.ev_stop.is_set(): self.ev_stop.clear()
        r = self.relay; look = r.last_look if r else {}; run = self.running()
        self.p_a.show_look(look.get("a") if r else None, bool(self.profile["a"]["stop_text"]), run)
        self.p_b.show_look(look.get("b") if r else None, bool(self.profile["b"]["stop_text"]), run)
        two = self.profile["direction"] == "two_way"
        ph = r.phase if (r and run) else "idle"
        if ph != self.last_phase: self.last_phase, self.phase_since = ph, time.time()
        txt = self.phase_text(ph)
        if r and run and r.awaiting: txt = "Waiting for you: confirm on the run bar (or the Confirm button)"
        elif r and r.paused and run: txt = f"Paused \u2014 press Resume or {hotkeys.label(self.keys['pause'])}"
        elif r and run and r.waiting_for_user: txt = "Waiting \u2014 you're using the keyboard or mouse; CPR types when you stop"
        if self.stopping and run: txt = "Stopping\u2026"
        self.l_phase.setText(txt)
        step = ({"wait_a": 0, "a_start": 0, "to_b": 1, "b_start": 2, "wait_b": 2, "to_a": 3} if two else {"wait_a": 0, "a_change": 0, "to_b": 1}).get(ph, -1)
        self.steps.set_active(step)
        frac = ({"wait_a": 0.0, "to_b": 0.25, "b_start": 0.4, "wait_b": 0.5, "to_a": 0.75, "a_start": 0.9, "finished": 1.0} if two
                else {"wait_a": 0.0, "to_b": 0.5, "a_change": 0.85, "finished": 1.0})
        rtxt = ""
        if r and run and ph in frac:
            n = max(1, r.cfg["safety"]["max_rounds"]); rtxt = f"Round {r.round} / {n}"
            self.m_round.set_value(((r.round - 1) + frac[ph]) / n * 100, f"round {r.round} of {n}"); self.l_round.setText(rtxt)
        elif not run: self.l_round.setText("Dry-run: no rounds" if self.mode == "dry-run" else "-")
        lim = {"wait_a": "a_timeout_s", "wait_b": "b_timeout_s", "b_start": "busy_start_timeout_s", "a_start": "busy_start_timeout_s", "a_change": "a_timeout_s"}.get(ph)
        if r and run and lim:
            el, tot = time.time() - self.phase_since, r.w.get(lim, 1800)
            self.m_wait.set_value(el / tot * 100, f"{self.fmt(el)} of {self.fmt(tot)}"); self.l_wait.setText(f"{self.fmt(el)} / {self.fmt(tot)}")
        else: self.m_wait.set_value(0); self.l_wait.setText("-")
        if r and r.last_saved:
            pv = (r.progress or {}).get("preview", "")
            self.l_last.setText((pv[:160] if (pv and self.t_showtext.isChecked()) else "Saved") + f"  ({os.path.basename(r.last_saved)})")
        self.l_time.setText(f"Running {self.fmt(time.time() - self.started_at)}" if run else "")
        if run and self.mode != "dry-run":
            self.hud.set_run(self.mode, rtxt, txt, bool(r.paused), True)
            self.hud.set_prompt(r.awaiting, self.keys["confirm"] if self.hk.is_ready("confirm") else "")
            if r.awaiting and not getattr(self, "_alerted", False):
                QApplication.alert(self, 0); self._alerted = True
            if not r.awaiting: self._alerted = False
        self.refresh_buttons()

    @staticmethod
    def fmt(s):
        return R.fmt_dur(s)

    def paintEvent(self, _):
        theme.paint_window_bg(self)

    def closeEvent(self, e):
        if self.running():
            if QMessageBox.question(self, "Stop and quit?", "A run is active. Stop it and quit CPR?", QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
                e.ignore(); return
            self.ev_stop.set(); self.thread.join(timeout=3)
        if not self.args.screenshot:
            g = self.geometry(); self.write_cfg(lambda c: c.setdefault("ui", {}).update(geometry=[g.x(), g.y(), g.width(), g.height()]))
        self.hk.unregister_all(); self.hud.close()
        if self.tray: self.tray.hide()
        e.accept()


# ------------------------------------------------------------------ start-up
_MUTEX = []


def single_instance(home):
    """True if this is the only CPR window for this folder; otherwise bring the other one to the front."""
    if sys.platform != "win32":
        return True
    import hashlib
    name = "Local\\CPR-" + hashlib.sha1(os.path.abspath(home).lower().encode()).hexdigest()[:12]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    h = k32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        hw = ctypes.windll.user32.FindWindowW(None, APP_TITLE)
        if hw:
            ctypes.windll.user32.ShowWindow(hw, 9); ctypes.windll.user32.SetForegroundWindow(hw)
        return False
    _MUTEX.append(h); return True


def run(args, mode, home):
    try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CopyPasteRelay.App")
    except Exception: pass
    theme.HOME[0] = home
    try: theme.SCALE[0] = float(json.load(open(args.config, encoding="utf-8")).get("ui", {}).get("text_scale", 1.0))
    except Exception: pass
    try: ui = json.load(open(args.config, encoding="utf-8")).get("ui", {})
    except Exception: ui = {}
    app = QApplication(sys.argv[:1]); app.setApplicationName(APP_NAME)
    theme.apply_theme(app, str(ui.get("theme", "system")).lower(), reduce_motion=ui.get("reduce_motion", False), mica=ui.get("mica", True))
    app.setFont(type_font("body"))
    if not args.screenshot and not single_instance(home):
        return 0
    win = Window(args, mode, home)
    if args.screenshot:     # dev aid: keep the window on top (and away from the screen edge) so a screen capture shows only CPR
        win.setWindowFlag(Qt.WindowStaysOnTopHint, True); win.move(160, 80)
    win.show(); theme.window_chrome(win, mica=win.testAttribute(Qt.WA_TranslucentBackground))
    win.log.info("theme: %s (setting %s), window backdrop: %s, animations: %s", theme.STATE["mode"], theme.STATE["setting"],
                 "Mica" if theme.uses_mica(win) else "solid", "on" if theme.motion_on() else "off")
    tab = int(os.environ.get("CPR_TAB", "0"))  # dev aids for screenshots
    if tab: win.tabs.setCurrentIndex(tab)
    size = os.environ.get("CPR_SIZE", "")
    if "x" in size: win.resize(*[int(x) for x in size.split("x")])
    scroll_to = os.environ.get("CPR_SCROLL", "")
    if scroll_to:   # dev aid: scroll Settings to a section (privacy, display, ...)
        def do_scroll():
            h = win.section_hdrs.get(scroll_to)
            if h is not None: win.settings_scroll.verticalScrollBar().setValue(h.mapTo(win.settings_scroll.widget(), h.rect().topLeft()).y() - 8)
        QTimer.singleShot(600, do_scroll)
    if os.environ.get("CPR_DEMO") == "sysswitch" and args.screenshot:
        # dev aid: theme stays "System"; capture, then stand in for a Windows light/dark change and let the normal poll pick it up
        def grab(path):
            g, scr = win.frameGeometry(), (win.screen() or app.primaryScreen()); o = scr.geometry().topLeft()
            (scr.grabWindow(0, g.x() - o.x(), g.y() - o.y(), g.width(), g.height()) if theme.uses_mica(win) else win.grab()).save(path)
        def flip():
            grab(args.screenshot.replace(".png", "_before.png")); theme._SIM_DARK[0] = theme.STATE["mode"] != "dark"; theme._poll(app)
            win.log.info("demo: system scheme changed to %s; CPR now %s", "dark" if theme._SIM_DARK[0] else "light", theme.STATE["mode"])
        QTimer.singleShot(int((args.seconds or 6) * 500), flip)
    if os.environ.get("CPR_DEMO") == "halt":
        win.halt.show_halt(messages.explain("composer_not_empty", "destination composer is not empty (would clobber a draft)", {"a": win.nA(), "b": win.nB()},
                                            {"src": "a", "dest": "b", "copied": True, "saved": "x"}))
    dlg = os.environ.get("CPR_DIALOG", "")
    if dlg:
        def open_dlg():
            if dlg == "editor": d = ProfileEditor(win, home, win.profile, False, args.config)
            elif dlg == "picker": d = WindowPicker(win)
            elif dlg == "about": d = AboutDialog(win, home, win.hk.status)
            elif dlg == "guide": d = FirstRunGuide(win, home, win.stop_status, args.config)
            elif dlg == "target":
                cfg = win.build_run_cfg()
                d = TargetCheck(win, args.config, home, cfg["profile"], os.environ.get("CPR_MODE", "live"), cfg["safety"]["max_rounds"], win.stop_status, cfg)
                if os.environ.get("CPR_ACK") == "1":       # dev aid: show the switches turned on (for the enabled-start screenshot)
                    for t in (d.ack_untested, d.ack_stop):
                        if not t.isHidden(): t.setChecked(True)
            elif dlg == "hud":
                d = win.hud; d.running(); d.set_run("step", "Round 1 / 3", "Taking the source's text and pasting it into the target")
                d.set_prompt(dict(action="paste", dest=win.nB(), title="Example target window", chars=1234, composer="Message",
                                  preview=guards.preview("Here is the example text that would be pasted. It is shown so you can check it before anything is sent.")), "F7")
            else:
                ro = os.environ.get("CPR_ROLE", "b"); f = detect.find_window(win.profile[ro]["window"])
                d = ProbeDialog(win, f[0], f[1], win.profile[ro])
            ds = os.environ.get("CPR_DLG_SIZE", "")
            if "x" in ds: d.setMinimumSize(0, 0); d.resize(*[int(x) for x in ds.split("x")])
            d.show()
            QTimer.singleShot(int(float(os.environ.get("CPR_DIALOG_WAIT", "4")) * 1000), lambda: (d.grab().save(args.screenshot.replace(".png", f"_{dlg}.png")), d.close()))
        QTimer.singleShot(300, open_dlg)
    if args.screenshot:
        def shot():
            if theme.uses_mica(win):      # the backdrop is drawn by Windows, so capture the screen area of the window
                g, scr = win.frameGeometry(), (win.screen() or app.primaryScreen()); o = scr.geometry().topLeft()
                scr.grabWindow(0, g.x() - o.x(), g.y() - o.y(), g.width(), g.height()).save(args.screenshot)
            else:
                win.grab().save(args.screenshot)
            win.log.info("screenshot saved: %s", args.screenshot); app.quit()
        QTimer.singleShot(int((args.seconds or 6) * 1000), shot)
    return app.exec()
