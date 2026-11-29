"""Run bar: a small always-on-top window shown while a run is active. It never takes keyboard focus from the
window CPR is typing into (clicks work, focus stays put). Shows the mode, round and current action, and has
Pause and Stop. In Step mode it shows exactly what would happen next (target window title + text preview)
with Confirm / Skip / Stop. Before an auto-started Live run it shows a countdown with Cancel."""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget
import theme
from theme import (CAUTION, MUTED, RB, STATE, STATUS_BG, TEXT, GoldButton, announce, draw_glyph, lab, motion_ms, preview_label, qc,
                   rounded, set_role, type_font)
import hotkeys

# mode -> (status role in the main window, icon, word). The run bar draws the same badge in gold on navy.
BADGE = {"live": ("caution", "dot", "Live"), "step": ("info", "step", "Step"), "dry-run": ("neutral", "eye", "Dry-run")}


class Badge(QWidget):
    """Mode badge: icon + word, never colour alone. brand=True draws it in the run bar colours."""
    def __init__(self, brand=False):
        super().__init__(); self.brand, self.mode = brand, "dry-run"; self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed); self.set_mode("dry-run")

    def set_mode(self, m):
        self.mode = m if m in BADGE else "dry-run"; self.setAccessibleName(f"Mode: {BADGE[self.mode][2]}"); self.updateGeometry(); self.update()

    def text(self): return BADGE[self.mode][2]

    def _font(self):
        f = type_font("caption"); f.setWeight(QFont.DemiBold); return f

    def sizeHint(self):
        fm = QFontMetrics(self._font()); return QSize(fm.horizontalAdvance(self.text()) + int(40 * theme.SCALE[0]), int(24 * theme.SCALE[0]))

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); role, ic, word = BADGE[self.mode]
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1); hc = STATE["mode"] == "hc"
        if self.brand and not hc:
            if self.mode == "live": bg, fg, st = qc(RB["goldHi"]), qc(RB["onGold"]), None
            elif self.mode == "step": bg, fg, st = qc(RB["card"]), qc(RB["goldHi"]), qc(RB["goldHi"])
            else: bg, fg, st = qc(RB["card"]), qc(RB["text2"]), qc(RB["border"])
        else:
            bg, fg, st = qc(STATUS_BG[role]), qc(role), (qc(role) if hc else qc(role, 110))
        p.setBrush(bg); p.setPen(QPen(st, 1) if st is not None else Qt.NoPen); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        f = self._font(); fm = QFontMetrics(f); isz = int(12 * theme.SCALE[0]); tw = fm.horizontalAdvance(word); x = (self.width() - tw - isz - 6) / 2
        draw_glyph(p, QRectF(x, 0, isz, self.height()), ic, fg, 11)
        p.setPen(fg); p.setFont(f); p.drawText(QRectF(x + isz + 6, 0, tw + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft, word)


class RunHud(QWidget):
    confirm = Signal()
    skip = Signal()
    stop = Signal()
    pause = Signal()
    show_main = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("CPR run bar"); self.setAccessibleName("CPR run bar"); self.setObjectName("cprRunBar"); self._drag, self._placed = None, False
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(8)
        self.logo = theme.LogoMark(28, brand=True, clickable=True, tip="Show the CPR window")      # gold on navy (one colour in high contrast)
        self.logo.setAccessibleName("Show the CPR window"); self.logo.clicked.connect(self.show_main.emit); top.addWidget(self.logo, 0, Qt.AlignVCenter)
        self.badge = Badge(brand=True); top.addWidget(self.badge)
        self.l_round = lab("", "small", MUTED); top.addWidget(self.l_round)
        self.l_action = lab("", "body", TEXT); self.l_action.setMinimumWidth(160); top.addWidget(self.l_action, 1)
        self.b_pause = GoldButton("\u275a\u275a  Pause", False, 96, 36, brand=True)
        self.b_stop = GoldButton("\u25a0  Stop", False, 128, 44, kind="danger", brand=True)       # the largest target on the bar, in every theme
        self.b_show = GoldButton("Details", False, 80, 36, brand=True); self.b_close = GoldButton("\u2715", False, 36, 36, tip="Hide the run bar", brand=True)
        self.b_close.setAccessibleName("Hide the run bar")
        for b in (self.b_pause, self.b_stop, self.b_show, self.b_close):
            b.setFocusPolicy(Qt.NoFocus); top.addWidget(b)       # the bar never takes focus; keys stay with your window
        v.addLayout(top)
        self.prompt = QWidget(); pv = QVBoxLayout(self.prompt); pv.setContentsMargins(0, 4, 0, 0); pv.setSpacing(4)
        self.l_what = lab("", "h2", CAUTION, wrap=True); pv.addWidget(self.l_what)
        self.l_title = lab("", "mono", TEXT, wrap=True); pv.addWidget(self.l_title)
        self.l_preview = preview_label(""); self.l_preview.setMinimumHeight(64); self.l_preview.setMaximumHeight(120)
        pv.addWidget(self.l_preview)
        pr = QHBoxLayout(); self.l_keys = lab("", "small", MUTED); pr.addWidget(self.l_keys); pr.addStretch()
        self.b_skip = GoldButton("Skip", False, 80, 36, tip="Don't paste this text; wait for the next one", brand=True)
        self.b_confirm = GoldButton("\u2713  Paste", True, 120, 36, brand=True)
        for b in (self.b_skip, self.b_confirm):
            b.setFocusPolicy(Qt.NoFocus); pr.addWidget(b)
        pv.addLayout(pr); v.addWidget(self.prompt); self.prompt.hide()
        self.b_confirm.clicked.connect(self.confirm.emit); self.b_skip.clicked.connect(self.skip.emit)
        self.b_stop.clicked.connect(self.stop.emit); self.b_pause.clicked.connect(self.pause.emit)
        self.b_show.clicked.connect(self.show_main.emit); self.b_close.clicked.connect(self.hide)
        self.setFixedWidth(int(700 * min(theme.SCALE[0], 1.3))); self._mode, self._key = "dry-run", None
        self._fade = QPropertyAnimation(self, b"windowOpacity", self); self._fade.setEasingCurve(QEasingCurve(QEasingCurve.OutCubic))

    # ---- state
    def set_run(self, mode, round_text, action, paused=False, running=True):
        self._mode = mode; self.badge.set_mode(mode); self.l_round.setText(round_text)
        fm = self.l_action.fontMetrics(); self.l_action.setText(fm.elidedText(action, Qt.ElideRight, max(self.l_action.width(), 180))); self.l_action.setToolTip(action)
        self.b_pause.setText("\u25b6  Resume" if paused else "\u275a\u275a  Pause")
        self.b_pause.setVisible(running); self.b_stop.setVisible(running); self.b_close.setVisible(not running)

    def set_prompt(self, info, confirm_key=""):
        """info = Relay.awaiting dict, or None to hide the prompt."""
        if not info:
            if self.prompt.isVisible():
                self.prompt.hide(); self.adjustSize()
            self._key = None; return
        key = (info.get("action"), info.get("title"), info.get("chars"))
        if key == self._key:
            return
        self._key = key
        paste = info.get("action") == "paste"
        self.l_what.setText(("Paste %s characters into %s?" % (f"{info.get('chars', 0):,}", info.get("dest", "the target"))) if paste
                            else f"Press Enter (send) in {info.get('dest', 'the target')}?")
        self.l_title.setText("Window: \u201c%s\u201d   \u00b7   message box: %s" % (info.get("title", "?"), info.get("composer") or "(found)"))
        self.l_preview.setText(info.get("preview") or "(no preview)"); self.l_preview.setVisible(bool(info.get("preview")))
        self.b_confirm.setText("\u2713  Paste" if paste else "\u2713  Send"); self.b_skip.setVisible(paste)
        self.l_keys.setText(f"{hotkeys.label(confirm_key)} = confirm" if confirm_key else "Use the buttons to confirm")
        self.prompt.show(); self.adjustSize(); self.show(); self.raise_()
        announce(self.l_what, self.l_what.text())

    def countdown(self, secs):
        self.badge.set_mode("live"); self.l_round.setText("")
        self.l_action.setText(f"Live starts in {secs} s \u2014 nothing is sent before then")
        self.b_pause.hide(); self.b_stop.setText("\u2715  Cancel"); self.b_stop.show(); self.b_close.hide(); self.prompt.hide()
        self.adjustSize(); self.place(); self.show(); self.raise_()

    def stopped(self, title, ok=False):
        self.prompt.hide(); self.b_pause.hide(); self.b_stop.hide(); self.b_close.show(); self.b_stop.setText("\u25a0  Stop")
        self.l_action.setText(title); set_role(self.l_action, "caution" if ok else "critical")
        self.adjustSize(); self.show(); self.raise_(); announce(self.l_action, title)

    def running(self):
        set_role(self.l_action, TEXT); self.b_stop.setText("\u25a0  Stop")
        self.place(); self.show()

    def showEvent(self, e):
        """Fade in (167 ms, decelerate) unless animations are off in Windows or in Settings."""
        super().showEvent(e); ms = motion_ms("normal")
        if ms:
            self._fade.stop(); self._fade.setDuration(ms); self._fade.setStartValue(0.0); self._fade.setEndValue(1.0); self._fade.start()
        else:
            self.setWindowOpacity(1.0)

    def place(self):
        if self._placed:
            return
        g = QGuiApplication.primaryScreen().availableGeometry(); self.adjustSize()
        self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 12); self._placed = True

    # ---- drag to move
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton: self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None: self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e): self._drag = None

    def paintEvent(self, _):
        """Navy glass with a gold edge (Live: bright gold, Step: gold, otherwise blue-grey); system colours in high contrast."""
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = rounded(r, 8)
        p.fillPath(path, qc(RB["bg"], int(RB.get("bgAlpha", 245))))
        if STATE["mode"] != "hc":
            p.save(); p.setClipPath(path); g = qc(RB["glass"], int(RB["glassAlpha"])); p.fillRect(QRectF(r.x(), r.y(), r.width(), 28), g); p.restore()   # glass band
        col = RB["goldHi"] if self._mode == "live" else RB["gold"] if self._mode == "step" else RB["border"]
        p.setPen(QPen(qc(col), 2)); p.drawPath(path)

