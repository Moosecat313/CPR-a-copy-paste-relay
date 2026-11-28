"""CopyPasteRelay GUI (PySide6) - dark navy / gold theme.
Colours/fonts: bg (0,11,33), panel (4,18,48), card (8,24,58), gold (201,162,89),
gold-hi (230,200,130), text (225,215,195), muted (140,148,165), border (40,70,110); Segoe UI / Georgia / Cascadia Mono."""
import ctypes, html, json, logging, os, re, subprocess, sys, threading, time
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal, QObject
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QFrame, QHeaderView, QTableWidget, QTableWidgetItem, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout,
                               QWidget, QGridLayout, QCheckBox)
import detect, profiles, uia
import relay as R

BG, PANEL, CARD = QColor(0, 11, 33), QColor(4, 18, 48), QColor(8, 24, 58)
GOLD, GOLD_HI, GOLD_LO = QColor(201, 162, 89), QColor(230, 200, 130), QColor(150, 116, 60)
TEXT, MUTED, BORDER = QColor(225, 215, 195), QColor(140, 148, 165), QColor(40, 70, 110)
GREEN, RED, BLUE_A, BLUE_B = QColor(120, 220, 140), QColor(232, 110, 100), QColor(70, 130, 200), QColor(120, 185, 245)
INK = QColor(20, 16, 8)


def c(color, a=255):
    q = QColor(color); q.setAlpha(a); return q


def font(family="Segoe UI", pt=9.5, bold=False):
    f = QFont(family, 1); f.setPointSizeF(pt); f.setBold(bold); return f


def res(*parts):
    base = getattr(sys, "_MEIPASS", R.HERE)
    return os.path.join(base, *parts)


def rounded(rect, r):
    p = QPainterPath(); p.addRoundedRect(QRectF(rect), r, r); return p


# ------------------------------------------------------------------ themed widgets
class Card(QFrame):
    """Rounded navy card with a faint glass band along the top."""
    def __init__(self, fill=CARD, radius=14, border=BORDER, glass=True):
        super().__init__(); self.fill, self.radius, self.border, self.glass = fill, radius, border, glass

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius)
        p.fillPath(path, self.fill)
        if self.glass:
            p.setClipPath(path)
            g = QLinearGradient(0, 0, 0, 70); g.setColorAt(0, QColor(255, 255, 255, 16)); g.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(0, 0, self.width(), 70), g); p.setClipping(False)
        p.setPen(QPen(self.border, 1)); p.drawPath(path)


class GoldButton(QPushButton):
    """Gold button: gold gradient (filled) or gold outline, hover/press, glass sheen."""
    def __init__(self, text, filled=False, w=None, h=36):
        super().__init__(text); self.filled, self._hover = filled, False
        self.setCursor(Qt.PointingHandCursor); self.setFixedHeight(h); self.setFont(font("Segoe UI Semibold", 10, True))
        if w: self.setFixedWidth(w)
        self.setFocusPolicy(Qt.NoFocus)

    def enterEvent(self, e): self._hover = True; self.update()
    def leaveEvent(self, e): self._hover = False; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1.5, self.height() - 1.5); path = rounded(r, 6)
        en, down, hov = self.isEnabled(), self.isDown(), self._hover
        if self.filled:
            top = QColor(70, 62, 44) if not en else GOLD if down else GOLD_HI if hov else QColor(214, 178, 108)
            bot = QColor(58, 52, 38) if not en else QColor(170, 134, 70) if down else GOLD
            g = QLinearGradient(0, 0, 0, self.height()); g.setColorAt(0, top); g.setColorAt(1, bot); p.fillPath(path, g)
            fg = INK if en else QColor(120, 110, 90)
        else:
            fill = CARD if not en else c(GOLD, 40) if down else c(GOLD, 26) if hov else CARD
            p.fillPath(path, QColor(6, 20, 52)); p.fillPath(path, fill)
            border = c(GOLD, 60) if not en else GOLD_HI if hov else c(GOLD, 170)
            p.setPen(QPen(border, 1)); p.drawPath(path)
            fg = GOLD_HI if en else c(GOLD_HI, 90)
        if en:  # glass sheen
            p.setClipPath(path)
            a = (22 if down else 75 if hov else 55) if self.filled else (8 if down else 30 if hov else 20)
            g = QLinearGradient(0, 0, 0, r.height() * 0.45); g.setColorAt(0, QColor(255, 255, 255, a)); g.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(r.x(), r.y(), r.width(), r.height() * 0.45), g)
            p.setPen(QPen(QColor(255, 255, 255, 15 if down else 40 if self.filled else 26), 1))
            p.drawLine(QPointF(r.x() + 6, r.y() + 1), QPointF(r.right() - 6, r.y() + 1)); p.setClipping(False)
        p.setPen(fg); p.setFont(self.font()); p.drawText(self.rect(), Qt.AlignCenter, self.text())


class SegButton(GoldButton):
    """Checkable outline button used as a segmented selector (gold fill when selected)."""
    def __init__(self, text, w=110):
        super().__init__(text, False, w, 32); self.setCheckable(True)

    def paintEvent(self, ev):
        if not self.isChecked():
            return super().paintEvent(ev)
        self.filled = True; super().paintEvent(ev); self.filled = False


class Toggle(QCheckBox):
    def __init__(self, text=""):
        super().__init__(text); self.setCursor(Qt.PointingHandCursor); self.setFont(font("Segoe UI", 9.5)); self.setFixedHeight(26)

    def sizeHint(self):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QFontMetrics
        return QSize(48 + QFontMetrics(self.font()).horizontalAdvance(self.text()), 26)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pill = QRectF(1, (self.height() - 18) / 2, 34, 18); on = self.isChecked()
        p.setBrush(GOLD if on else QColor(6, 20, 52)); p.setPen(QPen(GOLD if on else BORDER, 1)); p.drawRoundedRect(pill, 9, 9)
        kx = pill.right() - 16 if on else pill.x() + 2
        p.setBrush(QColor(20, 16, 8) if on else QColor(150, 160, 180)); p.setPen(Qt.NoPen); p.drawEllipse(QRectF(kx, pill.y() + 2, 14, 14))
        p.setPen(TEXT); p.setFont(self.font()); p.drawText(QRectF(44, 0, self.width() - 44, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class Meter(QWidget):
    """Meter bar: inset glass track + gradient fill + sheen."""
    def __init__(self, a=BLUE_A, b=BLUE_B):
        super().__init__(); self.a, self.b, self.value = a, b, 0.0; self.setFixedHeight(12)

    def set_value(self, v):
        v = max(0.0, min(100.0, v))
        if abs(v - self.value) > 0.05: self.value = v; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width() - 1, self.height() - 1); rad = r.height() / 2
        p.setBrush(QColor(2, 12, 29)); p.setPen(QPen(QColor(52, 82, 124, 70), 1)); p.drawRoundedRect(r, rad, rad)
        w = (self.width() - 1) * self.value / 100
        if w >= 2:
            fr = QRectF(0, 0, max(w, r.height()), r.height()); path = rounded(fr, rad)
            g = QLinearGradient(0, 0, self.width(), 0); g.setColorAt(0, self.a); g.setColorAt(1, self.b); p.fillPath(path, g)
            p.setClipPath(path); s = QLinearGradient(0, 0, 0, r.height() / 2 + 2); s.setColorAt(0, QColor(255, 255, 255, 70)); s.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(0, 0, self.width(), r.height() / 2), s)


class Pill(QWidget):
    COLORS = {"done": GREEN, "busy": GOLD_HI, "unknown": MUTED, "not_found": RED, "idle": MUTED, "error": RED}
    LABELS = {"done": "DONE", "busy": "BUSY", "unknown": "UNKNOWN", "not_found": "NOT FOUND", "idle": "NOT WATCHING", "error": "ERROR"}

    def __init__(self):
        super().__init__(); self.state = "idle"; self.setFixedSize(132, 26)

    def set_state(self, s):
        if s != self.state: self.state = s; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); col = self.COLORS.get(self.state, MUTED)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setBrush(c(col, 30)); p.setPen(QPen(c(col, 140), 1)); p.drawRoundedRect(r, 13, 13)
        p.setBrush(col); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(15, self.height() / 2), 4.5, 4.5)
        p.setPen(col); p.setFont(font("Segoe UI Semibold", 8.5, True))
        p.drawText(QRectF(28, 0, self.width() - 32, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.LABELS.get(self.state, self.state.upper()))


class Steps(QWidget):
    """Loop progress: four numbered chips joined by a line; the active one glows gold."""
    def __init__(self):
        super().__init__(); self.active = -1; self.NAMES = ["A", "B"]; self.setFixedHeight(64)

    def set_names(self, names):
        self.NAMES = names; self.active = -1; self.update()

    def set_active(self, i):
        if i != self.active: self.active = i; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); n = len(self.NAMES); w = self.width() / n
        p.setPen(QPen(BORDER, 2))
        p.drawLine(QPointF(w / 2, 18), QPointF(self.width() - w / 2, 18))
        for i, name in enumerate(self.NAMES):
            cx = w * i + w / 2; on = i == self.active; done = self.active > i
            p.setPen(QPen(GOLD_HI if on else (c(GREEN, 160) if done else BORDER), 1.5))
            p.setBrush(GOLD if on else (c(GREEN, 40) if done else CARD))
            p.drawEllipse(QPointF(cx, 18), 13, 13)
            p.setPen(INK if on else (GREEN if done else MUTED)); p.setFont(font("Segoe UI Semibold", 9, True))
            p.drawText(QRectF(cx - 13, 5, 26, 26), Qt.AlignCenter, "✓" if done else str(i + 1))
            p.setPen(GOLD_HI if on else (TEXT if done else MUTED)); p.setFont(font("Segoe UI Semibold" if on else "Segoe UI", 9, on))
            p.drawText(QRectF(cx - w / 2, 36, w, 22), Qt.AlignCenter, name)


class TabBar(QWidget):
    changed = Signal(int)

    def __init__(self, names):
        super().__init__(); self.names, self.cur, self.hov = names, 0, -1; self.setFixedHeight(40); self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor); self.setFont(font("Segoe UI Semibold", 10, True))

    def _rects(self):
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(self.font()); x = 24; out = []
        for n in self.names:
            w = fm.horizontalAdvance(n) + 28; out.append(QRectF(x, 0, w, 36)); x += w + 12
        return out

    def mouseMoveEvent(self, e):
        h = next((i for i, r in enumerate(self._rects()) if r.contains(e.position())), -1)
        if h != self.hov: self.hov = h; self.update()

    def leaveEvent(self, e): self.hov = -1; self.update()

    def mousePressEvent(self, e):
        for i, r in enumerate(self._rects()):
            if r.contains(e.position()) and i != self.cur: self.cur = i; self.changed.emit(i); self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setFont(self.font())
        for i, r in enumerate(self._rects()):
            sel = i == self.cur
            p.setPen(TEXT if sel else (GOLD_HI if i == self.hov else MUTED)); p.drawText(r, Qt.AlignCenter, self.names[i])
            if sel:
                g = QLinearGradient(r.left() + 8, 0, r.right() - 8, 0); g.setColorAt(0, GOLD_LO); g.setColorAt(.5, GOLD_HI); g.setColorAt(1, GOLD_LO)
                p.fillRect(QRectF(r.left() + 8, 33, r.width() - 16, 3), g)


class Stepper(QWidget):
    """[-] value [+] numeric control in the gold-outline style."""
    def __init__(self, lo, hi, val, step=1, decimals=0, suffix=""):
        super().__init__(); self.lo, self.hi, self.step, self.dec, self.suffix = lo, hi, step, decimals, suffix
        self.v = val; lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(6)
        self.minus, self.plus = GoldButton("–", False, 30, 30), GoldButton("+", False, 30, 30)
        self.lbl = QLabel(); self.lbl.setAlignment(Qt.AlignCenter); self.lbl.setMinimumWidth(78); self.lbl.setFixedHeight(30)
        self.lbl.setStyleSheet("background:#061538;border:1px solid #28466E;border-radius:6px;color:#E1D7C3;")
        lay.addWidget(self.minus); lay.addWidget(self.lbl); lay.addWidget(self.plus)
        self.minus.clicked.connect(lambda: self.set(self.v - self.step)); self.plus.clicked.connect(lambda: self.set(self.v + self.step))
        self.set(val)

    def set(self, v):
        self.v = round(max(self.lo, min(self.hi, v)), self.dec); self.lbl.setText(f"{self.v:.{self.dec}f}{self.suffix}")

    def value(self): return int(self.v) if self.dec == 0 else self.v


def lab(text, kind="body", color=TEXT):
    l = QLabel(text); l.setAttribute(Qt.WA_TranslucentBackground)
    l.setFont({"h1": font("Segoe UI Semibold", 16, True), "h2": font("Segoe UI Semibold", 10.5, True), "body": font("Segoe UI", 9.5),
               "small": font("Segoe UI", 9), "mono": font("Cascadia Mono", 9.5)}[kind])
    l.setStyleSheet(f"color:{color.name()};background:transparent;"); return l


QSS = """
QWidget{background:transparent;color:#E1D7C3;}
QLineEdit{background:#061538;border:1px solid #28466E;border-radius:6px;padding:5px 8px;color:#E1D7C3;selection-background-color:#C9A259;selection-color:#141008;}
QPlainTextEdit{background:#061538;border:1px solid #28466E;border-radius:6px;color:#E1D7C3;padding:6px;}
QScrollBar:vertical{background:transparent;width:10px;margin:2px;}
QScrollBar::handle:vertical{background:#28466E;border-radius:4px;min-height:30px;}
QScrollBar::handle:vertical:hover{background:#C9A259;}
QScrollBar::add-line,QScrollBar::sub-line{height:0;}
QDialog{background:#041230;}
QComboBox{background:#061538;border:1px solid #28466E;border-radius:6px;padding:4px 10px;color:#E1D7C3;min-height:22px;}
QComboBox:hover{border-color:#C9A259;}
QComboBox::drop-down{border:none;width:24px;}
QComboBox::down-arrow{image:none;border-left:5px solid transparent;border-right:5px solid transparent;border-top:6px solid #C9A259;margin-right:8px;}
QComboBox QAbstractItemView{background:#081A3A;color:#E1D7C3;border:1px solid #C9A259;selection-background-color:#C9A259;selection-color:#141008;outline:0;}
QTableWidget{background:#061538;border:none;border-radius:6px;gridline-color:#0e2552;color:#E1D7C3;selection-background-color:#1c3866;selection-color:#E6C882;alternate-background-color:#071a42;outline:0;}
QHeaderView::section{background:#08183A;color:#C9A259;border:none;border-bottom:1px solid #28466E;padding:6px;font-weight:600;}
QScrollArea{border:none;background:transparent;}
QToolTip{background:#081A3A;color:#E1D7C3;border:1px solid #C9A259;}
QMessageBox{background:#041230;} QMessageBox QLabel{color:#E1D7C3;}
"""


class LogBridge(logging.Handler, QObject):
    line = Signal(str, str)

    def __init__(self):
        logging.Handler.__init__(self); QObject.__init__(self)

    def emit(self, rec):
        try: self.line.emit(rec.levelname, self.format(rec))
        except Exception: pass


# ------------------------------------------------------------------ dialogs: window picker, probe, profile editor
def dark_title_bar(win):
    try:
        hwnd = int(win.winId()); dwm = ctypes.windll.dwmapi
        def setattr_(a, v):
            val = ctypes.c_int(v); dwm.DwmSetWindowAttribute(hwnd, a, ctypes.byref(val), 4)
        setattr_(20, 1); setattr_(35, 48 | (18 << 8) | (4 << 16)); setattr_(36, 225 | (215 << 8) | (195 << 16)); setattr_(33, 2)
    except Exception: pass


class Dlg(QDialog):
    """Themed dialog base: navy background + dark title bar."""
    def __init__(self, parent, title, w, h):
        super().__init__(parent); self.setWindowTitle(title); self.resize(w, h)
        ico = res("assets", "relay_icon.ico")
        if os.path.exists(ico): self.setWindowIcon(QIcon(ico))

    def showEvent(self, e):
        super().showEvent(e); dark_title_bar(self)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), BG)


class Overlay(QWidget):
    """Gold rectangle drawn over the screen to show where a probed element is (click-through, auto-hides)."""
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.t = QTimer(self); self.t.setSingleShot(True); self.t.timeout.connect(self.hide)

    def show_rect(self, rect, ms=2500):
        l, t, r, b = rect
        if r - l < 2 or b - t < 2: return
        dpr = QApplication.primaryScreen().devicePixelRatio() or 1.0
        self.setGeometry(int(l / dpr) - 3, int(t / dpr) - 3, int((r - l) / dpr) + 6, int((b - t) / dpr) + 6)
        self.show(); self.raise_(); self.t.start(ms)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(GOLD_HI, 3)); p.setBrush(c(GOLD, 40)); p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 4, 4)


def table(cols, widths):
    t = QTableWidget(0, len(cols)); t.setHorizontalHeaderLabels(cols); t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setAlternatingRowColors(True); t.setShowGrid(False)
    t.setFocusPolicy(Qt.NoFocus); t.horizontalHeader().setStretchLastSection(True); t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter); t.setFont(font("Segoe UI", 9.5))
    for i, w in enumerate(widths): t.setColumnWidth(i, w)
    return t


def set_row(t, row, vals, data=None):
    for i, v in enumerate(vals):
        it = QTableWidgetItem(str(v)); t.setItem(row, i, it)
        if i == 0 and data is not None: it.setData(Qt.UserRole, data)


class WindowPicker(Dlg):
    """Lists visible top-level windows (title + exe); returns the chosen one via .choice."""
    def __init__(self, parent, heading="Choose a window"):
        super().__init__(parent, "Pick a window", 820, 520); self.choice = None
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(10)
        v.addWidget(lab(heading, "h1", TEXT)); v.addWidget(lab("Only visible windows are listed. The relay never focuses or clicks while you browse.", "small", MUTED))
        self.tbl = table(["Window title", "Program", "Size"], [430, 170, 100]); v.addWidget(self.tbl, 1)
        self.tbl.itemDoubleClicked.connect(lambda *_: self.accept_choice())
        r = QHBoxLayout(); rb = GoldButton("Refresh", False, 100, 34); rb.clicked.connect(self.refresh)
        ok = GoldButton("Select", True, 110, 34); ok.clicked.connect(self.accept_choice)
        cb = GoldButton("Cancel", False, 100, 34); cb.clicked.connect(self.reject)
        r.addWidget(rb); r.addStretch(); r.addWidget(cb); r.addWidget(ok); v.addLayout(r); self.refresh()

    def refresh(self):
        self.wins = detect.list_windows(); self.tbl.setRowCount(len(self.wins))
        for i, w in enumerate(self.wins):
            set_row(self.tbl, i, [w["title"], os.path.basename(w["exe"]), f"{w['size'][0]}x{w['size'][1]}"], i)

    def accept_choice(self):
        row = self.tbl.currentRow()
        if row < 0: return
        self.choice = self.wins[row]; self.accept()


def title_regex_for(title, exe):
    """A sensible default title pattern: exact title, or 'tab part .* browser' for 'Page - Browser' titles."""
    if " - " in title:
        head, tail = title.rsplit(" - ", 1)
        return re.escape(head[:40]) + ".*" + re.escape(tail)
    return "^" + re.escape(title) + "$"


class ProbeDialog(Dlg):
    """Read-only UIA probe of one window: candidate elements, highlight on screen, and 'use as ...' buttons."""
    loaded = Signal(object, str)
    chosen = Signal(str, dict)     # what ('composer'|'copy'|'stop'|'text'|'stable'), element dict

    def __init__(self, parent, hwnd, title, ep_cfg):
        super().__init__(parent, f"Probe - {title[:50]}", 1000, 640); self.hwnd, self.cands, self.ep = hwnd, [], ep_cfg
        self.overlay = Overlay(); self.loaded.connect(self.on_loaded)
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(8)
        v.addWidget(lab("Probe", "h1", TEXT))
        v.addWidget(lab("Candidate UI elements read through UI Automation. Click a row to outline it on screen, then choose what it is.", "small", MUTED))
        fr = QHBoxLayout(); fr.addWidget(lab("Show", "body", MUTED)); self.flt = QComboBox()
        self.flt.addItems(["Composers (Edit)", "Copy buttons", "Send / Stop buttons", "Voice / other buttons", "Message text", "Everything"])
        self.flt.currentIndexChanged.connect(self.fill); fr.addWidget(self.flt); fr.addStretch()
        self.l_status = lab("Reading...", "small", GOLD); fr.addWidget(self.l_status); v.addLayout(fr)
        self.tbl = table(["Role", "Type", "Name / text", "Position"], [120, 90, 560, 170]); v.addWidget(self.tbl, 1)
        self.tbl.itemSelectionChanged.connect(self.highlight)
        self.preview = lab("", "small", MUTED); self.preview.setWordWrap(True); v.addWidget(self.preview)
        b = QHBoxLayout(); b.setSpacing(8)
        self.btns = []
        for txt, what in (("Use as composer", "composer"), ("Use as Copy button", "copy"), ("Use as Stop button", "stop"),
                          ("Read last message text", "text"), ("Done = text stable", "stable")):
            g = GoldButton(txt, False, 160 if what != "text" else 190, 32); g.clicked.connect(lambda _=False, w=what: self.choose(w)); b.addWidget(g); self.btns.append(g)
        b.addStretch(); cl = GoldButton("Close", True, 90, 32); cl.clicked.connect(self.accept); b.addWidget(cl); v.addLayout(b)
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        try:
            import pythoncom; pythoncom.CoInitialize()
            items = uia.snapshot(self.hwnd, 0); time.sleep(2.5); items = uia.snapshot(self.hwnd, 0)   # some apps only expose their accessibility tree after the first query
            edit = uia.find_edit(items, self.ep["composer"]["edit_name"])
            txt, why = uia.last_text(items, edit, self.ep["copy"])
            self.loaded.emit(dict(cands=uia.probe(items), n=len(items), preview=txt or "", why=why), "")
        except Exception as e:
            self.loaded.emit(None, repr(e))

    def on_loaded(self, d, err):
        if d is None:
            self.l_status.setText("Could not read this window: " + err); return
        self.cands = d["cands"]
        if self.parent() is not None and hasattr(self.parent(), "last_cands"): self.parent().last_cands = self.cands
        self.l_status.setText(f"{d['n']} elements, {len(self.cands)} candidates"); self.fill()
        pv = d["preview"].replace("\n", " ⏎ ")
        self.preview.setText("Last message text would be:  " + (pv[:240] + ("…" if len(pv) > 240 else "") if pv else f"(none: {d['why']})"))

    ROLES = [["composer"], ["copy"], ["send/stop"], ["voice/other"], ["message text"], None]

    def fill(self):
        want = self.ROLES[self.flt.currentIndex()]
        self.rows = [c_ for c_ in self.cands if want is None or c_["role"] in want]
        if want and "message text" in want: self.rows = self.rows[-40:]
        self.tbl.setRowCount(len(self.rows))
        for i, e in enumerate(self.rows):
            l, t_, r, b = e["rect"]
            set_row(self.tbl, i, [e["role"], e["ctype"], (e["name"][:90] + ("…" if len(e["name"]) > 90 else "")) or "(no name)", f"{l},{t_}  {r - l}x{b - t_}"], i)

    def current(self):
        r = self.tbl.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def highlight(self):
        e = self.current()
        if e: self.overlay.show_rect(e["rect"])

    def choose(self, what):
        e = self.current()
        if e is None and what not in ("text", "stable"):
            self.preview.setText("Select a row first."); return
        self.chosen.emit(what, e or {})
        self.preview.setText({"composer": "Composer set.", "copy": "Copy button set.", "stop": "Stop button set.",
                              "text": "Message text will be read directly through UI Automation.", "stable": "Done detection set to 'text stable'."}[what])

    def done(self, r):
        self.overlay.hide(); super().done(r)


def combo(items, cur=0):
    c_ = QComboBox(); c_.addItems(items); c_.setCurrentIndex(cur); return c_


def edit_line(text="", ph=""):
    e = QLineEdit(text); e.setPlaceholderText(ph); return e


COPY_MODES = ["after_label", "last_button", "last_text"]
COPY_LABELS = ["Box with a label + Copy button", "Last Copy button after your message", "Last message text, read via UI Automation"]
BUSY_MODES = ["pixel", "text_stable"]
BUSY_LABELS = ["Blue send/stop button + Stop button", "Text stable (no change for N polls)"]


class EndpointForm(Card):
    """Editor card for one side of a profile (A = source or B = target)."""
    def __init__(self, parent_dlg, role, ep, home):
        super().__init__(PANEL, 10, QColor(34, 58, 96), glass=False); self.dlg, self.role, self.ep, self.home = parent_dlg, role, ep, home
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(6)
        v.addWidget(lab(("A · Source" if role == "a" else "B · Target"), "h2", GOLD_HI))
        self.name = edit_line(ep["name"]); self.sub = edit_line(ep["subtitle"], "short description, e.g. 'desktop app'")
        v.addWidget(lab("Display name", "small", MUTED)); v.addWidget(self.name); v.addWidget(self.sub)
        wr = QHBoxLayout(); wr.addWidget(lab("Window", "small", MUTED)); wr.addStretch()
        pk = GoldButton("Pick window…", False, 130, 28); pk.clicked.connect(self.pick); wr.addWidget(pk)
        pb = GoldButton("Probe…", True, 90, 28); pb.clicked.connect(self.probe); wr.addWidget(pb); v.addLayout(wr)
        self.rx = QPlainTextEdit("\n".join(ep["window"]["title_regex"])); self.rx.setFixedHeight(54); self.rx.setPlaceholderText("title regex, one per line")
        self.exe = edit_line(ep["window"]["require_exe_contains"], "program must contain (e.g. app.exe)")
        self.exe_x = edit_line(ep["window"]["exclude_exe_contains"], "program must NOT contain")
        for w in (self.rx, self.exe, self.exe_x): v.addWidget(w)
        v.addWidget(lab("Composer (UIA Edit name; blank = last Edit; re:<regex> allowed)", "small", MUTED)); self.edit = edit_line(ep["composer"]["edit_name"], "e.g. Message"); v.addWidget(self.edit)
        v.addWidget(lab("Take text from", "small", MUTED)); self.cmode = combo(COPY_LABELS, COPY_MODES.index(ep["copy"]["mode"])); v.addWidget(self.cmode)
        g = QGridLayout(); g.setSpacing(6); self.c_label, self.c_btn, self.c_user = edit_line(ep["copy"]["label"]), edit_line(ep["copy"]["button"]), edit_line(ep["copy"]["user_msg_copy"])
        for r_, (tx, w) in enumerate((("Label text", self.c_label), ("Copy button name", self.c_btn), ("Your-message copy button", self.c_user))):
            g.addWidget(lab(tx, "small", MUTED), r_, 0); g.addWidget(w, r_, 1)
        self.c_min = Stepper(0, 500, ep["copy"]["min_chars"], 5, 0); self.c_gap = Stepper(0, 400, ep["copy"]["block_gap_px"], 10, 0, " px")
        g.addWidget(lab("Min. characters (text mode)", "small", MUTED), 3, 0); g.addWidget(self.c_min, 3, 1)
        g.addWidget(lab("Join paragraphs within", "small", MUTED), 4, 0); g.addWidget(self.c_gap, 4, 1); v.addLayout(g)
        v.addWidget(lab("Done detection", "small", MUTED)); self.bmode = combo(BUSY_LABELS, BUSY_MODES.index(ep["busy"]["method"])); v.addWidget(self.bmode)
        self.stop_rx = edit_line(ep["busy"]["stop_button_regex"], "Stop button name regex (optional)"); v.addWidget(self.stop_rx)
        sr = QHBoxLayout(); sr.addWidget(lab("Text stable for", "small", MUTED)); self.stable = Stepper(1, 60, ep["busy"]["text_stable_polls"], 1, 0, " polls"); sr.addWidget(self.stable); sr.addStretch(); v.addLayout(sr)
        self.pix_idle, self.pix_busy = edit_line(ep["pixel"]["idle_ref"], "idle button reference image (optional)"), edit_line(ep["pixel"]["busy_ref"], "busy button reference image (optional)")
        v.addWidget(self.pix_idle); v.addWidget(self.pix_busy)
        v.addWidget(lab("Hard stop when this text appears as a current banner (regex, optional)", "small", MUTED)); self.stop_text = edit_line(ep["stop_text"], "e.g. usage\\s+limit"); v.addWidget(self.stop_text)
        self.ocr = Toggle("Also OCR the strip above the composer for it"); self.ocr.setChecked(ep["ocr_banner"]); v.addWidget(self.ocr)

    def pick(self):
        d = WindowPicker(self.dlg, "Pick the window for " + ("A (source)" if self.role == "a" else "B (target)"))
        if d.exec() and d.choice:
            w = d.choice; self.rx.setPlainText(title_regex_for(w["title"], w["exe"])); self.exe.setText(os.path.basename(w["exe"]))
            if not self.name.text() or self.name.text() == "App": self.name.setText(os.path.splitext(os.path.basename(w["exe"]))[0])
            self.sub.setText(self.sub.text() or w["title"][:50])

    def probe(self):
        f = detect.find_window(self.value()["window"])
        if not f:
            d = WindowPicker(self.dlg, "Pick the window to probe")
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
        return {"name": self.name.text().strip() or "App", "subtitle": self.sub.text().strip(),
                "window": {"title_regex": [x for x in self.rx.toPlainText().splitlines() if x.strip()] or [".*"],
                           "require_exe_contains": self.exe.text().strip(), "exclude_exe_contains": self.exe_x.text().strip()},
                "composer": {"edit_name": self.edit.text().strip()},
                "copy": {"mode": COPY_MODES[self.cmode.currentIndex()], "label": self.c_label.text().strip(), "button": self.c_btn.text().strip(),
                         "user_msg_copy": self.c_user.text().strip(), "require_after_last_user_msg": True,
                         "min_chars": int(self.c_min.value()), "block_gap_px": int(self.c_gap.value())},
                "busy": {"method": BUSY_MODES[self.bmode.currentIndex()], "stop_button_regex": self.stop_rx.text().strip(),
                         "text_stable_polls": int(self.stable.value())},
                "pixel": {"enabled": pixel and bool(self.pix_idle.text().strip() or self.pix_busy.text().strip()),
                          "idle_ref": self.pix_idle.text().strip(), "busy_ref": self.pix_busy.text().strip()},
                "stop_text": self.stop_text.text().strip(), "ocr_banner": self.ocr.isChecked()}


class ProfileEditor(Dlg):
    """Create or edit a profile (profiles\\<id>.json)."""
    saved = Signal(str)

    def __init__(self, parent, home, profile, is_new):
        super().__init__(parent, "New profile" if is_new else f"Edit profile - {profile['name']}", 1100, 860)
        self.home, self.p, self.is_new, self.last_cands = home, profiles.normalize(profile), is_new, []
        v = QVBoxLayout(self); v.setContentsMargins(22, 16, 22, 16); v.setSpacing(8)
        v.addWidget(lab("Profile", "h1", TEXT))
        top = QHBoxLayout(); top.addWidget(lab("Name", "body", MUTED)); self.name = edit_line(self.p["name"]); self.name.setMinimumWidth(300); top.addWidget(self.name)
        top.addSpacing(16); top.addWidget(lab("Direction", "body", MUTED))
        self.d2, self.d1 = SegButton("Two-way  A ⇄ B", 150), SegButton("One-way  A → B", 150)
        self.d2.setChecked(self.p["direction"] == "two_way"); self.d1.setChecked(self.p["direction"] != "two_way")
        self.d2.clicked.connect(lambda: (self.d2.setChecked(True), self.d1.setChecked(False))); self.d1.clicked.connect(lambda: (self.d1.setChecked(True), self.d2.setChecked(False)))
        top.addWidget(self.d2); top.addWidget(self.d1); top.addStretch(); self.tested = Toggle("Tested"); self.tested.setChecked(self.p["tested"]); top.addWidget(self.tested); v.addLayout(top)
        self.desc = edit_line(self.p["description"], "what this relay is for"); v.addWidget(self.desc)
        sc = QScrollArea(); sc.setWidgetResizable(True); host = QWidget(); hl = QHBoxLayout(host); hl.setContentsMargins(0, 0, 8, 0); hl.setSpacing(14)
        self.fa, self.fb = EndpointForm(self, "a", self.p["a"], home), EndpointForm(self, "b", self.p["b"], home)
        hl.addWidget(self.fa); hl.addWidget(self.fb); sc.setWidget(host); v.addWidget(sc, 1)
        gr = QGridLayout(); gr.setSpacing(6)
        self.g_ab, self.g_ba = edit_line(self.p["a_to_b"]["must_match"], "regex"), edit_line(self.p["b_to_a"]["must_match"], "regex")
        gr.addWidget(lab("Safety: text sent A → B must match (regex, blank = anything)", "small", MUTED), 0, 0); gr.addWidget(self.g_ab, 0, 1)
        gr.addWidget(lab("Safety: text sent B → A must match", "small", MUTED), 1, 0); gr.addWidget(self.g_ba, 1, 1); gr.setColumnStretch(1, 1); v.addLayout(gr)
        self.msg = lab("", "small", RED); v.addWidget(self.msg)
        b = QHBoxLayout(); b.addWidget(lab("Same guards always apply: no empty text, size cap, never the same text twice in a row, composer must be empty, F9 stops.", "small", MUTED)); b.addStretch()
        cb, sv = GoldButton("Cancel", False, 100, 36), GoldButton("Save profile", True, 140, 36); cb.clicked.connect(self.reject); sv.clicked.connect(self.save); b.addWidget(cb); b.addWidget(sv); v.addLayout(b)

    def build(self):
        p = dict(self.p); p["name"] = self.name.text().strip() or "Untitled"
        p["direction"] = "two_way" if self.d2.isChecked() else "one_way"; p["tested"] = self.tested.isChecked(); p["description"] = self.desc.text().strip()
        p["a"], p["b"] = self.fa.value(), self.fb.value()
        p["a_to_b"], p["b_to_a"] = {"must_match": self.g_ab.text()}, {"must_match": self.g_ba.text()}
        if self.is_new: p["id"] = profiles.slug(p["name"])
        return profiles.normalize(p)

    def save(self):
        p = self.build(); errs = profiles.validate(p)
        if errs: self.msg.setText("; ".join(errs)); return
        if self.is_new and os.path.exists(profiles.path_for(self.home, p["id"])):
            self.msg.setText(f"A profile named '{p['id']}' already exists - pick another name."); return
        profiles.save(self.home, p); self.saved.emit(p["id"]); self.accept()

# ------------------------------------------------------------------ main window
class Panel(Card):
    def __init__(self):
        super().__init__(PANEL, 10, QColor(34, 58, 96), glass=False)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 12, 16, 12); lay.setSpacing(5)
        top = QHBoxLayout(); self.head = lab("-", "h2", GOLD_HI); top.addWidget(self.head); top.addStretch(); self.pill = Pill(); top.addWidget(self.pill); lay.addLayout(top)
        self.sub = lab("", "small", MUTED); lay.addWidget(self.sub)
        self.title = lab("-", "small", TEXT); self.title.setMinimumWidth(10); lay.addWidget(self.title)
        self.l1, self.l2, self.l3 = lab("", "small", MUTED), lab("", "small", MUTED), lab("", "small", MUTED)
        for l in (self.l1, self.l2, self.l3): lay.addWidget(l)

    def set_names(self, name, sub):
        self.head.setText(name); self.sub.setText(sub)

    def show_look(self, d, has_stop_text=False):
        self.l3.setStyleSheet(f"color:{MUTED.name()};background:transparent;")
        if not d:
            self.pill.set_state("idle"); self.title.setText("-"); self.l1.setText("Not watching yet"); self.l2.setText(""); self.l3.setText(""); return
        st = d["state"]; self.pill.set_state(st)
        t = d.get("title") or "window not found"; self.title.setText(t if len(t) < 46 else t[:44] + "…")
        if st == "not_found":
            self.l1.setText("Open the window, then it is picked up automatically"); self.l2.setText(""); self.l3.setText(""); return
        self.l1.setText(f"Send button: {d['pix']}   ·   Stop button (UIA): {'yes' if d['stop'] else 'no'}")
        self.l2.setText("Composer: " + ("empty" if d.get("composer_empty", True) else "has text"))
        if has_stop_text:
            b = d.get("banner")
            self.l3.setText("Stop-text banner: " + ("DETECTED - relay will stop" if b else "none")); self.l3.setStyleSheet(f"color:{(RED if b else MUTED).name()};background:transparent;")
        else:
            self.l3.setText("")


class Window(QWidget):
    done = Signal(object)

    def __init__(self, args, mode, home):
        super().__init__()
        self.args, self.home = args, home
        self.setWindowTitle("Copy Paste Relay"); self.setMinimumSize(900, 900); self.resize(920, 940)
        ico = res("assets", "relay_icon.ico")
        if os.path.exists(ico): self.setWindowIcon(QIcon(ico))
        self.cfg_path = args.config
        self.cfg = R.load_cfg(self.cfg_path, profile=getattr(args, "profile", None) or profiles.preferred_id(home), home=home)
        self.profile = self.cfg["profile"]
        self.ev_toggle, self.ev_stop = threading.Event(), threading.Event()
        self.relay, self.thread, self.started_at, self.phase_since, self.last_phase = None, None, 0, 0, "idle"
        self.result, self.start_role = None, R.resolve_role(args.start_at, self.cfg)
        self.bridge = LogBridge(); self.bridge.line.connect(self.on_log)
        self.log = R.setup_log(self.cfg["paths"]["log"], console=False, extra=self.bridge)
        threading.Thread(target=R.hotkey_thread, args=(self.cfg, self.ev_toggle, self.ev_stop), daemon=True).start()
        self._build(mode)
        self.log.info("project dir: %s  (frozen=%s)  profile: %s", home, getattr(sys, "frozen", False), self.profile["name"])
        self.apply_profile()
        self.done.connect(self.on_done)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(400)
        if args.autostart:
            QTimer.singleShot(500, lambda: self.start(confirm=False))

    # ---- names helpers
    def nA(self): return self.profile["a"]["name"]
    def nB(self): return self.profile["b"]["name"]

    # ---- layout
    def _build(self, mode):
        root = QVBoxLayout(self); root.setContentsMargins(20, 10, 20, 14); root.setSpacing(0)
        head = QHBoxLayout(); head.setContentsMargins(8, 0, 8, 0)
        logo = QLabel(); pm = QPixmap(res("assets", "relay_logo_header.png"))
        if not pm.isNull(): logo.setPixmap(pm.scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setFixedSize(104, 100); head.addWidget(logo)
        tcol = QVBoxLayout(); tcol.setSpacing(0); tcol.addStretch()
        t = QLabel("Copy Paste Relay"); t.setFont(font("Georgia", 27, True)); t.setStyleSheet("color:#E6C882;background:transparent;")
        self.l_sub = lab("", "body", MUTED)
        tcol.addWidget(t); tcol.addWidget(self.l_sub); tcol.addStretch()
        head.addLayout(tcol); head.addStretch()
        bcol = QVBoxLayout(); bcol.setSpacing(8); bcol.addStretch()
        b1, b2 = GoldButton("Open logs", False, 112, 32), GoldButton("Open config", False, 112, 32)
        b1.clicked.connect(lambda: self.open_path(os.path.join(self.home, "logs"))); b2.clicked.connect(lambda: self.open_path(self.cfg_path))
        bcol.addWidget(b1); bcol.addWidget(b2); bcol.addStretch(); head.addLayout(bcol); root.addLayout(head)

        self.tabs = TabBar(["Relay", "Settings", "Log"]); root.addWidget(self.tabs)
        self.stack = QStackedWidget(); self.tabs.changed.connect(self.stack.setCurrentIndex)
        self.card = Card(); cl = QVBoxLayout(self.card); cl.setContentsMargins(22, 16, 22, 16); cl.addWidget(self.stack)
        root.addSpacing(4); root.addWidget(self.card, 1)
        self.stack.addWidget(self._relay_page(mode)); self.stack.addWidget(self._settings_page()); self.stack.addWidget(self._log_page())

        dock = Card(); dl = QVBoxLayout(dock); dl.setContentsMargins(22, 14, 22, 12); dl.setSpacing(6)
        r1 = QHBoxLayout(); r1.addWidget(lab("Round progress", "small", MUTED)); r1.addStretch(); self.l_round = lab("-", "small", GOLD); r1.addWidget(self.l_round); dl.addLayout(r1)
        self.m_round = Meter(); dl.addWidget(self.m_round)
        r2 = QHBoxLayout(); r2.addWidget(lab("Current wait", "small", MUTED)); r2.addStretch(); self.l_wait = lab("-", "small", GOLD); r2.addWidget(self.l_wait); dl.addLayout(r2)
        self.m_wait = Meter(GOLD_LO, GOLD_HI); dl.addWidget(self.m_wait)
        dl.addSpacing(4)
        br = QHBoxLayout(); br.setSpacing(10)
        self.b_start, self.b_pause = GoldButton("▶  Start", True, 124, 38), GoldButton("❚❚  Pause", False, 112, 38)
        self.b_confirm, self.b_stop = GoldButton("✓  Confirm", False, 118, 38), GoldButton("■  Stop", False, 104, 38)
        self.b_save = GoldButton("Save settings", True, 138, 38)
        for b in (self.b_start, self.b_pause, self.b_confirm, self.b_stop, self.b_save): br.addWidget(b)
        br.addStretch(); dl.addLayout(br)
        sr = QHBoxLayout(); self.l_status = lab("Ready.", "body", GREEN); self.l_time = lab("", "small", GOLD)
        sr.addWidget(self.l_status); sr.addStretch(); sr.addWidget(self.l_time); sr.addSpacing(14)
        sr.addWidget(lab("F8 start / pause / confirm  ·  F9 stop", "small", MUTED)); dl.addLayout(sr)
        root.addSpacing(10); root.addWidget(dock)
        self.b_start.clicked.connect(lambda: self.start(confirm=True)); self.b_stop.clicked.connect(self.stop)
        self.b_pause.clicked.connect(self.ev_toggle.set); self.b_confirm.clicked.connect(self.ev_toggle.set); self.b_save.clicked.connect(self.save_settings)
        self.refresh_buttons()

    def _relay_page(self, mode):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        pr = QHBoxLayout(); pr.setSpacing(8); pr.addWidget(lab("Relay", "h1", TEXT)); pr.addSpacing(18); pr.addWidget(lab("Profile", "body", MUTED))
        self.cb_profile = QComboBox(); self.cb_profile.setMinimumWidth(240); pr.addWidget(self.cb_profile)
        self.b_new, self.b_edit = GoldButton("New", False, 70, 32), GoldButton("Edit", False, 70, 32); pr.addWidget(self.b_new); pr.addWidget(self.b_edit)
        self.tag = lab("", "small", GOLD); pr.addWidget(self.tag); pr.addStretch(); v.addLayout(pr)
        self.reload_profiles(self.profile["id"]); self.cb_profile.currentIndexChanged.connect(self.profile_changed)
        self.b_new.clicked.connect(self.new_profile); self.b_edit.clicked.connect(self.edit_profile)
        self.l_desc = lab("", "small", MUTED); self.l_desc.setWordWrap(True); v.addWidget(self.l_desc)
        row = QHBoxLayout(); row.setSpacing(14)
        self.p_a, self.p_b = Panel(), Panel()
        row.addWidget(self.p_a); row.addWidget(self.p_b); v.addLayout(row)
        v.addSpacing(4); v.addWidget(lab("Loop", "h2", GOLD_HI)); self.steps = Steps(); v.addWidget(self.steps)
        self.l_phase = lab("Idle", "body", TEXT); v.addWidget(self.l_phase)
        v.addSpacing(4); v.addWidget(lab("Run settings", "h2", GOLD_HI))
        mr = QHBoxLayout(); mr.setSpacing(8); mr.addWidget(lab("Mode", "body", MUTED)); mr.addSpacing(8)
        self.mode_btns = {}
        for key, txt in (("dry-run", "Dry-run"), ("step", "Step"), ("live", "Live")):
            b = SegButton(txt, 100); b.setChecked(key == mode); b.clicked.connect(lambda _=False, k=key: self.set_mode(k)); self.mode_btns[key] = b; mr.addWidget(b)
        mr.addSpacing(18); mr.addWidget(lab("Start with", "body", MUTED)); mr.addSpacing(8)
        self.start_btns = {}
        for key in ("a", "b"):
            b = SegButton("-", 120); b.clicked.connect(lambda _=False, k=key: self.set_start(k)); self.start_btns[key] = b; mr.addWidget(b)
        mr.addStretch(); v.addLayout(mr)
        rr = QHBoxLayout(); rr.addWidget(lab("Max rounds", "body", MUTED)); rr.addSpacing(8)
        self.s_rounds = Stepper(1, 500, self.args.max_rounds or self.cfg["safety"]["max_rounds"]); rr.addWidget(self.s_rounds)
        rr.addSpacing(18); self.l_modehint = lab("", "small", MUTED); rr.addWidget(self.l_modehint); rr.addStretch(); v.addLayout(rr)
        lr = QHBoxLayout(); lr.addWidget(lab("Last text sent", "body", MUTED)); lr.addSpacing(8); self.l_last = lab("-", "small", TEXT); lr.addWidget(self.l_last, 1)
        ob = GoldButton("Open rounds folder", False, 160, 30); ob.clicked.connect(lambda: self.open_path(os.path.join(self.home, "logs", "rounds"))); lr.addWidget(ob); v.addLayout(lr)
        v.addStretch(); self.mode = mode; self.set_mode(mode); return w

    def _settings_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        v.addWidget(lab("Settings", "h1", TEXT)); v.addWidget(lab("General settings are saved to config.json; the safety regex belongs to the selected profile. Applied the next time you press Start.", "small", MUTED)); v.addSpacing(6)
        g = QGridLayout(); g.setHorizontalSpacing(18); g.setVerticalSpacing(10); self.fields = {}; self.field_labels = {}
        c_ = self.cfg; wt = c_["waits"]
        spec = [("poll", "Poll interval", Stepper(0.5, 30, c_["poll_interval_s"], 0.5, 1, " s")),
                ("a_to", "A reply timeout", Stepper(1, 240, wt.get("a_timeout_s", 1800) / 60, 1, 0, " min")),
                ("b_to", "B step timeout", Stepper(0.25, 48, wt.get("b_timeout_s", 14400) / 3600, 0.25, 2, " h")),
                ("busy_to", "Wait for 'busy' after sending", Stepper(10, 600, wt["busy_start_timeout_s"], 10, 0, " s")),
                ("stable", "Stable polls before 'done'", Stepper(1, 10, wt["stable_polls"], 1, 0))]
        for i, (k, label, widget) in enumerate(spec):
            l = lab(label, "body", MUTED); self.field_labels[k] = l; g.addWidget(l, i, 0); g.addWidget(widget, i, 1); self.fields[k] = widget
        g.setColumnStretch(2, 1); v.addLayout(g); v.addSpacing(6)
        self.l_regex = lab("", "body", MUTED); v.addWidget(self.l_regex)
        self.e_regex = QLineEdit(); v.addWidget(self.e_regex)
        v.addSpacing(8)
        self.t_pixel = Toggle("Pixel cross-check of the blue send/stop button (profiles that use it)"); self.t_pixel.setChecked(c_["pixel_check"])
        self.t_click = Toggle("Fall back to a real mouse click if Copy doesn't reach the clipboard"); self.t_click.setChecked(c_["uia"]["copy_click_fallback"])
        self.t_value = Toggle("Fall back to UIA SetValue if Ctrl+V can't be verified"); self.t_value.setChecked(c_["uia"]["paste_value_fallback"])
        for t in (self.t_pixel, self.t_click, self.t_value): v.addWidget(t)
        v.addStretch(); return w

    def _log_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        h = QHBoxLayout(); h.addWidget(lab("Log", "h1", TEXT)); h.addSpacing(12)
        h.addWidget(lab("Also saved to " + os.path.join(self.home, "logs", "relay.log"), "small", MUTED)); h.addStretch()
        ob = GoldButton("Open folder", False, 120, 30); ob.clicked.connect(lambda: self.open_path(os.path.join(self.home, "logs"))); h.addWidget(ob); v.addLayout(h)
        self.log_view = QPlainTextEdit(); self.log_view.setFont(font("Cascadia Mono", 9.5)); self.log_view.setReadOnly(True); self.log_view.setMaximumBlockCount(3000); v.addWidget(self.log_view, 1); return w

    # ---- profiles
    def reload_profiles(self, select):
        self.cb_profile.blockSignals(True); self.cb_profile.clear()
        names = profiles.list_profiles(self.home)
        for n in names:
            try: self.cb_profile.addItem(profiles.load(self.home, n)["name"], n)
            except Exception: self.cb_profile.addItem(n + " (unreadable)", n)
        i = self.cb_profile.findData(select); self.cb_profile.setCurrentIndex(max(i, 0)); self.cb_profile.blockSignals(False)

    def profile_changed(self):
        if self.running():
            self.reload_profiles(self.profile["id"]); return
        pid = self.cb_profile.currentData()
        try:
            self.cfg = R.load_cfg(self.cfg_path, profile=pid, home=self.home); self.profile = self.cfg["profile"]; self.apply_profile()
            self.log.info("profile selected: %s", self.profile["name"])
        except Exception as e:
            self.flash(f"Profile problem: {e}", RED); self.reload_profiles(self.profile["id"])

    def apply_profile(self):
        p, two = self.profile, self.profile["direction"] == "two_way"; a, b = p["a"], p["b"]
        def pname(ep, role):
            n = (ep.get("name") or "").strip()
            return n if n and n.lower() != "app" else ("Source window" if role == "a" else "Target window")
        self.p_a.set_names(pname(a, "a"), a.get("subtitle") or "")
        self.p_b.set_names(pname(b, "b"), b.get("subtitle") or "")
        arrow = "⇄" if two else "→"
        self.l_sub.setText(f"Source {arrow} Target  ·  hands-free copy-paste relay between two windows")
        desc = (p.get("description") or "Watches two app windows, copies the finished output from one and pastes it into the other, then back.")
        self.l_desc.setText(desc + ("" if p["tested"] else "   [UNTESTED profile - use Dry-run, then Step]"))
        self.tag.setText("" if p["tested"] else "● untested")
        self.steps.set_names(["Source finishes", "Copy to target", "Target works", "Copy back to source"] if two
                             else ["Source ready", "Copy to target", "Target received"])
        self.start_btns["a"].setText("Source"); self.start_btns["b"].setText("Target")
        self.start_btns["b"].setVisible(two)
        if not two: self.set_start("a")
        self.field_labels["a_to"].setText("Source reply timeout"); self.field_labels["b_to"].setText("Target step timeout")
        self.l_regex.setText("Safety: text sent source → target must match (regex, blank = anything)"); self.e_regex.setText(p["a_to_b"]["must_match"])
        for k, bt in self.start_btns.items(): bt.setChecked(k == self.start_role)
        self.set_mode(self.mode)

    def new_profile(self):
        p = profiles.normalize({"name": "New profile", "tested": False, "direction": "two_way", "description": "Watches two app windows, copies the finished output from one and pastes it into the other, then back.", "a": {"name": "Source window"}, "b": {"name": "Target window"}})
        d = ProfileEditor(self, self.home, p, True); d.saved.connect(self.profile_saved); d.exec()

    def edit_profile(self):
        d = ProfileEditor(self, self.home, self.profile, False); d.saved.connect(self.profile_saved); d.exec()

    def profile_saved(self, pid):
        self.reload_profiles(pid); self.profile_changed(); self.flash(f"Profile '{pid}' saved.", GREEN); self.log.info("profile saved: %s", pid)

    # ---- behaviour
    def open_path(self, p):
        try:
            os.makedirs(p if os.path.splitext(p)[1] == "" else os.path.dirname(p), exist_ok=True); os.startfile(p)
        except Exception as e: self.log.warning("could not open %s: %s", p, e)

    def set_mode(self, m):
        if self.running(): m = self.mode
        self.mode = m
        for k, b in self.mode_btns.items(): b.setChecked(k == m)
        self.l_modehint.setText({"dry-run": "Read-only. Nothing is clicked, copied, pasted or typed.",
                                 "step": "Real actions, but you confirm every paste and every Enter.",
                                 "live": "Fully automatic. Press F9 any time to stop."}[m])

    def set_start(self, k):
        if self.running(): k = self.start_role
        self.start_role = k
        for kk, b in self.start_btns.items(): b.setChecked(kk == k)

    def running(self): return self.thread is not None and self.thread.is_alive()

    def refresh_buttons(self):
        run = self.running(); aw = bool(self.relay and self.relay.awaiting)
        self.b_start.setEnabled(not run); self.b_stop.setEnabled(run); self.b_pause.setEnabled(run and not aw)
        self.b_confirm.setEnabled(aw); self.b_save.setEnabled(True)
        self.b_pause.setText("▶  Resume" if (self.relay and self.relay.paused) else "❚❚  Pause")
        self.s_rounds.setEnabled(not run); self.cb_profile.setEnabled(not run); self.b_new.setEnabled(not run); self.b_edit.setEnabled(not run)

    def save_settings(self):
        try:
            cfg = json.load(open(self.cfg_path, encoding="utf-8")); f = self.fields
            cfg["poll_interval_s"] = f["poll"].value(); cfg["waits"]["a_timeout_s"] = int(f["a_to"].value() * 60)
            cfg["waits"]["b_timeout_s"] = int(f["b_to"].value() * 3600); cfg["waits"]["busy_start_timeout_s"] = int(f["busy_to"].value())
            cfg["waits"]["stable_polls"] = int(f["stable"].value()); cfg["safety"]["max_rounds"] = int(self.s_rounds.value())
            cfg["pixel_check"] = self.t_pixel.isChecked(); cfg["uia"]["copy_click_fallback"] = self.t_click.isChecked()
            cfg["uia"]["paste_value_fallback"] = self.t_value.isChecked()
            json.dump(cfg, open(self.cfg_path, "w", encoding="utf-8"), indent=2)
            p = json.load(open(profiles.path_for(self.home, self.profile["id"]), encoding="utf-8"))
            if p.get("a_to_b", {}).get("must_match", "") != self.e_regex.text():
                p.setdefault("a_to_b", {})["must_match"] = self.e_regex.text(); profiles.save(self.home, p)
            self.log.info("Settings saved to %s", self.cfg_path); self.flash("Settings saved.", GREEN)
        except Exception as e:
            self.log.error("could not save settings: %s", e); self.flash(f"Could not save settings: {e}", RED)

    def flash(self, text, color):
        self.l_status.setText(text); self.l_status.setStyleSheet(f"color:{color.name()};background:transparent;")

    def start(self, confirm=True):
        if self.running(): return
        if confirm and self.mode == "live":
            m = QMessageBox(self); m.setWindowTitle("Start live relay?"); m.setIcon(QMessageBox.Warning)
            m.setText("Live mode will copy, paste and press Enter in the source and target windows without asking. F9 stops it.")
            m.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel); m.setDefaultButton(QMessageBox.Cancel)
            if m.exec() != QMessageBox.Yes: return
        try:
            cfg = R.load_cfg(self.cfg_path, int(self.s_rounds.value()), profile=self.profile["id"], home=self.home)
        except Exception as e:
            self.flash(f"config/profile problem: {e}", RED); return
        self.cfg = cfg; self.profile = cfg["profile"]; self.ev_stop.clear(); self.ev_toggle.clear(); self.result = None
        self.relay = R.Relay(cfg, self.mode, self.log, self.ev_toggle, self.ev_stop, paused=False)
        self.log.info("MODE=%s profile=%s start_at=%s max_rounds=%d", self.mode, self.profile["name"], self.start_role, cfg["safety"]["max_rounds"])
        secs = self.args.seconds if self.mode == "dry-run" else 0
        self.started_at = self.phase_since = time.time(); self.last_phase = "idle"

        def work():
            try:
                import pythoncom; pythoncom.CoInitialize()
            except Exception: pass
            reason = R.run_session(self.relay, self.start_role, secs)
            self.done.emit(reason)
        self.thread = threading.Thread(target=work, daemon=True); self.thread.start()
        self.flash(f"Running ({self.mode}).", GOLD_HI); self.refresh_buttons()

    def stop(self):
        if self.running(): self.ev_stop.set()

    def on_done(self, reason):
        self.result = reason
        if reason and "F9" in reason: self.flash("Stopped (F9).", GOLD_HI)
        elif reason: self.flash("Halted: " + reason, RED)
        else: self.flash("Finished.", GREEN)
        self.refresh_buttons()
        if self.args.seconds and not self.args.screenshot and self.mode == "dry-run": QTimer.singleShot(400, self.close)

    def on_log(self, level, text):
        col = {"WARNING": GOLD_HI, "ERROR": RED, "CRITICAL": RED}.get(level, TEXT)
        ts, rest = (text[:19], text[19:]) if len(text) > 20 else ("", text)
        self.log_view.appendHtml(f'<span style="color:{MUTED.name()}">{html.escape(ts)}</span>'
                                 f'<span style="color:{col.name()}">{html.escape(rest).replace("  ", "&nbsp;&nbsp;")}</span>')

    def phase_text(self, ph):
        A, B = self.nA(), self.nB()
        return {"idle": "Idle", "watching": "Watching both windows (dry-run: nothing is sent)",
                "wait_a": f"Waiting for {A} to finish", "to_b": f"Taking {A}'s text and pasting it into {B}",
                "b_start": f"Waiting for {B} to start working", "wait_b": f"Waiting for {B} to finish",
                "to_a": f"Taking {B}'s text and pasting it into {A}", "a_start": f"Waiting for {A} to start replying",
                "a_change": f"Waiting for new text in {A}", "finished": "Finished all rounds"}.get(ph, ph)

    def tick(self):
        if not self.running():  # F8 while idle starts a session; F9 while idle is ignored
            if self.ev_toggle.is_set(): self.ev_toggle.clear(); self.start(confirm=True)
            if self.ev_stop.is_set(): self.ev_stop.clear()
        r = self.relay; look = r.last_look if r else {}; run = self.running()
        self.p_a.show_look(look.get("a") if r else None, bool(self.profile["a"]["stop_text"]))
        self.p_b.show_look(look.get("b") if r else None, bool(self.profile["b"]["stop_text"]))
        two = self.profile["direction"] == "two_way"
        ph = r.phase if (r and run) else "idle"
        if ph != self.last_phase: self.last_phase, self.phase_since = ph, time.time()
        txt = self.phase_text(ph)
        if r and r.awaiting: txt = f"Waiting for your confirmation: {r.awaiting}"
        elif r and r.paused and run: txt = "Paused - press F8 or Resume"
        self.l_phase.setText(txt)
        step = ({"wait_a": 0, "a_start": 0, "to_b": 1, "b_start": 2, "wait_b": 2, "to_a": 3} if two else {"wait_a": 0, "a_change": 0, "to_b": 1}).get(ph, -1)
        self.steps.set_active(step)
        frac = ({"wait_a": 0.0, "to_b": 0.25, "b_start": 0.4, "wait_b": 0.5, "to_a": 0.75, "a_start": 0.9, "finished": 1.0} if two
                else {"wait_a": 0.0, "to_b": 0.5, "a_change": 0.85, "finished": 1.0})
        if r and run and ph in frac:
            n = max(1, r.cfg["safety"]["max_rounds"]); self.m_round.set_value(((r.round - 1) + frac[ph]) / n * 100); self.l_round.setText(f"Round {r.round} / {n}")
        elif not run: self.l_round.setText("Dry-run: no rounds" if self.mode == "dry-run" else "-")
        lim = {"wait_a": "a_timeout_s", "wait_b": "b_timeout_s", "b_start": "busy_start_timeout_s", "a_start": "busy_start_timeout_s", "a_change": "a_timeout_s"}.get(ph)
        if r and run and lim:
            el, tot = time.time() - self.phase_since, r.w.get(lim, 1800); self.m_wait.set_value(el / tot * 100); self.l_wait.setText(f"{self.fmt(el)} / {self.fmt(tot)}")
        else: self.m_wait.set_value(0); self.l_wait.setText("-")
        if r and r.last_saved: self.l_last.setText(os.path.relpath(r.last_saved, self.home) if r.last_saved.startswith(self.home) else r.last_saved)
        self.l_time.setText(f"Running {self.fmt(time.time() - self.started_at)}" if run else "")
        self.refresh_buttons()

    @staticmethod
    def fmt(s):
        s = int(s); h, m, s = s // 3600, s % 3600 // 60, s % 60
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), BG)

    def closeEvent(self, e):
        if self.running():
            self.ev_stop.set(); self.thread.join(timeout=3)
        e.accept()


def run(args, mode, home):
    try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CopyPasteRelay.App")
    except Exception: pass
    app = QApplication(sys.argv[:1]); app.setStyleSheet(QSS); app.setFont(font("Segoe UI", 9.5))
    ico = res("assets", "relay_icon.ico")
    if os.path.exists(ico): app.setWindowIcon(QIcon(ico))
    win = Window(args, mode, home); win.show(); dark_title_bar(win)
    tab = int(os.environ.get("CPR_TAB", "0"))  # dev aids for screenshots
    if tab: win.tabs.cur = tab; win.tabs.update(); win.stack.setCurrentIndex(tab)
    dlg = os.environ.get("CPR_DIALOG", "")
    if dlg:
        def open_dlg():
            if dlg == "editor": d = ProfileEditor(win, home, win.profile, False)
            elif dlg == "picker": d = WindowPicker(win)
            else:
                ro = os.environ.get("CPR_ROLE", "b"); f = detect.find_window(win.profile[ro]["window"])
                d = ProbeDialog(win, f[0], f[1], win.profile[ro])
            d.show(); QTimer.singleShot(int(float(os.environ.get("CPR_DIALOG_WAIT", "4")) * 1000), lambda: (d.grab().save(args.screenshot.replace(".png", f"_{dlg}.png")), d.close()))
        QTimer.singleShot(300, open_dlg)
    if args.screenshot:
        def shot():
            win.grab().save(args.screenshot); win.log.info("screenshot saved: %s", args.screenshot); app.quit()
        QTimer.singleShot(int((args.seconds or 6) * 1000), shot)
    sys.exit(app.exec())

