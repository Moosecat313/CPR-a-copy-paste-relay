"""Dialogs: window picker, probe ("find parts automatically"), profile editor, Target check, first-run guide, About.
All read-only toward other apps: nothing here clicks, copies, pastes or types into another window."""
import json, logging, os, re, threading
from PySide6.QtCore import QFileInfo, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QComboBox, QFileIconProvider, QGridLayout, QHBoxLayout, QPlainTextEdit, QScrollArea,
                               QStackedWidget, QTabWidget, QVBoxLayout, QWidget)
import detect, guards, hotkeys, profiles, theme, uia
import relay as R
from theme import (CAUTION, CRITICAL, MUTED, SUCCESS, TEXT, Card, Dlg, GoldButton, NumberBox, Overlay, SegButton, Toggle, combo,
                   edit_line, lab, preview_label, set_role, set_row, table)
from version import APP_LONG, APP_NAME, APP_TITLE, __version__

SIDE = {"a": "Source window (A)", "b": "Target window (B)"}


class Worker(QObject):
    """Run fn in a background thread (COM initialised) and deliver (result, error) on the GUI thread."""
    done = Signal(object, str)

    def __init__(self, fn, parent=None):
        super().__init__(parent); self.fn = fn

    def start(self):
        def go():
            try:
                try:
                    import pythoncom; pythoncom.CoInitialize()
                except Exception:
                    pass
                self.done.emit(self.fn(), "")
            except Exception as e:
                self.done.emit(None, str(e) or repr(e))
        threading.Thread(target=go, daemon=True).start()
        return self


def read_only_check(cfg_path, home, profile):
    """Look at both windows without touching them: rehearsal (window, message box, text preview, checks) + all matches."""
    cfg = R.load_cfg(cfg_path, profile=profile, home=home, strict=False)
    relay = R.Relay(cfg, "dry-run", logging.getLogger("relay"), threading.Event(), threading.Event(), False)
    relay.rehearse()
    hits = {r: detect.find_windows(cfg["ep"][r]["window"]) if cfg["ep"][r]["window"]["title_regex"] else [] for r in ("a", "b")}
    return dict(rehearsal=relay.rehearsal, hits=hits, names=relay.names())


# ------------------------------------------------------------------ window picker
_ICONS = {}


def exe_icon(exe):
    if exe not in _ICONS:
        try: _ICONS[exe] = QFileIconProvider().icon(QFileInfo(exe)) if exe else None
        except Exception: _ICONS[exe] = None
    return _ICONS[exe]


class WindowTable(QWidget):
    """Visible top-level windows (icon, title, program, size). Enter or double-click chooses."""
    chosen = Signal(dict)

    def __init__(self):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        f = QHBoxLayout(); self.flt = edit_line("", "Type to filter by title or program", "Filter windows"); f.addWidget(self.flt, 1)
        rb = GoldButton("&Refresh", False, 100, 34); rb.clicked.connect(self.refresh); f.addWidget(rb); v.addLayout(f)
        self.tbl = table(["Window title", "Program", "Size"], [430, 170, 100], "Open windows"); v.addWidget(self.tbl, 1)
        self.tbl.itemDoubleClicked.connect(lambda *_: self.emit_choice()); self.flt.textChanged.connect(self.fill)
        QShortcut(QKeySequence(Qt.Key_Return), self.tbl, activated=self.emit_choice, context=Qt.WidgetShortcut)
        self.wins, self.rows = [], []; self.refresh()

    def refresh(self):
        try: self.wins = detect.list_windows()
        except Exception: self.wins = []
        self.fill()

    def fill(self):
        q = self.flt.text().lower().strip()
        self.rows = [w for w in self.wins if not q or q in w["title"].lower() or q in os.path.basename(w["exe"]).lower()]
        self.tbl.setRowCount(len(self.rows))
        for i, w in enumerate(self.rows):
            set_row(self.tbl, i, [w["title"], os.path.basename(w["exe"]), f"{w['size'][0]}\u00d7{w['size'][1]}"], i, exe_icon(w["exe"]))
        if self.rows: self.tbl.selectRow(0)

    def current(self):
        r = self.tbl.currentRow(); return self.rows[r] if 0 <= r < len(self.rows) else None

    def emit_choice(self):
        if self.current(): self.chosen.emit(self.current())


class WindowPicker(Dlg):
    def __init__(self, parent, heading="Choose a window"):
        super().__init__(parent, "Pick a window", 820, 520); self.choice = None
        v = QVBoxLayout(self); v.setContentsMargins(24, 16, 24, 16); v.setSpacing(8)
        v.addWidget(lab(heading, "h1", TEXT)); v.addWidget(lab("Only visible windows are listed. CPR doesn't focus or click anything while you choose.", "small", MUTED, wrap=True))
        self.wt = WindowTable(); v.addWidget(self.wt, 1); self.wt.chosen.connect(self.pick)
        r = QHBoxLayout(); r.addStretch()
        cb = GoldButton("Cancel", False, 100, 36); cb.clicked.connect(self.reject)
        ok = GoldButton("&Select", True, 110, 36); ok.clicked.connect(self.wt.emit_choice); ok.setDefault(True)
        r.addWidget(cb); r.addWidget(ok); v.addLayout(r); self.wt.tbl.setFocus()

    def pick(self, w):
        self.choice = w; self.accept()


def title_regex_for(title, exe):
    """A sensible title pattern: exact title, or 'page part .* app part' for 'Page - App' titles."""
    if " - " in title:
        head, tail = title.rsplit(" - ", 1)
        return re.escape(head[:40]) + ".*" + re.escape(tail)
    return "^" + re.escape(title) + "$"


# ------------------------------------------------------------------ probe
class ProbeDialog(Dlg):
    """Read-only UI Automation probe of one window: candidate parts, outline on screen, and 'use as ...' buttons."""
    loaded = Signal(object, str)
    chosen = Signal(str, dict)     # what ('composer'|'copy'|'stop'|'text'|'stable'), element dict

    ROLES = [["message box"], ["copy button"], ["send/stop button"], ["message text"], None]

    def __init__(self, parent, hwnd, title, ep_cfg):
        super().__init__(parent, f"Find parts \u2014 {title[:50]}", 1000, 640); self.hwnd, self.cands, self.ep = hwnd, [], ep_cfg
        self.overlay = Overlay(); self.loaded.connect(self.on_loaded)
        v = QVBoxLayout(self); v.setContentsMargins(24, 16, 24, 16); v.setSpacing(8)
        v.addWidget(lab("Find the parts of this window", "h1", TEXT))
        v.addWidget(lab("These are the parts the app exposes for accessibility. Select a row to outline it on screen, then say what it is. Nothing is clicked.", "small", MUTED, wrap=True))
        fr = QHBoxLayout(); l = lab("&Show", "body", MUTED); fr.addWidget(l); self.flt = QComboBox(); l.setBuddy(self.flt)
        self.flt.addItems(["Message boxes", "Copy buttons", "Send / stop buttons", "Message text", "Everything"]); self.flt.setAccessibleName("Show")
        self.flt.currentIndexChanged.connect(self.fill); fr.addWidget(self.flt); fr.addStretch()
        self.l_status = lab("Reading the window\u2026 (this can take a few seconds)", "small", MUTED); fr.addWidget(self.l_status); v.addLayout(fr)
        self.tbl = table(["Kind", "Type", "Name / text", "Position"], [130, 90, 550, 170], "Parts found"); v.addWidget(self.tbl, 1)
        self.tbl.itemSelectionChanged.connect(self.highlight)
        self.preview = lab("", "small", MUTED, wrap=True); v.addWidget(self.preview)
        b = QHBoxLayout(); b.setSpacing(8)
        for txt, what in (("Use as message box", "composer"), ("Use as Copy button", "copy"), ("Use as Stop button", "stop"),
                          ("Read the last message text", "text"), ("Finished = text stops changing", "stable")):
            g = GoldButton(txt, False, 150, 34); g.clicked.connect(lambda _=False, w=what: self.choose(w)); b.addWidget(g)
        b.addStretch(); cl = GoldButton("Close", True, 90, 34); cl.clicked.connect(self.accept); b.addWidget(cl); v.addLayout(b)
        Worker(self.work, self).start().done.connect(self.loaded.emit)

    def work(self):
        items = uia.snapshot(self.hwnd, 0)
        if len(items) < 20:
            import time; time.sleep(2.5); items = uia.snapshot(self.hwnd, 0)   # some apps build the tree after the first query
        edit = uia.find_edit(items, self.ep["composer"]["edit_name"])
        txt, why = uia.last_text(items, edit, self.ep["copy"])
        return dict(cands=uia.probe(items), n=len(items), preview=txt or "", why=why)

    def on_loaded(self, d, err):
        if d is None:
            self.l_status.setText("Couldn't read this window: " + err); return
        self.cands = d["cands"]
        if self.parent() is not None and hasattr(self.parent(), "last_cands"): self.parent().last_cands = self.cands
        self.l_status.setText(f"{d['n']} parts read, {len(self.cands)} useful"); self.fill()
        pv = guards.preview(d["preview"], 240)
        self.preview.setText("The last message text would be:  " + (pv if pv else f"(none: {d['why']})"))

    def fill(self):
        want = self.ROLES[self.flt.currentIndex()]
        self.rows = [c_ for c_ in self.cands if want is None or c_["role"] in want]
        if want and "message text" in want: self.rows = self.rows[-40:]
        self.tbl.setRowCount(len(self.rows))
        for i, e in enumerate(self.rows):
            l, t_, r, b = e["rect"]
            set_row(self.tbl, i, [e["role"], e["ctype"], (e["name"][:90] + ("\u2026" if len(e["name"]) > 90 else "")) or "(no name)", f"{l},{t_}  {r - l}\u00d7{b - t_}"], i)

    def current(self):
        r = self.tbl.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def highlight(self):
        e = self.current()
        if e: self.overlay.show_rect(e["rect"])
        else: self.overlay.hide()

    def choose(self, what):
        e = self.current()
        if e is None and what not in ("text", "stable"):
            self.preview.setText("Select a row first."); return
        self.chosen.emit(what, e or {})
        self.preview.setText({"composer": "Message box set.", "copy": "Copy button set.", "stop": "Stop button set.",
                              "text": "The reply will be read directly from the window.", "stable": "Finished = the text stops changing."}[what])

    def done(self, r):
        self.overlay.hide(); super().done(r)


# ------------------------------------------------------------------ rehearsal / check view
class SideView(Card):
    """One side of a read-only check: window, matches, message box, state, text preview and checks."""
    def __init__(self, role, name):
        super().__init__(); self.role = role
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(4)
        self.head = lab(f"{SIDE[role]} \u2014 {name}", "h2", TEXT); v.addWidget(self.head)
        self.l_win = lab("", "mono", TEXT, wrap=True); self.l_win.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.l_win)
        self.l_box = lab("", "small", MUTED, wrap=True); v.addWidget(self.l_box)
        self.l_prev_h = lab("Next text it would take", "small", MUTED); v.addWidget(self.l_prev_h)
        self.l_prev = preview_label(""); self.l_prev.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.l_prev)
        self.l_checks = lab("", "small", TEXT, wrap=True); v.addWidget(self.l_checks)

    def show_data(self, d, hits=None):
        if not d or not d.get("found"):
            self.l_win.setText("\u2717 " + ((d or {}).get("error") or "Not checked yet")); self.l_box.setText("")
            self.l_prev.setText("(nothing)"); self.l_checks.setText(""); return
        n = d.get("n", 1)
        self.l_win.setText(f"Window: \u201c{d['title']}\u201d  \u00b7  {os.path.basename(d.get('exe') or '') or 'program unknown'}"
                           + ("" if n <= 1 else f"\n\u26a0 {n} windows match \u2014 Step and Live need you to choose one"))
        set_role(self.l_win, (CAUTION if n > 1 else TEXT))
        box = ("\u2713 Message box found" + (f" (\u201c{d['composer']}\u201d)" if d["composer"] and d["composer"] != "(unnamed)" else "")
               + (" and empty" if d["composer_empty"] else " \u2014 \u26a0 it has text in it now")) if d["composer"] else "\u2717 Message box not found"
        st = {"done": "finished", "busy": "working", "unknown": "unknown"}.get(d["state"], d["state"])
        self.l_box.setText(f"{box}  \u00b7  state: {st}" + (f"  \u00b7  \u26a0 stop message on screen: {d['banner'][:60]}" if d.get("banner") else ""))
        if d["text"]:
            self.l_prev.setText(d["preview"]); self.l_prev_h.setText(f"Next text it would take ({len(d['text']):,} characters; {d['how']})")
            self.l_checks.setText("   ".join(("\u2713 " if v["ok"] else "\u2717 ") + v["label"] for v in d["verdicts"]))
        else:
            self.l_prev.setText(f"(nothing to take right now: {d['how']})"); self.l_prev_h.setText("Next text it would take"); self.l_checks.setText("")


class RehearsalView(theme.Responsive):
    """Both sides of a read-only check, side by side (one under the other in a narrow window)."""
    def __init__(self, names):
        sides = {r: SideView(r, names.get(r, r)) for r in ("a", "b")}
        super().__init__([(sides["a"], 1), (sides["b"], 1)], 560, 8); self.sides = sides

    def show_data(self, reh):
        for r in ("a", "b"): self.sides[r].show_data((reh or {}).get(r))

    def set_names(self, names):
        for r in ("a", "b"): self.sides[r].head.setText(f"{SIDE[r]} \u2014 {names.get(r, r)}")


# ------------------------------------------------------------------ profile editor
COPY_MODES = ["after_label", "last_button", "last_text"]
COPY_LABELS = ["The Copy button next to a labelled box", "The last Copy button after your message", "Read the last message text directly"]
BUSY_MODES = ["pixel", "text_stable"]
BUSY_LABELS = ["The round send/stop button changes (pixel check)", "The text stops changing for a few checks"]


def grid_row(g, r, text, w, tip=""):
    l = lab(text, "body", TEXT, buddy=w); g.addWidget(l, r, 0); g.addWidget(w, r, 1)
    if tip: l.setToolTip(tip); w.setToolTip(tip)
    return l


class EndpointForm(QWidget):
    """Editor page for one side of a profile (A = source or B = target). Basic fields first; Advanced ones hidden."""
    def __init__(self, parent_dlg, role, ep, home):
        super().__init__(); self.dlg, self.role, self.ep, self.home = parent_dlg, role, ep, home
        self.adv = []
        v = QVBoxLayout(self); v.setContentsMargins(4, 8, 12, 8); v.setSpacing(6)
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(8); g.setColumnStretch(1, 1); r = 0
        self.name = edit_line(ep["name"], "e.g. Writer", "Display name"); grid_row(g, r, "Display &name", self.name); r += 1
        self.sub = edit_line(ep["subtitle"], "short description, e.g. 'desktop app'", "Short description"); grid_row(g, r, "Description", self.sub); r += 1
        v.addLayout(g)
        v.addWidget(lab("Which window", "h2", TEXT))
        wr = QHBoxLayout()
        pk = GoldButton("&Pick window\u2026", False, 140, 34, tip="Choose from the open windows"); pk.clicked.connect(self.pick); wr.addWidget(pk)
        pb = GoldButton("&Find parts automatically\u2026", False, 200, 34, tip="Read the window's parts (read-only) and choose the message box and Copy button"); pb.clicked.connect(self.probe); wr.addWidget(pb)
        wr.addStretch(); v.addLayout(wr)
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(8); g.setColumnStretch(1, 1); r = 0
        self.rx = QPlainTextEdit("\n".join(ep["window"]["title_regex"])); self.rx.setFixedHeight(58); self.rx.setPlaceholderText("Window title pattern (filled in when you pick a window)")
        self.rx.setAccessibleName("Window title pattern"); self.rx.setTabChangesFocus(True); self.rx.setFont(theme.type_font("mono"))
        grid_row(g, r, "Window title pattern", self.rx, "A regular expression per line; any line may match. Filled in by Pick window."); r += 1
        self.exe = edit_line(ep["window"]["require_exe_contains"], "program file, e.g. app.exe (recommended)", "Program filter")
        grid_row(g, r, "Program", self.exe, "Only windows of a program whose path contains this text."); r += 1
        self.l_match = lab("", "small", MUTED, wrap=True); g.addWidget(self.l_match, r, 1); r += 1
        self.exe_x = edit_line(ep["window"]["exclude_exe_contains"], "program must NOT contain", "Exclude program")
        self.adv.append(grid_row(g, r, "Not this program", self.exe_x)); self.adv.append(self.exe_x); r += 1
        v.addLayout(g)
        v.addWidget(lab("Reading and pasting", "h2", TEXT))
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(8); g.setColumnStretch(1, 1); r = 0
        self.edit = edit_line(ep["composer"]["edit_name"], "leave blank to use the last one", "Message box name")
        grid_row(g, r, "&Message box", self.edit, "The name the app gives its message box. Blank = the last text box in the window. Prefix re: for a pattern."); r += 1
        self.cmode = combo(COPY_LABELS, COPY_MODES.index(ep["copy"]["mode"]), "Where to read the reply"); grid_row(g, r, "Where to read the reply", self.cmode); r += 1
        self.c_btn = edit_line(ep["copy"]["button"], "e.g. Copy", "Copy button name"); self.l_cbtn = grid_row(g, r, "Copy button name", self.c_btn); r += 1
        self.c_label = edit_line(ep["copy"]["label"], "", "Label text"); self.l_clabel = grid_row(g, r, "Label above the box", self.c_label); r += 1
        self.c_user = edit_line(ep["copy"]["user_msg_copy"], "", "Copy button on your own messages")
        self.adv += [grid_row(g, r, "Copy button on your own messages", self.c_user, "Used to tell your messages from replies."), self.c_user]; r += 1
        self.c_min = NumberBox(0, 500, ep["copy"]["min_chars"], 5, 0, " characters", "Minimum message length")
        self.adv += [grid_row(g, r, "Ignore texts shorter than", self.c_min), self.c_min]; r += 1
        self.c_gap = NumberBox(0, 400, ep["copy"]["block_gap_px"], 10, 0, " px", "Join paragraphs within")
        self.adv += [grid_row(g, r, "Join paragraphs closer than", self.c_gap, "Joins text pieces of one reply that are this close together."), self.c_gap]; r += 1
        self.bmode = combo(BUSY_LABELS, BUSY_MODES.index(ep["busy"]["method"]), "How CPR knows the app has finished")
        grid_row(g, r, "How CPR knows it has finished", self.bmode); r += 1
        self.stable = NumberBox(1, 60, ep["busy"]["text_stable_polls"], 1, 0, " checks", "Quiet checks before finished")
        self.l_stable = grid_row(g, r, "Quiet checks before \u201cfinished\u201d", self.stable); r += 1
        self.stop_rx = edit_line(ep["busy"]["stop_button_regex"], "optional", "Stop button name pattern"); self.stop_rx.setFont(theme.type_font("mono"))
        self.adv += [grid_row(g, r, "Stop button name (pattern)", self.stop_rx, "While a button with this name is near the message box, the app counts as working."), self.stop_rx]; r += 1
        self.pix_idle = edit_line(ep["pixel"]["idle_ref"], "optional image file", "Idle button image")
        self.pix_busy = edit_line(ep["pixel"]["busy_ref"], "optional image file", "Busy button image")
        self.adv += [grid_row(g, r, "Idle button image", self.pix_idle, "Reference picture of the send button when idle (make one with capture_refs.py)."), self.pix_idle]; r += 1
        self.adv += [grid_row(g, r, "Busy button image", self.pix_busy), self.pix_busy]; r += 1
        self.stop_text = edit_line(ep["stop_text"], "e.g. usage\\s+limit", "Stop if this text appears"); self.stop_text.setFont(theme.type_font("mono"))
        grid_row(g, r, "Stop if this text appears", self.stop_text, "A pattern. If it shows as a current message near the message box, CPR stops."); r += 1
        self.items_rx = edit_line(ep.get("message_item_regex", ""), "optional pattern", "Other buttons that mark a message"); self.items_rx.setFont(theme.type_font("mono"))
        self.adv += [grid_row(g, r, "Other buttons that mark a message", self.items_rx, "Helps decide whether a stop message is current or old history."), self.items_rx]; r += 1
        v.addLayout(g)
        self.ocr = Toggle("Also read the strip above the message box as an image (OCR) for that text"); self.ocr.setChecked(ep["ocr_banner"]); v.addWidget(self.ocr); self.adv.append(self.ocr)
        v.addStretch()
        self.cmode.currentIndexChanged.connect(self.mode_changed); self.bmode.currentIndexChanged.connect(self.mode_changed)
        self.t_match = QTimer(self); self.t_match.setSingleShot(True); self.t_match.timeout.connect(self.update_match)
        self.rx.textChanged.connect(lambda: self.t_match.start(600)); self.exe.textChanged.connect(lambda: self.t_match.start(600))
        self.exe_x.textChanged.connect(lambda: self.t_match.start(600))
        self.mode_changed(); QTimer.singleShot(200, self.update_match)

    def set_advanced(self, on):
        for w in self.adv: w.setVisible(on)
        self.mode_changed()

    def mode_changed(self):
        m, adv = COPY_MODES[self.cmode.currentIndex()], self.dlg.t_adv.isChecked()
        for w in (self.c_btn, self.l_cbtn): w.setVisible(m != "last_text")
        for w in (self.c_label, self.l_clabel): w.setVisible(m == "after_label")
        for w in (self.stable, self.l_stable): w.setVisible(BUSY_MODES[self.bmode.currentIndex()] == "text_stable")
        for w in (self.c_min, self.c_gap): w.setVisible(adv)

    def update_match(self):
        spec = self.value()["window"]
        pats = [p for p in spec["title_regex"] if p.strip()]
        if not pats:
            self.l_match.setText("\u2717 No window chosen yet \u2014 press Pick window."); set_role(self.l_match, CRITICAL); return
        try:
            for p in pats: re.compile(p)
            hits = detect.find_windows(spec)
        except re.error as e:
            self.l_match.setText(f"\u2717 Pattern error: {e}"); set_role(self.l_match, CRITICAL); return
        except Exception:
            hits = []
        wild = any(guards.is_wildcard(p) for p in pats) and not spec["require_exe_contains"].strip()
        if wild:
            t, col = "\u2717 This pattern matches every window. Pick the window again or add a program.", CRITICAL
        elif not hits:
            t, col = "\u25cb Matches no open window right now (that's fine if it isn't open).", MUTED
        elif len(hits) == 1:
            t, col = f"\u2713 Matches 1 window: \u201c{hits[0]['title'][:70]}\u201d", SUCCESS
        else:
            t, col = f"\u26a0 Matches {len(hits)} windows \u2014 CPR will ask which one, or make the pattern more specific: " + "; ".join(f"\u201c{h['title'][:30]}\u201d" for h in hits[:3]), CAUTION
        self.l_match.setText(t); set_role(self.l_match, col)

    def pick(self):
        d = WindowPicker(self.dlg, "Pick the window for " + SIDE[self.role])
        if d.exec() and d.choice:
            w = d.choice; self.rx.setPlainText(title_regex_for(w["title"], w["exe"])); self.exe.setText(os.path.basename(w["exe"]))
            base = os.path.splitext(os.path.basename(w["exe"]))[0]
            if not self.name.text() or self.name.text() in ("App", "Source window", "Target window"): self.name.setText(base[:1].upper() + base[1:])
            self.sub.setText(self.sub.text() or w["title"][:50]); self.update_match()

    def probe(self):
        f = None
        try: f = detect.find_window(self.value()["window"]) if self.value()["window"]["title_regex"] else None
        except Exception: pass
        if not f:
            d = WindowPicker(self.dlg, "Pick the window to read")
            if not (d.exec() and d.choice): return
            f = (d.choice["hwnd"], d.choice["title"])
        pd = ProbeDialog(self.dlg, f[0], f[1], self.value()); pd.chosen.connect(self.apply_choice); pd.exec()

    def apply_choice(self, what, e):
        if what == "composer": self.edit.setText(e["name"] if e["name"] else "")
        elif what == "copy":
            self.cmode.setCurrentIndex(1); self.c_btn.setText(e["name"])
            if not any(c_["name"] == self.c_user.text() for c_ in (self.dlg.last_cands or [])): self.c_user.setText("")
        elif what == "stop":
            self.stop_rx.setText("^" + re.escape(e["name"]) + "$")
        elif what == "text": self.cmode.setCurrentIndex(2)
        elif what == "stable": self.bmode.setCurrentIndex(1)

    def value(self):
        pixel = self.bmode.currentIndex() == 0
        return {"name": self.name.text().strip() or ("Source window" if self.role == "a" else "Target window"), "subtitle": self.sub.text().strip(),
                "window": {"title_regex": [x for x in self.rx.toPlainText().splitlines() if x.strip()],
                           "require_exe_contains": self.exe.text().strip(), "exclude_exe_contains": self.exe_x.text().strip()},
                "composer": {"edit_name": self.edit.text().strip()},
                "copy": {"mode": COPY_MODES[self.cmode.currentIndex()], "label": self.c_label.text().strip(), "button": self.c_btn.text().strip(),
                         "user_msg_copy": self.c_user.text().strip(), "require_after_last_user_msg": True,
                         "min_chars": int(self.c_min.value()), "block_gap_px": int(self.c_gap.value())},
                "busy": {"method": BUSY_MODES[self.bmode.currentIndex()], "stop_button_regex": self.stop_rx.text().strip(),
                         "text_stable_polls": int(self.stable.value())},
                "pixel": {"enabled": pixel and bool(self.pix_idle.text().strip() or self.pix_busy.text().strip()),
                          "idle_ref": self.pix_idle.text().strip(), "busy_ref": self.pix_busy.text().strip()},
                "stop_text": self.stop_text.text().strip(), "ocr_banner": self.ocr.isChecked(), "message_item_regex": self.items_rx.text().strip()}


class ProfileEditor(Dlg):
    """Create or edit a profile (profiles\\<id>.json). Source / Target / Checks tabs; Save and Cancel always visible."""
    saved = Signal(str)

    def __init__(self, parent, home, profile, is_new, cfg_path=None):
        super().__init__(parent, "New profile" if is_new else f"Edit profile \u2014 {profile['name']}", 940, 720)
        self.setMinimumSize(640, 460)
        self.home, self.p, self.is_new, self.last_cands, self.cfg_path = home, profiles.normalize(profile), is_new, [], cfg_path
        v = QVBoxLayout(self); v.setContentsMargins(24, 16, 24, 16); v.setSpacing(8)
        top = QHBoxLayout(); self.name = edit_line(self.p["name"], "Profile name", "Profile name"); self.name.setMinimumWidth(int(160 * theme.SCALE[0]))
        top.addWidget(lab("Profile &name", "body", MUTED, buddy=self.name)); top.addWidget(self.name, 1); top.addSpacing(12)
        self.d2, self.d1 = SegButton("Two-way  A \u21c4 B", 130), SegButton("One-way  A \u2192 B", 130)
        for b in (self.d2, self.d1): b.group = "dir"
        self.d2.setChecked(self.p["direction"] == "two_way"); self.d1.setChecked(self.p["direction"] != "two_way")
        self.d2.clicked.connect(lambda: (self.d2.setChecked(True), self.d1.setChecked(False))); self.d1.clicked.connect(lambda: (self.d1.setChecked(True), self.d2.setChecked(False)))
        top.addWidget(lab("Direction", "body", MUTED)); top.addWidget(self.d2); top.addWidget(self.d1); v.addLayout(top)
        r2 = QHBoxLayout(); self.desc = edit_line(self.p["description"], "what this relay is for", "Profile description"); r2.addWidget(self.desc, 1)
        self.t_adv = Toggle("Show advanced options"); r2.addWidget(self.t_adv); v.addLayout(r2)
        self.l_tested = lab(("\u2713 " if self.p["tested"] else "\u25cb ") + profiles.tested_text(self.p), "small", SUCCESS if self.p["tested"] else CAUTION); v.addWidget(self.l_tested)
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True)
        self.fa, self.fb = EndpointForm(self, "a", self.p["a"], home), EndpointForm(self, "b", self.p["b"], home)
        for f, t in ((self.fa, "Source window (A)"), (self.fb, "Target window (B)")):
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(f); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.tabs.addTab(sc, t)
        chk = QWidget(); cv = QVBoxLayout(chk); cv.setContentsMargins(4, 10, 12, 8); cv.setSpacing(8)
        cv.addWidget(lab("Optional checks on the text, per direction. CPR checks the first 300 characters against a pattern and stops if it doesn't match. Leave blank to allow any text.", "small", MUTED, wrap=True))
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(8); g.setColumnStretch(1, 1)
        self.g_ab, self.g_ba = edit_line(self.p["a_to_b"]["must_match"], "blank = any text", "Text sent A to B must match"), edit_line(self.p["b_to_a"]["must_match"], "blank = any text", "Text sent B to A must match")
        grid_row(g, 0, "Text sent A \u2192 B must match", self.g_ab); grid_row(g, 1, "Text sent B \u2192 A must match", self.g_ba); cv.addLayout(g)
        cv.addWidget(lab("Always on, for every profile: no empty text, a size limit, never the same text twice in a row, the message box must be empty, "
                         "a check for things that look like secrets, and Stop on the run bar.", "small", MUTED, wrap=True)); cv.addStretch()
        self.tabs.addTab(chk, "Checks"); v.addWidget(self.tabs, 1)
        self.result = RehearsalView({"a": self.p["a"]["name"], "b": self.p["b"]["name"]}); self.result.hide(); v.addWidget(self.result)
        self.msg = lab("", "small", CRITICAL, wrap=True); v.addWidget(self.msg)
        b = QHBoxLayout()
        self.b_test = GoldButton("&Test this profile", False, 160, 36, tip="Look at both windows now (read-only) and show what would be sent")
        self.b_test.clicked.connect(self.test); b.addWidget(self.b_test); b.addStretch()
        cb, sv = GoldButton("Cancel", False, 100, 36), GoldButton("&Save profile", True, 140, 36)
        cb.clicked.connect(self.reject); sv.clicked.connect(self.save); sv.setDefault(True); b.addWidget(cb); b.addWidget(sv); v.addLayout(b)
        self.t_adv.toggled.connect(self.set_advanced); self.set_advanced(False); self.name.setFocus()

    def set_advanced(self, on):
        self.fa.set_advanced(on); self.fb.set_advanced(on)

    def build(self):
        p = dict(self.p); p["name"] = self.name.text().strip() or "Untitled"
        p["direction"] = "two_way" if self.d2.isChecked() else "one_way"; p["description"] = self.desc.text().strip()
        p["a"], p["b"] = self.fa.value(), self.fb.value()
        p["a_to_b"], p["b_to_a"] = {"must_match": self.g_ab.text()}, {"must_match": self.g_ba.text()}
        if self.is_new: p["id"] = profiles.unique_id(self.home, profiles.slug(p["name"]))
        return profiles.normalize(p)

    def test(self):
        if not self.cfg_path: return
        p = self.build(); set_role(self.msg, CAUTION); self.msg.setText("Looking at both windows (read-only)\u2026")
        self.b_test.setEnabled(False)
        self._w = Worker(lambda: read_only_check(self.cfg_path, self.home, p), self); self._w.done.connect(self.tested); self._w.start()

    def tested(self, d, err):
        self.b_test.setEnabled(True); set_role(self.msg, CRITICAL)
        if d is None:
            self.msg.setText("Couldn't check: " + err); return
        self.msg.setText(""); self.result.set_names(d["names"]); self.result.show_data(d["rehearsal"]); self.result.show()

    def save(self):
        p = self.build(); errs = profiles.validate(p)
        if errs:
            set_role(self.msg, CRITICAL); self.msg.setText("Can't save yet: " + "; ".join(errs)); return
        profiles.save(self.home, p); self.saved.emit(p["id"]); self.accept()


# ------------------------------------------------------------------ Target check (before every Step / Live start)
class TargetCheck(Dlg):
    """Shows exactly which windows will get text before a Step or Live run: full titles, programs, other matching
    windows (you must choose when there are several), message boxes, the next text, the checks, and the stop key.
    The start button is enabled only when everything needed is confirmed. .pins holds the chosen windows."""
    def __init__(self, parent, cfg_path, home, profile, mode, max_rounds, stop_status, cfg):
        verb = {"live": "Start Live", "step": "Start Step run"}[mode]
        super().__init__(parent, f"Target check \u2014 {verb}", 980, 700)
        self.cfg_path, self.home, self.profile, self.mode, self.pins, self.hits = cfg_path, home, profile, mode, {}, {}
        self.overlay = Overlay()
        v = QVBoxLayout(self); v.setContentsMargins(24, 16, 24, 16); v.setSpacing(8)
        v.addWidget(lab("Check where the text will go", "h1", TEXT))
        v.addWidget(lab(("Step mode asks you before every paste and every Enter." if mode == "step" else
                         "Live mode copies, pastes and presses Enter by itself until it reaches the round limit or you press Stop.")
                        + " Nothing has been sent yet.", "small", MUTED, wrap=True))
        sc = QScrollArea(); sc.setWidgetResizable(True); host = QWidget(); hv = QVBoxLayout(host); hv.setContentsMargins(0, 0, 8, 0); hv.setSpacing(8)
        self.choosers = {}
        for r in ("a", "b"):
            row = QHBoxLayout(); l = lab(f"{profile[r]['name']} ({r.upper()}):", "small", MUTED); row.addWidget(l)
            cbx = QComboBox(); cbx.setAccessibleName(f"{SIDE[r]} window"); cbx.setMinimumWidth(int(160 * theme.SCALE[0])); cbx.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); cbx.setMinimumContentsLength(20); l.setBuddy(cbx); row.addWidget(cbx, 1)
            sb = GoldButton("Show on screen", False, 140, 32, tip="Outline this window on screen"); sb.clicked.connect(lambda _=False, rr=r: self.outline(rr)); row.addWidget(sb)
            hv.addLayout(row); self.choosers[r] = cbx; cbx.currentIndexChanged.connect(self.validate)
        self.view = RehearsalView({"a": profile["a"]["name"], "b": profile["b"]["name"]}); hv.addWidget(self.view)
        s = cfg["safety"]; pv = cfg.get("privacy", {}); keys = hotkeys.keys_from_cfg(cfg)
        ab, ba = profile["a_to_b"]["must_match"] or "any text", profile["b_to_a"]["must_match"] or "any text"
        summary = [f"Mode: {'Live (automatic)' if mode == 'live' else 'Step (you confirm each paste and Enter)'}  \u00b7  up to {max_rounds} round{'s' if max_rounds != 1 else ''}",
                   f"Checks: A\u2192B must match {ab!s}" + (f"  \u00b7  B\u2192A must match {ba!s}" if profile["direction"] == "two_way" else "")
                   + f"  \u00b7  at most {s['max_chars']:,} characters  \u00b7  never the same text twice"
                   + ("  \u00b7  secrets check on" if s.get("sensitive_guard", True) else "  \u00b7  secrets check OFF"),
                   ("Each text is saved in logs\\rounds (kept %s days)" % pv.get("keep_days", 30)) if pv.get("save_full_text", True) else "Texts are not saved to disk",
                   "Your clipboard is put back afterwards" if pv.get("restore_clipboard", True) else "Your clipboard is not restored",
                   (f"Stop key {hotkeys.label(keys['stop'])}: ready while running" if stop_status[0] else
                    f"\u26a0 Stop key {hotkeys.label(keys['stop'])} is NOT available ({stop_status[1]}). Use the Stop button on the run bar.")]
        if mode == "live" and s.get("pause_on_user_activity", True):
            summary.append("CPR waits while you are typing or using the mouse, and types only when you stop for 2 seconds")
        self.l_sum = lab("\n".join("\u2022 " + x for x in summary), "small", TEXT, wrap=True); hv.addWidget(self.l_sum)
        self.ack_untested = Toggle("This profile hasn't passed a Step test yet. I want to run Live anyway.")
        self.ack_stop = Toggle("I'll use the Stop button on the run bar to stop.")
        hv.addStretch(); sc.setWidget(host); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); v.addWidget(sc, 1)
        # pinned above the buttons: the "To start: ..." line and the switches it asks for, so they're never below the fold
        self.msg = lab("Looking at both windows (read-only)\u2026", "small", MUTED, wrap=True); v.addWidget(self.msg)
        for cb_ in (self.ack_untested, self.ack_stop):
            cb_.toggled.connect(self.validate); v.addWidget(cb_)
        self.ack_untested.setVisible(mode == "live" and not profiles.is_tested(profile)); self.ack_stop.setVisible(not stop_status[0])
        b = QHBoxLayout(); rb = GoldButton("Check &again", False, 130, 36); rb.clicked.connect(self.refresh); b.addWidget(rb); b.addStretch()
        cb = GoldButton("Cancel", False, 100, 36); cb.clicked.connect(self.reject); cb.setDefault(True); cb.setAutoDefault(True)
        self.ok = GoldButton(verb, True, 160, 36); self.ok.clicked.connect(self.go); self.ok.setAutoDefault(False)
        b.addWidget(cb); b.addWidget(self.ok); v.addLayout(b); self.ok.setEnabled(False); cb.setFocus()
        self.refresh()

    def refresh(self):
        self.ok.setEnabled(False); self.msg.setText("Looking at both windows (read-only)\u2026")
        self._w = Worker(lambda: read_only_check(self.cfg_path, self.home, self.profile), self); self._w.done.connect(self.loaded); self._w.start()

    def loaded(self, d, err):
        if d is None:
            self.msg.setText("Couldn't check the windows: " + err); return
        self.hits = d["hits"]; self.view.show_data(d["rehearsal"])
        for r, cbx in self.choosers.items():
            cbx.blockSignals(True); cbx.clear(); hs = self.hits.get(r, [])
            if len(hs) > 1:
                cbx.addItem(f"\u2014 choose one of {len(hs)} matching windows \u2014", None)
            for h in hs:
                cbx.addItem(f"\u201c{h['title']}\u201d  \u00b7  {os.path.basename(h['exe']) or '?'}", h)
            if not hs: cbx.addItem("(no matching window is open)", None)
            cbx.setCurrentIndex(0); cbx.blockSignals(False)
        self.validate()

    def validate(self):
        probs = []
        for r, cbx in self.choosers.items():
            if cbx.currentData() is None:
                probs.append(f"choose the {SIDE[r].lower()}" if len(self.hits.get(r, [])) > 1 else f"{SIDE[r]} isn't open")
        a, b = self.choosers["a"].currentData(), self.choosers["b"].currentData()
        if a and b and a["hwnd"] == b["hwnd"]:
            probs.append("source and target are the same window")
        if not self.ack_untested.isHidden() and not self.ack_untested.isChecked(): probs.append("turn on the untested-profile switch")
        if not self.ack_stop.isHidden() and not self.ack_stop.isChecked(): probs.append("turn on the Stop button switch")
        self.ok.setEnabled(not probs)
        set_role(self.msg, (CAUTION if probs else SUCCESS))
        self.msg.setText(("To start: " + "; ".join(probs) + ".") if probs else "Ready. Nothing is sent until you press the start button.")

    def outline(self, r):
        h = self.choosers[r].currentData()
        rect = detect.window_rect(h["hwnd"]) if h else None
        if rect: self.overlay.show_rect(rect, 2500)

    def go(self):
        self.pins = {r: dict(hwnd=c_.currentData()["hwnd"], title=c_.currentData()["title"], exe=c_.currentData()["exe"]) for r, c_ in self.choosers.items()}
        self.accept()

    def done(self, r):
        self.overlay.hide(); super().done(r)


# ------------------------------------------------------------------ first-run guide
def suggest(hwnd):
    """Read one window (read-only) and suggest message box / copy mode / finished detection. -> (endpoint dict, plain notes)."""
    items = uia.snapshot(hwnd, 0)
    if len(items) < 20:
        import time; time.sleep(2.5); items = uia.snapshot(hwnd, 0)
    cands = uia.probe(items); notes, ep = [], {"composer": {"edit_name": ""}, "copy": {}, "busy": {"method": "text_stable", "stop_button_regex": profiles.STOP_RE}}
    boxes = [c_ for c_ in cands if c_["role"] == "message box"]
    if boxes:
        nm = boxes[-1]["name"]; ep["composer"]["edit_name"] = nm if nm and len(nm) < 60 else ""
        notes.append("\u2713 Found a message box" + (f" called \u201c{nm[:40]}\u201d" if ep["composer"]["edit_name"] else ""))
    else:
        notes.append("\u2717 No message box found yet \u2014 open a conversation in this window, then check again")
    copies = [c_["name"] for c_ in cands if c_["role"] == "copy button" and c_["name"]]
    if copies:
        name = max(set(copies), key=copies.count); ep["copy"] = {"mode": "last_button", "button": name}
        notes.append(f"\u2713 Replies have a \u201c{name[:30]}\u201d button \u2014 CPR will use the last one")
    else:
        ep["copy"] = {"mode": "last_text"}; notes.append("\u2713 No Copy buttons \u2014 CPR will read the last message text directly")
    notes.append("\u2713 Finished = the text stops changing for a few checks (works with most apps)")
    return ep, notes


class FirstRunGuide(Dlg):
    """Five short steps: what CPR does, pick the source, pick the target, look at both, save + Dry-run."""
    def __init__(self, parent, home, stop_status, cfg_path):
        super().__init__(parent, f"Welcome to {APP_NAME}", 900, 640); self.home, self.cfg_path, self.made, self.win = home, cfg_path, None, {}
        self.eps = {"a": {}, "b": {}}
        v = QVBoxLayout(self); v.setContentsMargins(24, 16, 24, 16); v.setSpacing(8)
        self.l_step = lab("", "small", MUTED); v.addWidget(self.l_step)
        self.stack = QStackedWidget(); v.addWidget(self.stack, 1)
        # 1 welcome
        w = QWidget(); wv = QVBoxLayout(w); wv.setSpacing(8)
        hd = QHBoxLayout(); hd.setSpacing(16); hd.addWidget(theme.LogoMark(56), 0, Qt.AlignVCenter)  # themed logo, swaps live
        hd.addWidget(lab(f"{APP_NAME} copies the finished text from one window and pastes it into another", "h1", TEXT, wrap=True), 1); wv.addLayout(hd)
        wv.addWidget(lab("\u2022 You choose two windows: a Source (A) and a Target (B). Two-way profiles also send the reply back.\n"
                         "\u2022 It waits until the app has finished, takes the text, pastes it into the other window's message box and presses Enter.\n"
                         "\u2022 It never sends anything in Dry-run. In Step mode you confirm every paste and every Enter. Live runs by itself.\n"
                         "\u2022 It refuses to paste over text you are typing, never sends the same text twice in a row, and stops when unsure.\n"
                         "\u2022 It doesn't read your screen for anything except these two windows, and nothing leaves your PC.", "body", TEXT, wrap=True))
        keys = hotkeys.keys_from_cfg(json.load(open(cfg_path, encoding="utf-8"))) if cfg_path and os.path.exists(cfg_path) else {"stop": "F9"}
        wv.addWidget(lab((f"\u2713 Stop key {hotkeys.label(keys['stop'])} is available. It works only while a run is active, in any app."
                          if stop_status[0] else f"\u26a0 Stop key {hotkeys.label(keys['stop'])} isn't available ({stop_status[1]}). "
                          "You can change it in Settings; the floating run bar always has a Stop button."), "body", SUCCESS if stop_status[0] else CAUTION, wrap=True))
        wv.addStretch(); self.stack.addWidget(w)
        # 2/3 pick windows
        self.tables = {}
        for r in ("a", "b"):
            w = QWidget(); wv = QVBoxLayout(w); wv.setSpacing(8)
            wv.addWidget(lab(("Which window has the text you want to send? (Source, A)" if r == "a" else "Which window should receive it? (Target, B)"), "h1", TEXT, wrap=True))
            wv.addWidget(lab("Open the app and the conversation first, then choose it here. Use Refresh if it isn't listed.", "small", MUTED, wrap=True))
            t = WindowTable(); wv.addWidget(t, 1); self.tables[r] = t; t.chosen.connect(lambda _w, rr=r: self.next())
            self.stack.addWidget(w)
        # 4 look
        w = QWidget(); wv = QVBoxLayout(w); wv.setSpacing(8)
        wv.addWidget(lab("Here's what CPR found (it only read the windows)", "h1", TEXT, wrap=True))
        dr = QHBoxLayout(); dr.addWidget(lab("Direction", "body", MUTED))
        self.d2, self.d1 = SegButton("Two-way  A \u21c4 B", 160), SegButton("One-way  A \u2192 B", 160)
        for b in (self.d2, self.d1): b.group = "dir"; dr.addWidget(b)
        self.d2.setChecked(True); self.d2.clicked.connect(lambda: (self.d2.setChecked(True), self.d1.setChecked(False))); self.d1.clicked.connect(lambda: (self.d1.setChecked(True), self.d2.setChecked(False)))
        dr.addStretch(); wv.addLayout(dr)
        self.l_found = lab("", "body", TEXT, wrap=True); wv.addWidget(self.l_found)
        rb = GoldButton("Check &again", False, 130, 34); rb.clicked.connect(self.look); wv.addWidget(rb, 0, Qt.AlignLeft); wv.addStretch(); self.stack.addWidget(w)
        # 5 save
        w = QWidget(); wv = QVBoxLayout(w); wv.setSpacing(8)
        wv.addWidget(lab("Name this relay and save it", "h1", TEXT))
        self.e_name = edit_line("My relay", "Profile name", "Profile name"); wv.addWidget(self.e_name)
        wv.addWidget(lab("Next, CPR runs a Dry-run: it watches both windows and shows the text it would send, without sending anything. "
                         "When that looks right, switch to Step mode and confirm one round. After a good Step round the profile is marked Tested.", "body", TEXT, wrap=True))
        self.l_err = lab("", "small", CRITICAL, wrap=True); wv.addWidget(self.l_err); wv.addStretch(); self.stack.addWidget(w)
        b = QHBoxLayout(); self.b_skip = GoldButton("Skip for now", False, 130, 36); self.b_skip.clicked.connect(self.reject); b.addWidget(self.b_skip); b.addStretch()
        self.b_back = GoldButton("Back", False, 90, 36); self.b_next = GoldButton("Next", True, 140, 36); self.b_next.setDefault(True)
        self.b_back.clicked.connect(self.back); self.b_next.clicked.connect(self.next); b.addWidget(self.b_back); b.addWidget(self.b_next); v.addLayout(b)
        self.show_step(0); self.b_next.setFocus()

    def show_step(self, i):
        self.stack.setCurrentIndex(i); n = self.stack.count()
        self.l_step.setText(f"Step {i + 1} of {n}"); self.b_back.setEnabled(i > 0)
        self.b_next.setText({0: "Start", n - 1: "Save and run a Dry-run"}.get(i, "Next"))
        if i in (1, 2): self.tables["a" if i == 1 else "b"].tbl.setFocus()
        if i == 3: self.look()

    def back(self): self.show_step(max(0, self.stack.currentIndex() - 1))

    def next(self):
        i = self.stack.currentIndex()
        if i in (1, 2):
            r = "a" if i == 1 else "b"; w = self.tables[r].current()
            if not w: return
            if r == "b" and self.win.get("a") and self.win["a"]["hwnd"] == w["hwnd"]:
                self.l_step.setText("Choose a different window than the source."); return
            self.win[r] = w
        if i == self.stack.count() - 1:
            return self.save()
        self.show_step(i + 1)

    def look(self):
        self.l_found.setText("Reading both windows\u2026 (a few seconds; nothing is clicked)")
        wins = dict(self.win)
        def work():
            return {r: suggest(wins[r]["hwnd"]) for r in ("a", "b") if r in wins}
        self._w = Worker(work, self); self._w.done.connect(self.looked); self._w.start()

    def looked(self, d, err):
        if d is None:
            self.l_found.setText("Couldn't read the windows: " + err); return
        out = []
        for r in ("a", "b"):
            if r not in d: continue
            ep, notes = d[r]; self.eps[r] = ep
            out.append(f"<b>{SIDE[r]}</b> \u2014 \u201c{self.win[r]['title'][:60]}\u201d<br>" + "<br>".join(notes))
        self.l_found.setText("<br><br>".join(out))

    def save(self):
        name = self.e_name.text().strip() or "My relay"
        def ep_for(r):
            w = self.win[r]; base = os.path.splitext(os.path.basename(w["exe"]))[0] or ("Source" if r == "a" else "Target")
            return profiles.merge({"name": base[:1].upper() + base[1:], "subtitle": w["title"][:50],
                                   "window": {"title_regex": [title_regex_for(w["title"], w["exe"])], "require_exe_contains": os.path.basename(w["exe"])}},
                                  self.eps.get(r, {}))
        pid = profiles.LOCAL_ID if not os.path.exists(profiles.path_for(self.home, profiles.LOCAL_ID)) else profiles.unique_id(self.home, profiles.slug(name))
        p = profiles.normalize({"id": pid, "name": name, "direction": "two_way" if self.d2.isChecked() else "one_way",
                                "description": "Made with the setup guide.", "a": ep_for("a"), "b": ep_for("b")})
        errs = profiles.validate(p)
        if errs:
            self.l_err.setText("; ".join(errs)); return
        profiles.save(self.home, p); self.made = pid; self.accept()


# ------------------------------------------------------------------ About / help
class AboutDialog(Dlg):
    def __init__(self, parent, home, key_status):
        super().__init__(parent, f"About {APP_NAME}", 700, 600)
        v = QVBoxLayout(self); v.setContentsMargins(24, 16, 24, 16); v.setSpacing(8)
        hd = QHBoxLayout(); hd.setSpacing(16); hd.addWidget(theme.LogoMark(64), 0, Qt.AlignTop)     # themed logo, swaps live
        tv = QVBoxLayout(); tv.setSpacing(4); tv.addWidget(lab(APP_TITLE, "h1", TEXT))
        tv.addWidget(lab(f"Version {__version__}  \u00b7  Copyright \u00a9 2026 Chris Monoxide. All rights reserved.", "small", MUTED))
        hd.addLayout(tv, 1); v.addLayout(hd)
        v.addWidget(lab(f"{APP_LONG} watches two windows and relays the finished text between them. Everything stays on this PC.", "body", TEXT, wrap=True))
        v.addWidget(lab("Keyboard", "h2", TEXT))
        rows = [("F1", "this window"), ("Ctrl+Tab / Ctrl+1\u20133", "switch tabs"), ("Alt + underlined letter", "press that button"),
                ("Ctrl+Enter", "Start (opens the Target check for Step and Live)"), ("Esc", "close a dialog / cancel")]
        rows += [(hotkeys.label(st.get("spec", "")) or "-", f"{name} key: " + ("ready" if st.get("ok") else st.get("error", "off")))
                 for name, st in key_status.items() if not name.startswith("_")]
        g = QGridLayout(); g.setColumnStretch(1, 1)
        for i, (k, t) in enumerate(rows):
            g.addWidget(lab(k, "mono", TEXT), i, 0); g.addWidget(lab(t, "small", TEXT), i, 1)
        v.addLayout(g)
        v.addWidget(lab("Files", "h2", TEXT))
        v.addWidget(lab(f"Data folder: {home}\nProfiles: {os.path.join(home, 'profiles')}\nLogs and saved texts: {os.path.join(home, 'logs')}", "mono", TEXT, wrap=True))
        docs = os.path.join(home, "docs")
        v.addWidget(lab("Guides: README.md and docs\\USER_GUIDE.md, docs\\TROUBLESHOOTING.md" + ("" if os.path.isdir(docs) else " (in the project repository)"), "small", MUTED, wrap=True))
        v.addStretch()
        b = QHBoxLayout(); b.addStretch()
        if os.path.isdir(docs):
            ob = GoldButton("Open guides folder", False, 170, 36); ob.clicked.connect(lambda: os.startfile(docs)); b.addWidget(ob)
        cl = GoldButton("Close", True, 100, 36); cl.clicked.connect(self.accept); cl.setDefault(True); b.addWidget(cl); v.addLayout(b)

