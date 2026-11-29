"""Navy / gold theme and the custom widgets used by the GUI. Every widget here is keyboard reachable,
draws a visible focus ring and has an accessible name.
Colours: bg (0,11,33), panel (4,18,48), card (8,24,58), gold (201,162,89), gold-hi (230,200,130), text (225,215,195),
muted (150,158,175), border (40,70,110), input border #6F8FB8 (>= 3:1 on navy); Segoe UI / Georgia / Cascadia Mono."""
import ctypes, os, re, sys
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFrame, QLabel,
                               QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QWidget)

BG, PANEL, CARD = QColor(0, 11, 33), QColor(4, 18, 48), QColor(8, 24, 58)
GOLD, GOLD_HI, GOLD_LO = QColor(201, 162, 89), QColor(230, 200, 130), QColor(150, 116, 60)
TEXT, MUTED, BORDER = QColor(225, 215, 195), QColor(150, 158, 175), QColor(40, 70, 110)
INPUT_BORDER = QColor(111, 143, 184)
GREEN, RED, BLUE_A, BLUE_B = QColor(120, 220, 140), QColor(240, 120, 110), QColor(70, 130, 200), QColor(120, 185, 245)
DANGER, DANGER_HI = QColor(196, 62, 52), QColor(226, 88, 76)
INK = QColor(20, 16, 8)
SCALE = [1.0]          # text size (Settings > Display), applied at start-up
HOME = [os.path.dirname(os.path.abspath(__file__))]


def c(color, a=255):
    q = QColor(color); q.setAlpha(a); return q


def font(family="Segoe UI", pt=10.5, bold=False):
    f = QFont(family, 1); f.setPointSizeF(pt * SCALE[0]); f.setBold(bold); return f


def res(*parts):
    base = getattr(sys, "_MEIPASS", HOME[0])
    return os.path.join(base, *parts)


def rounded(rect, r):
    p = QPainterPath(); p.addRoundedRect(QRectF(rect), r, r); return p


def plain(text):
    """Accessible name for a label that starts with an icon glyph ('▶  Start' -> 'Start')."""
    return re.sub(r"^[^\w(]+", "", text.replace("&", "")).strip()


def announce(widget, text=None):
    """Tell screen readers that a status changed (live region / alert)."""
    try:
        from PySide6.QtGui import QAccessible, QAccessibleEvent
        if text is not None:
            widget.setAccessibleName(text)
        QAccessible.updateAccessibility(QAccessibleEvent(widget, QAccessible.Event.Alert))
    except Exception:
        pass


def focus_ring(p, rect, radius=7):
    p.setPen(QPen(GOLD_HI, 2)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(rect).adjusted(1, 1, -1, -1), radius, radius)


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
    """Gold button: filled (primary), outline, or danger (red filled). Focusable (Tab / Space / Enter) with a
    gold focus ring; '&' in the text gives an Alt+letter shortcut."""
    def __init__(self, text, filled=False, w=None, h=34, kind=None, tip=""):
        super().__init__(text); self.kind = kind or ("filled" if filled else "outline"); self._hover = False
        self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(int(h * min(SCALE[0], 1.4))); self.setFont(font("Segoe UI Semibold", 10.5, True))
        if w: self.setMinimumWidth(int(w * SCALE[0]))
        self.setFocusPolicy(Qt.StrongFocus); self.setAccessibleName(plain(text))
        if tip: self.setToolTip(tip)

    @property
    def filled(self): return self.kind == "filled"

    @filled.setter
    def filled(self, v): self.kind = "filled" if v else "outline"

    def setText(self, t):
        super().setText(t); self.setAccessibleName(plain(t)); self.updateGeometry()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(fm.horizontalAdvance(self.text().replace("&", "")) + 32, self.minimumHeight())

    def enterEvent(self, e): self._hover = True; self.update()
    def leaveEvent(self, e): self._hover = False; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3.5, 3.5, self.width() - 7.5, self.height() - 7.5); path = rounded(r, 6)
        en, down, hov = self.isEnabled(), self.isDown(), self._hover
        if self.kind == "danger" and en:
            top = DANGER if down else DANGER_HI if hov else QColor(214, 74, 62)
            g = QLinearGradient(0, 0, 0, self.height()); g.setColorAt(0, top); g.setColorAt(1, DANGER); p.fillPath(path, g)
            fg = QColor(255, 255, 255)
        elif self.kind == "filled" and en:
            top = GOLD if down else GOLD_HI if hov else QColor(214, 178, 108)
            bot = QColor(170, 134, 70) if down else GOLD
            g = QLinearGradient(0, 0, 0, self.height()); g.setColorAt(0, top); g.setColorAt(1, bot); p.fillPath(path, g)
            fg = INK
        else:
            fill = c(GOLD, 40) if (en and down) else c(GOLD, 26) if (en and hov) else QColor(6, 20, 52)
            p.fillPath(path, fill)
            border = QColor(112, 104, 88) if not en else GOLD_HI if hov else c(GOLD, 200)   # disabled outline stays >= 3:1
            p.setPen(QPen(border, 1, Qt.DashLine if not en else Qt.SolidLine)); p.drawPath(path)
            fg = GOLD_HI if en else QColor(150, 142, 126)
        if en:  # glass sheen
            p.setClipPath(path)
            solid = self.kind in ("filled", "danger")
            a = (22 if down else 75 if hov else 55) if solid else (8 if down else 30 if hov else 20)
            g = QLinearGradient(0, 0, 0, r.height() * 0.45); g.setColorAt(0, QColor(255, 255, 255, a)); g.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(r.x(), r.y(), r.width(), r.height() * 0.45), g); p.setClipping(False)
        p.setPen(fg); p.setFont(self.font()); p.drawText(self.rect(), Qt.AlignCenter | Qt.TextShowMnemonic, self.text())
        if self.hasFocus():
            focus_ring(p, self.rect(), 8)


class SegButton(GoldButton):
    """Checkable outline button used as a segmented selector (gold fill when selected). Arrow keys move along."""
    def __init__(self, text, w=110, tip=""):
        super().__init__(text, False, w, 34, tip=tip); self.setCheckable(True)

    def paintEvent(self, ev):
        if not self.isChecked():
            return super().paintEvent(ev)
        k = self.kind; self.kind = "filled"; super().paintEvent(ev); self.kind = k

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            sib = [w for w in self.parent().findChildren(SegButton) if w.group == self.group and w.isVisible()] if getattr(self, "group", None) else []
            if sib:
                i = sib.index(self) + (1 if e.key() == Qt.Key_Right else -1)
                if 0 <= i < len(sib):
                    sib[i].setFocus(); sib[i].click()
                return
        super().keyPressEvent(e)


class Toggle(QCheckBox):
    """Switch-style checkbox (Space toggles) with a focus ring."""
    def __init__(self, text="", tip=""):
        super().__init__(text); self.setCursor(Qt.PointingHandCursor); self.setFont(font("Segoe UI", 10.5)); self.setMinimumHeight(28)
        self.setFocusPolicy(Qt.StrongFocus)
        if tip: self.setToolTip(tip)

    def sizeHint(self):
        return QSize(52 + QFontMetrics(self.font()).horizontalAdvance(self.text()), 28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pill = QRectF(3, (self.height() - 18) / 2, 34, 18); on = self.isChecked(); en = self.isEnabled()
        p.setBrush(GOLD if on else QColor(6, 20, 52)); p.setPen(QPen(GOLD if on else INPUT_BORDER, 1)); p.drawRoundedRect(pill, 9, 9)
        kx = pill.right() - 16 if on else pill.x() + 2
        p.setBrush(INK if on else QColor(170, 180, 198)); p.setPen(Qt.NoPen); p.drawEllipse(QRectF(kx, pill.y() + 2, 14, 14))
        if self.hasFocus():
            focus_ring(p, pill.adjusted(-3, -3, 3, 3), 12)
        p.setPen(TEXT if en else MUTED); p.setFont(self.font()); p.drawText(QRectF(46, 0, self.width() - 46, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class Meter(QWidget):
    """Meter bar: inset glass track + gradient fill + sheen. Accessible name carries the value."""
    def __init__(self, a=BLUE_A, b=BLUE_B, name="Progress"):
        super().__init__(); self.a, self.b, self.value, self.name = a, b, 0.0, name; self.setFixedHeight(12)
        self.setAccessibleName(name)

    def set_value(self, v, text=""):
        v = max(0.0, min(100.0, v))
        if abs(v - self.value) > 0.05: self.value = v; self.update()
        self.setAccessibleDescription(text or f"{v:.0f} percent")

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width() - 1, self.height() - 1); rad = r.height() / 2
        p.setBrush(QColor(2, 12, 29)); p.setPen(QPen(QColor(82, 112, 154, 140), 1)); p.drawRoundedRect(r, rad, rad)
        w = (self.width() - 1) * self.value / 100
        if w >= 2:
            fr = QRectF(0, 0, max(w, r.height()), r.height()); path = rounded(fr, rad)
            g = QLinearGradient(0, 0, self.width(), 0); g.setColorAt(0, self.a); g.setColorAt(1, self.b); p.fillPath(path, g)
            p.setClipPath(path); s = QLinearGradient(0, 0, 0, r.height() / 2 + 2); s.setColorAt(0, QColor(255, 255, 255, 70)); s.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(0, 0, self.width(), r.height() / 2), s)


class Pill(QWidget):
    """Window state pill: colour + icon + word, so state is never colour alone."""
    COLORS = {"done": GREEN, "busy": GOLD_HI, "unknown": MUTED, "not_found": RED, "idle": MUTED, "error": RED}
    LABELS = {"done": "\u2713 FINISHED", "busy": "\u25cc WORKING", "unknown": "? UNKNOWN", "not_found": "\u2717 NOT FOUND",
              "idle": "\u2013 NOT WATCHING", "error": "\u2717 ERROR"}

    def __init__(self, who="Window"):
        super().__init__(); self.state, self.who = "idle", who; self.setFixedSize(int(150 * SCALE[0]), int(26 * SCALE[0]))
        self.setAccessibleName(f"{who}: not watching")

    def set_state(self, s):
        if s != self.state:
            self.state = s; self.update()
            self.setAccessibleName(f"{self.who}: " + self.LABELS.get(s, s)[2:].lower())

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); col = self.COLORS.get(self.state, MUTED)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setBrush(c(col, 30)); p.setPen(QPen(c(col, 160), 1)); p.drawRoundedRect(r, 13, 13)
        p.setPen(col); p.setFont(font("Segoe UI Semibold", 8.75, True))
        p.drawText(r, Qt.AlignCenter, self.LABELS.get(self.state, self.state.upper()))


class Steps(QWidget):
    """Loop progress: numbered chips joined by a line; the active one glows gold."""
    def __init__(self):
        super().__init__(); self.active = -1; self.NAMES = ["A", "B"]; self.setFixedHeight(int(62 * SCALE[0]))
        self.setAccessibleName("Loop progress")

    def set_names(self, names):
        self.NAMES = names; self.active = -1; self.update(); self._acc()

    def set_active(self, i):
        if i != self.active: self.active = i; self.update(); self._acc()

    def _acc(self):
        n = len(self.NAMES)
        self.setAccessibleDescription("idle" if self.active < 0 else f"step {self.active + 1} of {n}: {self.NAMES[self.active]}")

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); n = len(self.NAMES); w = self.width() / n
        p.setPen(QPen(BORDER, 2))
        p.drawLine(QPointF(w / 2, 18), QPointF(self.width() - w / 2, 18))
        for i, name in enumerate(self.NAMES):
            cx = w * i + w / 2; on = i == self.active; done = self.active > i
            p.setPen(QPen(GOLD_HI if on else (c(GREEN, 160) if done else INPUT_BORDER), 1.5))
            p.setBrush(GOLD if on else (c(GREEN, 40) if done else CARD))
            p.drawEllipse(QPointF(cx, 18), 13, 13)
            p.setPen(INK if on else (GREEN if done else MUTED)); p.setFont(font("Segoe UI Semibold", 9, True))
            p.drawText(QRectF(cx - 13, 5, 26, 26), Qt.AlignCenter, "\u2713" if done else str(i + 1))
            p.setPen(GOLD_HI if on else (TEXT if done else MUTED)); p.setFont(font("Segoe UI Semibold" if on else "Segoe UI", 9.5, on))
            p.drawText(QRectF(cx - w / 2, 34, w, 24), Qt.AlignCenter, name)


class NumberBox(QDoubleSpinBox):
    """Typed numeric field with arrow-key / wheel steps (replaces the old -/+ stepper)."""
    def __init__(self, lo, hi, val, step=1, decimals=0, suffix="", name=""):
        super().__init__(); self.setRange(lo, hi); self.setSingleStep(step); self.setDecimals(decimals)
        self.setSuffix(suffix); self.setValue(val); self.setMinimumWidth(int(120 * SCALE[0])); self.setKeyboardTracking(False)
        self.setButtonSymbols(QAbstractSpinBox.UpDownArrows); self.setFocusPolicy(Qt.StrongFocus); self.setCorrectionMode(QAbstractSpinBox.CorrectToNearestValue)
        if name: self.setAccessibleName(name)

    def value(self):
        v = super().value(); return int(round(v)) if self.decimals() == 0 else v

    def set(self, v): self.setValue(v)


def lab(text, kind="body", color=TEXT, buddy=None, wrap=False):
    l = QLabel(text); l.setAttribute(Qt.WA_TranslucentBackground)
    l.setFont({"h1": font("Segoe UI Semibold", 15, True), "h2": font("Segoe UI Semibold", 11, True), "body": font("Segoe UI", 10.5),
               "small": font("Segoe UI", 9.75), "mono": font("Cascadia Mono", 10)}[kind])
    l.setStyleSheet(f"color:{color.name()};background:transparent;")
    if buddy is not None: l.setBuddy(buddy)
    if wrap: l.setWordWrap(True)
    return l


def combo(items, cur=0, name=""):
    c_ = QComboBox(); c_.addItems(items); c_.setCurrentIndex(cur)
    if name: c_.setAccessibleName(name)
    return c_


def edit_line(text="", ph="", name="", tip=""):
    e = QLineEdit(text); e.setPlaceholderText(ph)
    if name or ph: e.setAccessibleName(name or ph)
    if tip: e.setToolTip(tip)
    return e


def _arrow(kind, w=10, h=6, color="#C9A259"):
    """Small gold triangle as a PNG for style-sheet arrows (CSS border triangles render as squares on Windows)."""
    import tempfile
    from PySide6.QtGui import QPixmap, QPolygonF
    path = os.path.join(tempfile.gettempdir(), f"cpr_arrow_{kind}_{w}x{h}.png")
    if not os.path.exists(path):
        pm = QPixmap(w * 2, h * 2); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        W, H = w * 2, h * 2
        pts = [QPointF(0, 0), QPointF(W, 0), QPointF(W / 2, H)] if kind == "down" else [QPointF(0, H), QPointF(W, H), QPointF(W / 2, 0)]
        p.drawPolygon(QPolygonF(pts)); p.end()
        pm.save(path)
    return path.replace("\\", "/")


def qss():
    s = SCALE[0]
    up, down = _arrow("up", 8, 5), _arrow("down", 8, 5)
    cdown = _arrow("down", 10, 6)
    return f"""
QWidget{{background:transparent;color:#E1D7C3;}}
QLineEdit,QAbstractSpinBox{{background:#061538;border:1px solid #6F8FB8;border-radius:6px;padding:5px 8px;color:#E1D7C3;selection-background-color:#C9A259;selection-color:#141008;min-height:{int(20 * s)}px;}}
QLineEdit:focus,QAbstractSpinBox:focus,QPlainTextEdit:focus,QComboBox:focus{{border:2px solid #E6C882;}}
QLineEdit:disabled,QAbstractSpinBox:disabled{{color:#8C94A5;border-style:dashed;}}
QAbstractSpinBox::up-button,QAbstractSpinBox::down-button{{width:18px;border:none;background:#0b2350;}}
QAbstractSpinBox::up-arrow{{image:url("{up}");width:8px;height:5px;}}
QAbstractSpinBox::down-arrow{{image:url("{down}");width:8px;height:5px;}}
QPlainTextEdit{{background:#061538;border:1px solid #6F8FB8;border-radius:6px;color:#E1D7C3;padding:6px;}}
QScrollBar:vertical{{background:transparent;width:12px;margin:2px;}}
QScrollBar::handle:vertical{{background:#3A5F92;border-radius:4px;min-height:30px;}}
QScrollBar::handle:vertical:hover{{background:#C9A259;}}
QScrollBar:horizontal{{background:transparent;height:12px;margin:2px;}}
QScrollBar::handle:horizontal{{background:#3A5F92;border-radius:4px;min-width:30px;}}
QScrollBar::add-line,QScrollBar::sub-line{{height:0;width:0;}}
QDialog{{background:#041230;}}
QComboBox{{background:#061538;border:1px solid #6F8FB8;border-radius:6px;padding:4px 10px;color:#E1D7C3;min-height:{int(22 * s)}px;}}
QComboBox:hover{{border-color:#C9A259;}}
QComboBox::drop-down{{border:none;width:24px;}}
QComboBox::down-arrow{{image:url("{cdown}");width:10px;height:6px;margin-right:8px;}}
QComboBox QAbstractItemView{{background:#081A3A;color:#E1D7C3;border:1px solid #C9A259;selection-background-color:#C9A259;selection-color:#141008;outline:0;}}
QTableWidget{{background:#061538;border:1px solid #28466E;border-radius:6px;gridline-color:#0e2552;color:#E1D7C3;selection-background-color:#1c3866;selection-color:#E6C882;alternate-background-color:#071a42;}}
QTableWidget:focus{{border:2px solid #E6C882;}}
QHeaderView::section{{background:#08183A;color:#C9A259;border:none;border-bottom:1px solid #28466E;padding:6px;font-weight:600;}}
QScrollArea{{border:none;background:transparent;}}
QToolTip{{background:#081A3A;color:#E1D7C3;border:1px solid #C9A259;padding:4px;}}
QMessageBox{{background:#041230;}} QMessageBox QLabel{{color:#E1D7C3;}}
QMessageBox QPushButton,QInputDialog QPushButton,QFileDialog QPushButton{{background:#0b2350;border:1px solid #C9A259;border-radius:6px;padding:6px 16px;color:#E6C882;min-width:70px;}}
QMessageBox QPushButton:focus,QInputDialog QPushButton:focus{{border:2px solid #E6C882;}}
QTabWidget::pane{{border:none;}}
QTabBar{{qproperty-drawBase:0;}}
QTabBar::tab{{background:transparent;color:#969EAF;padding:8px 16px;margin-right:6px;border:none;border-bottom:3px solid transparent;font-weight:600;}}
QTabBar::tab:hover{{color:#E6C882;}}
QTabBar::tab:selected{{color:#E1D7C3;border-bottom:3px solid #E6C882;}}
QTabBar::tab:focus{{color:#E6C882;}}
QMenu{{background:#081A3A;color:#E1D7C3;border:1px solid #C9A259;padding:4px;}}
QMenu::item{{padding:6px 22px;}} QMenu::item:selected{{background:#C9A259;color:#141008;}}
QMenu::separator{{height:1px;background:#28466E;margin:4px 8px;}}
QCheckBox:focus{{outline:none;}}
"""


def dark_title_bar(win):
    try:
        hwnd = int(win.winId()); dwm = ctypes.windll.dwmapi
        def setattr_(a, v):
            val = ctypes.c_int(v); dwm.DwmSetWindowAttribute(hwnd, a, ctypes.byref(val), 4)
        setattr_(20, 1); setattr_(35, 48 | (18 << 8) | (4 << 16)); setattr_(36, 225 | (215 << 8) | (195 << 16)); setattr_(33, 2)
    except Exception: pass


def clamp_to_screen(w, width, height, min_w=640, min_h=480):
    """Resize a top-level window to (width, height) but never larger than 92% of the screen it is on."""
    scr = (w.screen() if w.screen() else QGuiApplication.primaryScreen()).availableGeometry()
    width, height = min(width, int(scr.width() * 0.92)), min(height, int(scr.height() * 0.92))
    w.resize(max(width, min(min_w, scr.width())), max(height, min(min_h, scr.height())))


class Dlg(QDialog):
    """Themed dialog base: navy background, dark title bar, resizable, clamped to the screen; Esc closes."""
    def __init__(self, parent, title, w, h):
        super().__init__(parent); self.setWindowTitle(title); self.setSizeGripEnabled(True)
        clamp_to_screen(self, int(w * SCALE[0]), int(h * SCALE[0]))
        ico = res("assets", "relay_icon.ico")
        if os.path.exists(ico): self.setWindowIcon(QIcon(ico))

    def showEvent(self, e):
        super().showEvent(e); dark_title_bar(self)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(4, 18, 48))


def screen_for_native(l, t):
    """The QScreen containing native (physical pixel) point l,t, plus its device pixel ratio."""
    for s in QGuiApplication.screens():
        g, d = s.geometry(), s.devicePixelRatio() or 1.0
        nx, ny = g.x() * d, g.y() * d   # Qt places screens at logical origins that equal native origins / dpr on Windows
        if nx <= l < nx + g.width() * d and ny <= t < ny + g.height() * d:
            return s, d
    s = QGuiApplication.primaryScreen(); return s, s.devicePixelRatio() or 1.0


class Overlay(QWidget):
    """Gold rectangle drawn over the screen to show where a window or element is (click-through).
    Stays until hidden (selection change, Esc, dialog close) unless ms is given."""
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.t = QTimer(self); self.t.setSingleShot(True); self.t.timeout.connect(self.hide)

    def show_rect(self, rect, ms=0):
        l, t, r, b = rect
        if r - l < 2 or b - t < 2: return
        _, dpr = screen_for_native(l, t)
        self.setGeometry(int(l / dpr) - 3, int(t / dpr) - 3, int((r - l) / dpr) + 6, int((b - t) / dpr) + 6)
        self.show(); self.raise_()
        if ms: self.t.start(ms)
        else: self.t.stop()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(GOLD_HI, 3)); p.setBrush(c(GOLD, 40)); p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 4, 4)


def table(cols, widths, name=""):
    t = QTableWidget(0, len(cols)); t.setHorizontalHeaderLabels(cols); t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setAlternatingRowColors(True); t.setShowGrid(False)
    t.setFocusPolicy(Qt.StrongFocus); t.setTabKeyNavigation(False)
    t.horizontalHeader().setStretchLastSection(True); t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter); t.setFont(font("Segoe UI", 10))
    for i, w in enumerate(widths): t.setColumnWidth(i, int(w * SCALE[0]))
    if name: t.setAccessibleName(name)
    return t


def set_row(t, row, vals, data=None, icon=None):
    for i, v in enumerate(vals):
        it = QTableWidgetItem(str(v)); t.setItem(row, i, it); it.setToolTip(str(v))
        if i == 0 and data is not None: it.setData(Qt.UserRole, data)
        if i == 0 and icon is not None: it.setIcon(icon)


def elide(label, text, width=None):
    """Show text in a label, cut with … to fit; the full text goes to the tooltip and accessible description."""
    fm = QFontMetrics(label.font()); w = width or max(label.width(), 120)
    label.setText(fm.elidedText(text, Qt.ElideRight, w)); label.setToolTip(text if len(text) > 0 else ""); label.setAccessibleDescription(text)


def native_point(widget):
    g = widget.mapToGlobal(QPoint(0, 0)); return g.x(), g.y()
