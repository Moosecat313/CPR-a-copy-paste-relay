"""Run bar: a small always-on-top window shown while a run is active. It never takes keyboard focus from the
window CPR is typing into (clicks work, focus stays put). Shows the mode, round and current action, and has
Pause and Stop. In Step mode it shows exactly what would happen next (target window title + text preview)
with Confirm / Skip / Stop. Before an auto-started Live run it shows a countdown with Cancel."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from theme import (BORDER, DANGER, GOLD, GOLD_HI, MUTED, RED, TEXT, GoldButton, announce, c, font, lab, rounded)
import hotkeys

BADGE = {"live": ("\u25cf LIVE", RED), "step": ("\u270b STEP", GOLD_HI), "dry-run": ("\u25cb DRY-RUN", MUTED)}


class Badge(QLabel):
    def __init__(self):
        super().__init__(); self.setFont(font("Segoe UI Semibold", 9.5, True)); self.set_mode("dry-run")
        self.setAlignment(Qt.AlignCenter); self.setFixedHeight(26); self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def set_mode(self, m):
        t, col = BADGE.get(m, BADGE["dry-run"])
        self.setText(t); self.setAccessibleName(f"Mode: {m}")
        rgb = f"{col.red()},{col.green()},{col.blue()}"
        self.setStyleSheet(f"color:{col.name()};background:rgba({rgb},36);border:1px solid rgba({rgb},170);border-radius:10px;padding:2px 10px;")


class RunHud(QWidget):
    confirm = Signal()
    skip = Signal()
    stop = Signal()
    pause = Signal()
    show_main = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("CPR run bar"); self.setAccessibleName("CPR run bar"); self._drag, self._placed = None, False
        v = QVBoxLayout(self); v.setContentsMargins(14, 10, 14, 10); v.setSpacing(6)
        top = QHBoxLayout(); top.setSpacing(10)
        self.badge = Badge(); top.addWidget(self.badge)
        self.l_round = lab("", "small", GOLD); top.addWidget(self.l_round)
        self.l_action = lab("", "body", TEXT); self.l_action.setMinimumWidth(180); top.addWidget(self.l_action, 1)
        self.b_pause = GoldButton("\u275a\u275a  Pause", False, 96, 32); self.b_stop = GoldButton("\u25a0  Stop", False, 92, 32, kind="danger")
        self.b_show = GoldButton("Details", False, 80, 32); self.b_close = GoldButton("\u2715", False, 34, 32, tip="Hide the run bar")
        self.b_close.setAccessibleName("Hide the run bar")
        for b in (self.b_pause, self.b_stop, self.b_show, self.b_close):
            b.setFocusPolicy(Qt.NoFocus); top.addWidget(b)       # the bar never takes focus; keys stay with your window
        v.addLayout(top)
        self.prompt = QWidget(); pv = QVBoxLayout(self.prompt); pv.setContentsMargins(0, 4, 0, 0); pv.setSpacing(4)
        self.l_what = lab("", "h2", GOLD_HI, wrap=True); pv.addWidget(self.l_what)
        self.l_title = lab("", "small", TEXT, wrap=True); pv.addWidget(self.l_title)
        self.l_preview = lab("", "mono", TEXT, wrap=True); self.l_preview.setMinimumHeight(64); self.l_preview.setMaximumHeight(120)
        self.l_preview.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.l_preview.setAttribute(Qt.WA_TranslucentBackground, False); self.l_preview.setStyleSheet("color:#E1D7C3;background:#061538;border:1px solid #3A5F92;border-radius:6px;padding:6px;")
        pv.addWidget(self.l_preview)
        pr = QHBoxLayout(); self.l_keys = lab("", "small", MUTED); pr.addWidget(self.l_keys); pr.addStretch()
        self.b_skip = GoldButton("Skip", False, 80, 34, tip="Don't paste this text; wait for the next one")
        self.b_confirm = GoldButton("\u2713  Paste", True, 120, 34)
        for b in (self.b_skip, self.b_confirm):
            b.setFocusPolicy(Qt.NoFocus); pr.addWidget(b)
        pv.addLayout(pr); v.addWidget(self.prompt); self.prompt.hide()
        self.b_confirm.clicked.connect(self.confirm.emit); self.b_skip.clicked.connect(self.skip.emit)
        self.b_stop.clicked.connect(self.stop.emit); self.b_pause.clicked.connect(self.pause.emit)
        self.b_show.clicked.connect(self.show_main.emit); self.b_close.clicked.connect(self.hide)
        self.setFixedWidth(680); self._mode, self._key = "dry-run", None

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
        self.l_action.setText(title); self.l_action.setStyleSheet(f"color:{(GOLD_HI if ok else RED).name()};background:transparent;")
        self.adjustSize(); self.show(); self.raise_(); announce(self.l_action, title)

    def running(self):
        self.l_action.setStyleSheet(f"color:{TEXT.name()};background:transparent;"); self.b_stop.setText("\u25a0  Stop")
        self.place(); self.show()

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
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = rounded(r, 12)
        p.fillPath(path, QColor(4, 18, 48, 245))
        if self._mode == "live":
            p.fillPath(path, c(DANGER, 28))
        col = RED if self._mode == "live" else GOLD if self._mode == "step" else BORDER
        p.setPen(QPen(col, 2)); p.drawPath(path)

