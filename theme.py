"""CPR theme: design tokens (assets/tokens.json), Light / Dark / High contrast modes, and the custom widgets.

How it works
- tokens.json holds named colour roles per mode ("text", "card", "primary", "caution", ...). apply_theme() picks the
  mode (System by default, or Light / Dark; High contrast whenever Windows is in high contrast), fills T with the
  colours, builds the application style sheet from them and repaints every window. Nothing needs a restart.
- Labels carry a "role" property (set_role) that the style sheet colours, so a theme switch recolours them.
  Painted widgets read T when they paint.
- Navy and gold are brand colours: the header mark, the one primary button per view and the run bar only.
  Status colours are only for status and always come with an icon and words.
Every widget here is keyboard reachable, draws a visible focus ring and has an accessible name."""
import ctypes, json, os, re, sys
from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetrics, QGuiApplication, QIcon, QImage, QPainter, QPainterPath,
                           QPalette, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QBoxLayout, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

SCALE = [1.0]          # text size (Settings > Display), applied at start-up
HOME = [os.path.dirname(os.path.abspath(__file__))]
WIN = sys.platform == "win32"


def res(*parts):
    base = getattr(sys, "_MEIPASS", HOME[0])
    return os.path.join(base, *parts)


# ------------------------------------------------------------------ tokens
_TOK = {}


def tokens():
    """The parsed assets/tokens.json (cached)."""
    if not _TOK:
        for base in (getattr(sys, "_MEIPASS", None), HOME[0], os.path.dirname(os.path.abspath(__file__))):
            p = os.path.join(base, "assets", "tokens.json") if base else ""
            if p and os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    _TOK.update(json.load(f))
                break
    return _TOK


T = {}                                     # current colours: role -> "#RRGGBB"
RB = {}                                    # current run bar colours
STATE = {"setting": "system", "mode": "light", "hc": False, "reduce_motion": False, "mica": True}


class _Signals(QObject):
    changed = Signal(str)                  # emitted after every theme change with the mode ("light", "dark", "hc")
    icon = Signal(QIcon)                   # the window / taskbar icon changed (follows the Windows theme)


SIGNALS = None


def signals():
    global SIGNALS
    if SIGNALS is None:
        SIGNALS = _Signals()
    return SIGNALS


class Role:
    """A named colour role. .q() / .name() give the colour of the current theme."""
    __slots__ = ("key",)

    def __init__(self, key): self.key = key
    def q(self): return QColor(T.get(self.key) or tokens()["color"]["light"].get(self.key, "#FF00FF"))
    def name(self): return self.q().name()
    def __repr__(self): return f"Role({self.key})"


TEXT, MUTED, SUBTLE = Role("text"), Role("text2"), Role("text3")
CAUTION, SUCCESS, CRITICAL, INFO, NEUTRAL = Role("caution"), Role("success"), Role("critical"), Role("info"), Role("neutral")
ACCENT, MARK, DISABLED = Role("accent"), Role("mark"), Role("disabled")
TEXT_ROLES = ("text", "text2", "text3", "caution", "success", "critical", "info", "neutral", "accent", "mark", "disabled")
STATUS_BG = {"success": "successBg", "caution": "cautionBg", "critical": "criticalBg", "info": "infoBg", "neutral": "neutralBg"}


def qc(x, a=None):
    """QColor from a Role, a token name, a hex string or a QColor (optionally with alpha 0..255)."""
    if isinstance(x, Role): q = x.q()
    elif isinstance(x, str) and not x.startswith("#"): q = QColor(T.get(x, "#FF00FF"))
    else: q = QColor(x)
    if a is not None: q.setAlpha(a)
    return q


def c(color, a=255):
    return qc(color, a)


def mix(a, b, t):
    a, b = qc(a), qc(b)
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t), int(a.alpha() + (b.alpha() - a.alpha()) * t))


def luminance(col):
    q = qc(col)

    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(q.red()) + 0.7152 * f(q.green()) + 0.0722 * f(q.blue())


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ------------------------------------------------------------------ system settings (Windows; safe defaults elsewhere)
def system_high_contrast():
    if os.environ.get("CPR_FORCE_HC") == "1":
        return True
    if not WIN:
        return False
    try:
        class HC(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwFlags", ctypes.c_uint), ("lpszDefaultScheme", ctypes.c_wchar_p)]
        hc = HC(); hc.cbSize = ctypes.sizeof(HC)
        if ctypes.windll.user32.SystemParametersInfoW(0x0042, hc.cbSize, ctypes.byref(hc), 0):   # SPI_GETHIGHCONTRAST
            return bool(hc.dwFlags & 1)
    except Exception:
        pass
    return False


def _reg_dword(path, name, default):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return int(winreg.QueryValueEx(k, name)[0])
    except Exception:
        return default


_SIM_DARK = [None]      # dev aid (CPR_DEMO=sysswitch): stands in for a Windows light/dark change


def system_dark():
    """True when the system / app colour scheme is dark."""
    if _SIM_DARK[0] is not None: return _SIM_DARK[0]
    try:
        hints = QGuiApplication.styleHints()
        cs = hints.colorScheme()
        if cs == Qt.ColorScheme.Dark: return True
        if cs == Qt.ColorScheme.Light: return False
    except Exception:
        pass
    if WIN:
        return _reg_dword(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 1) == 0
    return False


def system_animations():
    """Windows 'Animation effects' setting (SPI_GETCLIENTAREAANIMATION)."""
    if os.environ.get("CPR_REDUCE_MOTION") == "1": return False
    if not WIN: return True
    try:
        v = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(v), 0): return bool(v.value)
    except Exception:
        pass
    return True


def motion_on():
    return system_animations() and not STATE["reduce_motion"]


def motion_ms(kind="fast"):
    return int(tokens()["motion"][kind]) if motion_on() else 0


def system_colors():
    """Windows system colours by name (used in high contrast)."""
    key = "highContrastWhitePreview" if os.environ.get("CPR_HC_PREVIEW", "").lower() == "white" else "highContrastPreview"
    prev = dict(tokens()["color"][key]); prev.pop("$comment", None)
    if not WIN or not system_high_contrast() or os.environ.get("CPR_FORCE_HC") == "1":
        return prev
    idx = {"Window": 5, "WindowText": 8, "GrayText": 17, "Highlight": 13, "HighlightText": 14, "ButtonFace": 15, "ButtonText": 18, "HotTrack": 26}
    out = {}
    try:
        for n, i in idx.items():
            v = ctypes.windll.user32.GetSysColor(i); out[n] = "#%02X%02X%02X" % (v & 255, (v >> 8) & 255, (v >> 16) & 255)
        return out
    except Exception:
        return prev


def resolve_mode(setting=None):
    setting = (setting or STATE["setting"] or "system").lower()
    env = os.environ.get("CPR_THEME", "").lower()
    if env in ("light", "dark", "hc", "system"): setting = env
    if setting == "hc" or system_high_contrast(): return "hc"
    if setting in ("light", "dark"): return setting
    return "dark" if system_dark() else "light"


def colors_for(mode):
    """Role -> hex for 'light', 'dark' or 'hc'."""
    tk = tokens()["color"]
    if mode == "hc":
        sc = system_colors()
        return {k: sc.get(v, "#FFFFFF") for k, v in tk["highContrast"].items() if not k.startswith("$")}
    return {k: v for k, v in tk[mode].items() if not k.startswith("$")}


def runbar_colors(mode):
    rb = {k: v for k, v in tokens()["runBar"].items() if not k.startswith("$")}
    if mode == "hc":
        h = colors_for("hc")
        rb.update(bg=h["base"], bgAlpha=255, panel=h["base"], card=h["base"], preview=h["base"], previewBorder=h["text"], border=h["text"],
                  text=h["text"], text2=h["text"], gold=h["text"], goldHi=h["text"], onGold=h["onPrimary"],
                  # Stop in high contrast is a ButtonFace button with a ButtonText edge: model the edge as the "fill" for the checks
                  stop=h["criticalStroke"], stopHover=h["criticalStroke"], onStop=h["base"], glassAlpha=0)
    return rb


# ------------------------------------------------------------------ fonts and icons
def _families(kind):
    fam = tokens()["font"]["family"]
    return list(fam.get(kind, fam["ui"]))


def type_font(kind="body"):
    """A font from the type ramp: caption, body, bodyStrong, bodyLarge, subtitle, title, mono."""
    ramp = tokens()["font"]["ramp"]; r = ramp.get(kind, ramp["body"])
    f = QFont(); f.setFamilies(_families("mono" if kind == "mono" else "display" if r["size"] >= 20 else "ui"))
    f.setPixelSize(max(9, round(r["size"] * SCALE[0])))
    f.setWeight(QFont.DemiBold if r["weight"] >= 600 else QFont.Normal)
    return f


def font(family="Segoe UI", pt=10.5, bold=False):
    """Legacy helper: a family hint and a point size -> the nearest house-style font (no Bold; Semibold instead)."""
    mono = any(k in family.lower() for k in ("mono", "consolas", "courier"))
    px = pt * 4 / 3
    f = QFont(); f.setFamilies(_families("mono" if mono else "display" if px >= 20 else "ui"))
    f.setPixelSize(max(9, round(px * SCALE[0])))
    f.setWeight(QFont.DemiBold if (bold or "semibold" in family.lower()) else QFont.Normal)
    return f


# glyph name -> (icon font code point, plain-text fallback)
GLYPHS = {"play": ("\ue768", "\u25b6"), "stop": ("\ue71a", "\u25a0"), "pause": ("\ue769", "\u275a\u275a"), "check": ("\ue73e", "\u2713"),
          "cancel": ("\ue711", "\u2715"), "warning": ("\ue7ba", "\u26a0"), "error": ("\uea39", "\u2717"), "info": ("\ue946", "i"),
          "done": ("\ue930", "\u2713"), "help": ("\ue897", "?"), "more": ("\ue712", "\u22ef"), "settings": ("\ue713", "\u2699"),
          "delete": ("\ue74d", "\u2715"), "refresh": ("\ue72c", "\u21bb"), "folder": ("\ue8b7", "\u25a4"), "copy": ("\ue8c8", "\u29c9"),
          "clock": ("\ue823", "\u25f7"), "sync": ("\ue895", "\u25cc"), "next": ("\ue893", "\u23ed"), "keyboard": ("\ue765", "\u2328"),
          "shield": ("\uea18", "\u25c8"), "eye": ("\ue7b3", "\u25c9"), "color": ("\ue790", "\u25d0"), "font": ("\ue8d2", "A"),
          "edit": ("\ue70f", "\u270e"), "add": ("\ue710", "+"), "window": ("\ue737", "\u25a1"), "lock": ("\ue72e", "\u25a3"),
          "tools": ("\ue90f", "\u2692"), "down": ("\ue70d", "\u25be"), "dot": ("\ue91f", "\u25cf"), "reset": ("\ue777", "\u21ba"),
          "motion": ("\ue916", "\u25b7"), "send": ("\ue724", "\u27a4"), "step": ("\ue72a", "\u00bb")}
_ICON_FAMILY = [None]


def icon_family():
    if _ICON_FAMILY[0] is None:
        have = set(QFontDatabase.families()); _ICON_FAMILY[0] = ""
        for f in _families("icons"):
            if f in have: _ICON_FAMILY[0] = f; break
    return _ICON_FAMILY[0]


def icon_font(px=16):
    f = QFont(icon_family() or "Segoe UI"); f.setPixelSize(max(8, round(px * SCALE[0]))); return f


def glyph(name):
    g = GLYPHS.get(name)
    if not g: return ""
    return g[0] if icon_family() else g[1]


def draw_glyph(p, rect, name, color, px=16, align=Qt.AlignCenter):
    g = glyph(name)
    if not g: return
    p.save(); p.setPen(qc(color)); p.setFont(icon_font(px) if icon_family() else font("Segoe UI", px * 0.75)); p.drawText(rect, align, g); p.restore()


# leading text glyphs used in button labels -> icon names
_LEAD = [("\u25b6", "play"), ("\u25a0", "stop"), ("\u275a\u275a", "pause"), ("\u2713", "check"), ("\u2715", "cancel"), ("\u22ef", "more"),
         ("\u26a0", "warning"), ("\u21bb", "refresh")]


def split_glyph(text):
    t = text.lstrip()
    for g, n in _LEAD:
        if t.startswith(g):
            return n, t[len(g):].strip()
    return None, text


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


def focus_ring(p, rect, radius=4, outer=None, inner=None):
    """House focus ring: 2 px outer ring in the text colour + 1 px inner ring in the surface colour."""
    r = QRectF(rect)
    p.save(); p.setBrush(Qt.NoBrush)
    p.setPen(QPen(qc(outer or "focus"), 2)); p.drawRoundedRect(r.adjusted(1, 1, -1, -1), radius + 1, radius + 1)
    p.setPen(QPen(qc(inner or "base"), 1)); p.drawRoundedRect(r.adjusted(2.5, 2.5, -2.5, -2.5), max(1, radius - 1), max(1, radius - 1))
    p.restore()


# ------------------------------------------------------------------ widgets
class Card(QFrame):
    """In-page card: solid fill + 1 px stroke, 4 px corners. kind 'card' or 'layer'. border = a Role for a status edge."""
    def __init__(self, kind="card", border=None, radius=4):
        super().__init__(); self.kind, self.border, self.radius = kind, border, radius

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius)
        p.fillPath(path, qc(self.kind))
        if self.border is not None:
            p.setPen(QPen(qc(self.border), 1)); p.drawPath(path)
            p.setPen(Qt.NoPen); p.setBrush(qc(self.border)); p.drawRoundedRect(QRectF(0, 0, 4, self.height()), 2, 2)   # status edge
        else:
            p.setPen(QPen(qc("stroke"), 1)); p.drawPath(path)


class Hover:
    """Short hover fade (83 ms) that honours the Windows animation setting."""
    def _hover_init(self):
        self._hv = 0.0; self._anim = QVariantAnimation(self); self._anim.valueChanged.connect(self._hv_set)
        self._anim.setEasingCurve(QEasingCurve(QEasingCurve.OutCubic))

    def _hv_set(self, v): self._hv = float(v); self.update()

    def _hv_to(self, target):
        ms = motion_ms("fast")
        if not ms:
            self._hv = target; self.update(); return
        self._anim.stop(); self._anim.setDuration(ms); self._anim.setStartValue(self._hv); self._anim.setEndValue(float(target)); self._anim.start()


class GoldButton(QPushButton, Hover):
    """Button kinds: 'primary' (brand fill: navy in Light, gold in Dark, Highlight in high contrast; one per view),
    'secondary', 'danger' (critical fill; Stop only, or a destructive action that also asks to confirm), 'subtle'.
    brand=True uses the run bar colours. A leading glyph in the text (▶ ■ ❚❚ ✓ ✕ ⋯) is drawn as an icon.
    Focusable (Tab / Space / Enter) with the house focus ring; '&' in the text gives an Alt+letter shortcut."""
    LEGACY = {"filled": "primary", "outline": "secondary"}

    def __init__(self, text, filled=False, w=None, h=32, kind=None, tip="", brand=False):
        super().__init__(); self._kind = "secondary"; self.kind = kind or ("primary" if filled else "secondary"); self.brand = brand
        self._hover_init(); self.icon_name = None; self.label = ""
        self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(int(max(h, 32) * min(SCALE[0], 1.4))); self.setFont(type_font("body"))
        if w: self.setMinimumWidth(int(w * SCALE[0]))
        self.setFocusPolicy(Qt.StrongFocus); self.setText(text)
        if tip: self.setToolTip(tip)

    @property
    def kind(self): return self._kind

    @kind.setter
    def kind(self, v): self._kind = self.LEGACY.get(v, v)

    @property
    def filled(self): return self._kind == "primary"

    @filled.setter
    def filled(self, v): self._kind = "primary" if v else "secondary"

    def setText(self, t):
        self.icon_name, self.label = split_glyph(t)
        super().setText(t); self.setAccessibleName(plain(t) or self.toolTip() or t); self.updateGeometry()

    def sizeHint(self):
        fm = QFontMetrics(self.font()); tw = fm.horizontalAdvance(self.label.replace("&", ""))
        iw = int(16 * SCALE[0]) + (8 if self.label else 0) if self.icon_name else 0
        return QSize(tw + iw + 28, self.minimumHeight())

    def minimumSizeHint(self): return QSize(min(self.sizeHint().width(), self.minimumWidth() or 10**6), self.minimumHeight())

    def enterEvent(self, e): self._hv_to(1.0)
    def leaveEvent(self, e): self._hv_to(0.0)

    def colors(self):
        """(fill, stroke, text, bottom-stroke) for the current state."""
        en, down, hv = self.isEnabled(), self.isDown(), self._hv
        hc = STATE["mode"] == "hc"; k = self._kind
        if self.brand and not hc:
            b = RB
            if not en: return qc(b["card"]), qc(b["border"], 120), qc(b["text2"]), None
            if k == "primary": return (qc(b["gold"]) if down else mix(b["gold"], b["goldHi"], hv)), None, qc(b["onGold"]), None
            if k == "danger": return mix(b["stop"], b["stopHover"], hv), None, qc(b["onStop"]), None
            return mix(b["card"], b["panel"], 1.0 if down else 0.0) if not hv else mix(b["card"], b["cardHover"], hv), mix(b["border"], b["goldHi"], hv), qc(b["text"]), None
        if not en:
            if hc: return qc("base"), qc("disabled"), qc("disabled"), None          # GrayText on Window with a dashed edge (see paintEvent)
            return qc("disabledFill"), qc("stroke"), qc("disabled"), None
        if hc:
            if k == "primary": return qc("primary"), qc("onPrimary") if (hv or down) else None, qc("onPrimary"), None
            if k == "danger": return qc("primary"), qc("text"), qc("onPrimary"), None      # Stop: Highlight fill + a WindowText edge
            return qc("base"), qc("primary") if (hv or down) else qc("text"), qc("text"), None
        if k == "primary":
            if down: return qc("primaryPressed"), None, qc("onPrimary"), None
            if STATE["mode"] == "light":
                return qc("primary"), None, qc("onPrimary"), (qc("primaryHoverStroke", int(255 * hv)) if hv > 0.01 else None)
            return mix("primary", "primaryHover", hv), None, qc("onPrimary"), None
        if k == "danger":
            if down: return mix("criticalFill", "#000000", 0.15), qc("criticalStroke"), qc("onCritical"), None
            return mix("criticalFill", "criticalFillHover", hv), qc("criticalStroke"), qc("onCritical"), None
        if k == "subtle":
            return (qc("cardPressed") if down else qc("cardHover", int(255 * hv))), None, qc("text"), None
        return (qc("cardPressed") if down else mix("card", "cardHover", hv)), qc("strokeStrong"), qc("text"), None

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6); path = rounded(r.adjusted(0.5, 0.5, -0.5, -0.5), 4)
        fill, stroke, fg, bottom = self.colors()
        p.fillPath(path, fill)
        if stroke is not None:
            hc = STATE["mode"] == "hc"; hc2 = hc and (self._hv > 0.5 or self.isDown() or (self._kind == "danger" and self.isEnabled()))
            pen = QPen(stroke, 2 if hc2 else 1)
            if hc and not self.isEnabled(): pen.setStyle(Qt.DashLine)           # high contrast: disabled buttons get a dashed edge
            p.setPen(pen); p.drawPath(path)
        if bottom is not None:
            p.save(); p.setClipPath(path); p.fillRect(QRectF(r.x(), r.bottom() - 2, r.width(), 2), bottom); p.restore()
        p.setPen(fg); p.setFont(self.font()); fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(self.label.replace("&", "")); isz = int(16 * SCALE[0]) if self.icon_name else 0
        gap = 8 if (self.icon_name and self.label) else 0; total = tw + isz + gap; x = (self.width() - total) / 2
        if self.icon_name:
            draw_glyph(p, QRectF(x, 0, isz, self.height()), self.icon_name, fg, 14)
        if self.label:
            p.setPen(fg); p.drawText(QRectF(x + isz + gap, 0, tw + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextShowMnemonic, self.label)
        if self.hasFocus():
            if self.brand and STATE["mode"] != "hc": focus_ring(p, self.rect(), 4, RB["goldHi"], RB["bg"])
            else: focus_ring(p, self.rect(), 4)


Button = GoldButton


class SegButton(GoldButton):
    """Checkable option in a small group (like a radio group): the chosen one shows an accent bar and a check.
    Arrow keys move along the group."""
    def __init__(self, text, w=110, tip=""):
        super().__init__(text, False, w, 32, tip=tip); self.setCheckable(True)

    def sizeHint(self):
        s = super().sizeHint(); return QSize(s.width() + 4 + int(18 * SCALE[0]), s.height())     # room for the check when selected

    def paintEvent(self, ev):
        if not self.isChecked():
            return super().paintEvent(ev)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6); path = rounded(r.adjusted(0.5, 0.5, -0.5, -0.5), 4)
        en = self.isEnabled(); hc = STATE["mode"] == "hc"
        # selected = a quiet outline in the accent, an accent bar and a check; never the filled primary (Start is the one primary)
        acc = qc("selection" if hc else "accent") if en else qc("disabled")
        p.fillPath(path, qc("base") if hc else mix("card", "cardHover", self._hv))
        pen = QPen(acc, 2 if hc else 1)
        if hc and not en: pen.setStyle(Qt.DashLine)
        p.setPen(pen); p.drawPath(path)
        p.setPen(Qt.NoPen); p.setBrush(acc)
        bw = min(24, r.width() / 3); p.drawRoundedRect(QRectF(r.center().x() - bw / 2, r.bottom() - 3, bw, 3), 1.5, 1.5)
        fg = qc("text") if en else qc("disabled")
        f = QFont(self.font()); f.setWeight(QFont.DemiBold); fm = QFontMetrics(f)
        isz = int(12 * SCALE[0]); tw = fm.horizontalAdvance(self.label.replace("&", "")); x = r.x() + (r.width() - tw - isz - 6) / 2
        draw_glyph(p, QRectF(x, r.y(), isz, r.height() - 2), "check", acc if en else fg, 11)
        p.setPen(fg); p.setFont(f)
        p.drawText(QRectF(x + isz + 6, r.y(), tw + 2, r.height() - 2), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextShowMnemonic, self.label)
        if self.hasFocus(): focus_ring(p, self.rect(), 4)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            sib = [w for w in self.parent().findChildren(SegButton) if w.group == self.group and w.isVisible()] if getattr(self, "group", None) else []
            if sib:
                i = sib.index(self) + (1 if e.key() == Qt.Key_Right else -1)
                if 0 <= i < len(sib):
                    sib[i].setFocus(); sib[i].click()
                return
        super().keyPressEvent(e)


class Toggle(QCheckBox, Hover):
    """Toggle switch (Space toggles) with the house focus ring and Windows-style On / Off text beside the switch.
    Optional text (the description) is drawn to the right of the On / Off word."""
    def __init__(self, text="", tip="", on_text="On", off_text="Off"):
        super().__init__(text); self._hover_init(); self.setCursor(Qt.PointingHandCursor); self.setFont(type_font("body"))
        self.on_text, self.off_text = on_text, off_text
        self.setMinimumHeight(int(32 * min(SCALE[0], 1.4))); self.setFocusPolicy(Qt.StrongFocus)
        if tip: self.setToolTip(tip)
        if text: self.setAccessibleName(plain(text))

    def _state_w(self):
        fm = QFontMetrics(self.font()); return max(fm.horizontalAdvance(self.on_text), fm.horizontalAdvance(self.off_text))

    def _tx(self):
        """x where the description starts (after the switch and the On / Off word)."""
        return 52 + self._state_w() + 16

    def sizeHint(self):
        if not self.text(): return QSize(52 + self._state_w() + 4, self.minimumHeight())
        return QSize(self._tx() + QFontMetrics(self.font()).horizontalAdvance(self.text()), self.minimumHeight())

    def hasHeightForWidth(self): return bool(self.text())

    def heightForWidth(self, w):
        if not self.text(): return self.minimumHeight()
        fm = QFontMetrics(self.font()); br = fm.boundingRect(0, 0, max(40, w - self._tx()), 10000, Qt.TextWordWrap, self.text())
        return max(self.minimumHeight(), br.height() + 10)

    def minimumSizeHint(self): return QSize((self._tx() + 80) if self.text() else (52 + self._state_w() + 4), self.minimumHeight())

    def hitButton(self, pos): return self.rect().contains(pos)
    def enterEvent(self, e): self._hv_to(1.0)
    def leaveEvent(self, e): self._hv_to(0.0)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        th = 20; pill = QRectF(4, (min(self.height(), self.minimumHeight()) - th) / 2, 40, th); on = self.isChecked(); en = self.isEnabled()
        if not en:
            p.setBrush(qc("disabledFill") if not on else qc("disabled")); p.setPen(QPen(qc("disabled"), 1))
            knob = qc("disabled") if not on else qc("base")
        elif on:
            p.setBrush(mix("accent", "primaryHover", self._hv * 0.6) if STATE["mode"] != "hc" else qc("accent")); p.setPen(QPen(qc("accent"), 1)); knob = qc("onAccent")
        else:
            p.setBrush(mix("input", "cardHover", self._hv)); p.setPen(QPen(qc("strokeStrong"), 1)); knob = qc("text2")
        p.drawRoundedRect(pill, th / 2, th / 2)
        ks = 12 + (2 if self._hv > 0.5 and en else 0); kx = pill.right() - 4 - ks if on else pill.x() + 4
        p.setBrush(knob); p.setPen(Qt.NoPen); p.drawEllipse(QRectF(kx, pill.center().y() - ks / 2, ks, ks))
        if self.hasFocus():
            focus_ring(p, pill.adjusted(-3, -3, 3, 3), th / 2 + 2)
        p.setPen(qc("text") if en else qc("disabled")); p.setFont(self.font())
        p.drawText(QRectF(52, 0, self._state_w() + 4, min(self.height(), self.minimumHeight())), Qt.AlignVCenter | Qt.AlignLeft,
                   self.on_text if on else self.off_text)
        if self.text():
            p.setPen(qc("text") if en else qc("disabled"))
            p.drawText(QRectF(self._tx(), 0, self.width() - self._tx(), self.height()), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap, self.text())


class Meter(QWidget):
    """Thin progress bar (accent fill on a divider track). Accessible name carries the value."""
    def __init__(self, a=None, b=None, name="Progress"):
        super().__init__(); self.value, self.name = 0.0, name; self.setFixedHeight(8); self.setAccessibleName(name)

    def set_value(self, v, text=""):
        v = max(0.0, min(100.0, v))
        if abs(v - self.value) > 0.05: self.value = v; self.update()
        self.setAccessibleDescription(text or f"{v:.0f} percent")

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        y = (self.height() - 4) / 2; r = QRectF(0, y, self.width(), 4)
        p.setPen(Qt.NoPen); p.setBrush(qc("strokeStrong") if STATE["mode"] == "hc" else qc("divider")); p.drawRoundedRect(QRectF(0, y + 1.5, self.width(), 1), 0.5, 0.5)
        w = self.width() * self.value / 100
        if w >= 1:
            p.setBrush(qc("accent")); p.drawRoundedRect(QRectF(0, r.y(), max(w, 4), 4), 2, 2)


class Pill(QWidget):
    """Window state pill: status colour + icon + word, so state is never colour alone."""
    STATES = {"done": ("success", "done", "Finished"), "busy": ("caution", "sync", "Working"), "unknown": ("neutral", "help", "Unknown"),
              "not_found": ("critical", "error", "Not found"), "idle": ("neutral", "dot", "Not watching"), "error": ("critical", "error", "Error")}

    def __init__(self, who="Window"):
        super().__init__(); self.state, self.who = "idle", who
        self.setFixedSize(int(132 * SCALE[0]), int(24 * SCALE[0])); self.setAccessibleName(f"{who}: not watching")

    def set_state(self, s):
        if s != self.state:
            self.state = s; self.update()
            self.setAccessibleName(f"{self.who}: " + self.STATES.get(s, ("", "", s))[2].lower())

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        role, ic, word = self.STATES.get(self.state, ("neutral", "help", self.state))
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setBrush(qc(STATUS_BG[role])); p.setPen(QPen(qc(role) if STATE["mode"] == "hc" else qc(role, 90), 1)); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        f = type_font("caption"); f.setWeight(QFont.DemiBold); fm = QFontMetrics(f); isz = int(12 * SCALE[0])
        tw = fm.horizontalAdvance(word); x = (self.width() - tw - isz - 6) / 2
        draw_glyph(p, QRectF(x, 0, isz, self.height()), ic, role, 11)
        p.setPen(qc(role)); p.setFont(f); p.drawText(QRectF(x + isz + 6, 0, tw + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft, word)


class Steps(QWidget):
    """Loop progress: numbered chips joined by a line. Done = success + check, current = caution (busy), others neutral."""
    def __init__(self):
        super().__init__(); self.active = -1; self.NAMES = ["A", "B"]; self.setFixedHeight(int(60 * SCALE[0]))
        self.setAccessibleName("Loop progress")

    def set_names(self, names):
        self.NAMES = names; self.active = -1; self.update(); self._acc()

    def set_active(self, i):
        if i != self.active: self.active = i; self.update(); self._acc()

    def _acc(self):
        n = len(self.NAMES)
        self.setAccessibleDescription("idle" if self.active < 0 else f"step {self.active + 1} of {n}: {self.NAMES[self.active]}")

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); n = len(self.NAMES); w = self.width() / n; cy = 16 * SCALE[0]; rad = 12 * SCALE[0]
        p.setPen(QPen(qc("strokeStrong") if STATE["mode"] == "hc" else qc("divider"), 2))
        p.drawLine(QPointF(w / 2, cy), QPointF(self.width() - w / 2, cy))
        cap = type_font("caption"); strong = type_font("caption"); strong.setWeight(QFont.DemiBold)
        for i, name in enumerate(self.NAMES):
            cx = w * i + w / 2; on = i == self.active; done = self.active > i
            role = "caution" if on else "success" if done else None
            if role:
                p.setPen(QPen(qc(role), 2 if on else 1)); p.setBrush(qc(STATUS_BG[role]))
            else:
                p.setPen(QPen(qc("strokeStrong"), 1)); p.setBrush(qc("card"))
            p.drawEllipse(QPointF(cx, cy), rad, rad)
            box = QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad)
            if done: draw_glyph(p, box, "check", role, 11)
            elif on: draw_glyph(p, box, "sync", role, 11)
            else:
                p.setPen(qc("text2")); p.setFont(strong); p.drawText(box, Qt.AlignCenter, str(i + 1))
            p.setPen(qc("text") if (on or done) else qc("text2")); p.setFont(strong if on else cap)
            p.drawText(QRectF(cx - w / 2 + 2, cy + rad + 4, w - 4, 20 * SCALE[0]), Qt.AlignCenter, name)


class NumberBox(QDoubleSpinBox):
    """Typed numeric field with arrow-key / wheel steps."""
    def __init__(self, lo, hi, val, step=1, decimals=0, suffix="", name=""):
        super().__init__(); self.setRange(lo, hi); self.setSingleStep(step); self.setDecimals(decimals)
        self.setSuffix(suffix); self.setValue(val); self.setMinimumWidth(int(120 * SCALE[0])); self.setKeyboardTracking(False)
        self.setButtonSymbols(QAbstractSpinBox.UpDownArrows); self.setFocusPolicy(Qt.StrongFocus); self.setCorrectionMode(QAbstractSpinBox.CorrectToNearestValue)
        if name: self.setAccessibleName(name)

    def value(self):
        v = super().value(); return int(round(v)) if self.decimals() == 0 else v

    def set(self, v): self.setValue(v)


def set_role(w, role):
    """Colour a label by role (re-applied automatically when the theme changes)."""
    key = role.key if isinstance(role, Role) else str(role)
    if w.property("role") != key:
        w.setProperty("role", key); w.style().unpolish(w); w.style().polish(w); w.update()


LAB_KINDS = {"h1": "subtitle", "title": "title", "h2": "bodyStrong", "body": "body", "strong": "bodyStrong", "small": "caption",
             "caption": "caption", "mono": "mono", "large": "bodyLarge", "subtitle": "subtitle"}


def lab(text, kind="body", color=TEXT, buddy=None, wrap=False):
    l = QLabel(text); l.setAttribute(Qt.WA_TranslucentBackground)
    l.setFont(type_font(LAB_KINDS.get(kind, "body"))); set_role(l, color)
    if buddy is not None: l.setBuddy(buddy)
    if wrap: l.setWordWrap(True)
    return l


class ElideLabel(QLabel):
    """One-line label that never clips mid-word: it cuts with … to its width and puts the full text in the tooltip."""
    def __init__(self, text="", kind="body", color=TEXT):
        super().__init__(); self._full = ""; self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFont(type_font(LAB_KINDS.get(kind, "body"))); set_role(self, color)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred); self.setText(text)

    def setText(self, t):
        self._full = t or ""; self.setAccessibleDescription(self._full); self._elide()

    def full_text(self): return self._full

    def _elide(self):
        el = QFontMetrics(self.font()).elidedText(self._full, Qt.ElideRight, max(10, self.width()))
        QLabel.setText(self, el); self.setToolTip(self._full if el != self._full else "")

    def resizeEvent(self, e):
        super().resizeEvent(e); self._elide()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.FontChange: self._elide()

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self._full) + 4, super().sizeHint().height())

    def minimumSizeHint(self):
        return QSize(int(60 * SCALE[0]), super().minimumSizeHint().height())


def preview_label(text=""):
    """Boxed mono text (a text preview); colours come from the style sheet (box="preview")."""
    l = QLabel(text); l.setFont(type_font("mono")); l.setWordWrap(True); l.setProperty("box", "preview"); l.setAttribute(Qt.WA_StyledBackground, True)
    set_role(l, TEXT); l.setAlignment(Qt.AlignTop | Qt.AlignLeft); return l


class IconLabel(QLabel):
    """A glyph from the icon font, coloured by role."""
    def __init__(self, name, role=MUTED, px=20):
        super().__init__(); self.name, self.role, self.px = name, role, px
        self.setFixedSize(int((px + 4) * SCALE[0]), int((px + 4) * SCALE[0])); self.setAccessibleName("")

    def set_icon(self, name, role=None):
        self.name = name; self.role = role or self.role; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); draw_glyph(p, QRectF(self.rect()), self.name, self.role, self.px)


# ------------------------------------------------------------------ logo: themed variants of assets/relay_logo.jpg
# Made by tools/make_logo_variants.py (same design, recoloured): gold on navy for Dark (and the navy run bar), navy with
# dark-gold accents for Light, and a one-colour mask that is tinted with the system text colour in high contrast.
LOGO_FILES = {"light": "logo_light.png", "dark": "logo_dark.png", "hc": "logo_mono.png"}
_LOGO_CACHE = {}


def logo_variant(mode=None, brand=False):
    """Which logo to show: 'light', 'dark' or 'hc'. brand=True is the navy run bar, which uses the dark logo."""
    mode = mode or STATE.get("mode") or "dark"
    if mode == "hc": return "hc"
    return "dark" if brand else ("light" if mode == "light" else "dark")


def _logo_image(variant):
    img = _LOGO_CACHE.get(("src", variant))
    if img is None:
        img = QImage(res("assets", LOGO_FILES[variant]))
        if img.isNull(): img = QImage(res("assets", "relay_logo_header.png"))
        img = img.convertToFormat(QImage.Format_ARGB32_Premultiplied); _LOGO_CACHE[("src", variant)] = img
    return img


def logo_pixmap(px, mode=None, brand=False, color=None, dpr=1.0):
    """The logo for the current theme at px x px (logical); high contrast is tinted with color (default: the text colour)."""
    v = logo_variant(mode, brand)
    col = QColor(color if color is not None else (RB.get("text") if brand else None) or T.get("text", "#FFFFFF")) if v == "hc" else None
    key = (v, int(px), col.name() if col is not None else "", round(float(dpr), 2))
    pm = _LOGO_CACHE.get(key)
    if pm is None:
        n = max(1, int(round(px * dpr)))
        img = _logo_image(v).scaled(n, n, Qt.KeepAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        if col is not None:
            p = QPainter(img); p.setCompositionMode(QPainter.CompositionMode_SourceIn); p.fillRect(img.rect(), col); p.end()
        pm = QPixmap.fromImage(img); pm.setDevicePixelRatio(dpr); _LOGO_CACHE[key] = pm
    return pm


class LogoMark(QWidget):
    """The CPR logo; repaints with the variant for the current theme, so it swaps live. Optional click (run bar)."""
    clicked = Signal()

    def __init__(self, px=40, brand=False, clickable=False, tip=""):
        super().__init__(); self.px, self.brand, self.clickable = px, brand, clickable
        n = int(px * SCALE[0]); self.setFixedSize(n, n); self.setAccessibleName("CPR logo")
        if clickable: self.setCursor(Qt.PointingHandCursor)
        if tip: self.setToolTip(tip)

    def variant(self): return logo_variant(None, self.brand)

    def mousePressEvent(self, e):
        if self.clickable and e.button() == Qt.LeftButton: self.clicked.emit(); e.accept()
        else: super().mousePressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, logo_pixmap(self.width(), None, self.brand, dpr=self.devicePixelRatioF()))


def taskbar_light():
    """Windows taskbar / Start colour: True when light (SystemUsesLightTheme)."""
    return WIN and _reg_dword(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "SystemUsesLightTheme", 0) == 1


def app_icon():
    """Window / taskbar icon that follows the Windows theme (light or dark taskbar, high contrast in its text colour).
    The exe icon (relay_icon.ico) never changes."""
    mode = "hc" if STATE.get("hc") else ("light" if taskbar_light() else "dark")
    ic = QIcon()
    for n in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        ic.addPixmap(logo_pixmap(n, mode))
    return ic


def apply_app_icon(app=None):
    app = app or QApplication.instance()
    if app is None: return
    ic = app_icon(); app.setWindowIcon(ic)
    for w in app.topLevelWidgets():
        if w.isWindow(): w.setWindowIcon(ic)
    signals().icon.emit(ic)


class InfoBar(QFrame):
    """Inline message bar: severity colour + icon + title + message (+ optional action buttons)."""
    SEV = {"info": ("info", "info"), "success": ("success", "done"), "warning": ("caution", "warning"), "error": ("critical", "error")}

    def __init__(self, severity="info", title="", message="", closable=False):
        super().__init__(); self.sev = severity
        h = QHBoxLayout(self); h.setContentsMargins(16, 10, 12, 10); h.setSpacing(12)
        self.ic = IconLabel(self.SEV[severity][1], Role(self.SEV[severity][0]), 16); h.addWidget(self.ic, 0, Qt.AlignTop)
        tv = QVBoxLayout(); tv.setSpacing(2)
        self.l_title = lab(title, "strong", TEXT, wrap=True); self.l_msg = lab(message, "body", TEXT, wrap=True)
        tv.addWidget(self.l_title); tv.addWidget(self.l_msg); self.l_title.setVisible(bool(title)); self.l_msg.setVisible(bool(message))
        h.addLayout(tv, 1); self.actions = QHBoxLayout(); self.actions.setSpacing(8); h.addLayout(self.actions)
        if closable:
            x = GoldButton("\u2715", False, 32, 32, kind="subtle", tip="Close"); x.setAccessibleName("Close"); x.clicked.connect(self.hide); h.addWidget(x, 0, Qt.AlignTop)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

    def set(self, severity=None, title=None, message=None):
        if severity: self.sev = severity; self.ic.set_icon(self.SEV[severity][1], Role(self.SEV[severity][0]))
        if title is not None: self.l_title.setText(title); self.l_title.setVisible(bool(title))
        if message is not None: self.l_msg.setText(message); self.l_msg.setVisible(bool(message))
        self.setAccessibleName(((title or "") + " " + (message or "")).strip()); self.update()

    def add_action(self, btn): self.actions.addWidget(btn); return btn

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); role = self.SEV[self.sev][0]
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4)
        p.fillPath(path, qc(STATUS_BG[role])); p.setPen(QPen(qc(role) if STATE["mode"] == "hc" else qc("stroke"), 1)); p.drawPath(path)


class SettingsCard(QFrame):
    """Settings row: icon, title, description (secondary), control on the right. Below 560 px the control moves under the text."""
    def __init__(self, icon, title, desc="", control=None, buddy=True):
        super().__init__(); self.setObjectName("settingsCard")
        self.box = QBoxLayout(QBoxLayout.LeftToRight, self); self.box.setContentsMargins(16, 12, 16, 12); self.box.setSpacing(12)
        self.icon = IconLabel(icon, MUTED, 18); self.box.addWidget(self.icon, 0, Qt.AlignVCenter)
        tv = QVBoxLayout(); tv.setSpacing(2)
        self.l_title = lab(title, "body", TEXT, wrap=True); tv.addWidget(self.l_title)
        self.l_desc = lab(desc, "small", MUTED, wrap=True); tv.addWidget(self.l_desc); self.l_desc.setVisible(bool(desc))
        self.box.addLayout(tv, 1); self.text_box = tv
        self.ctl = QHBoxLayout(); self.ctl.setSpacing(8); self.box.addLayout(self.ctl)
        if control is not None:
            self.add(control)
            if buddy: self.l_title.setBuddy(control)
            if not control.accessibleName(): control.setAccessibleName(plain(title))
            if desc and not control.accessibleDescription(): control.setAccessibleDescription(desc)
        self._narrow = None

    def add(self, w, stretch=0):
        if isinstance(w, QWidget): self.ctl.addWidget(w, stretch)
        else: self.ctl.addLayout(w)
        return w

    def resizeEvent(self, e):
        narrow = self.width() < int(560 * SCALE[0])
        if narrow != self._narrow:
            self._narrow = narrow; self.box.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
            self.icon.setVisible(not narrow)
        super().resizeEvent(e)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4); p.fillPath(path, qc("card")); p.setPen(QPen(qc("stroke"), 1)); p.drawPath(path)


class Responsive(QWidget):
    """Lays its parts out side by side, or one under the other when narrower than `below` px (keeps 640 px windows usable)."""
    def __init__(self, parts, below=600, spacing=8):
        super().__init__(); self.below = below
        self.box = QBoxLayout(QBoxLayout.LeftToRight, self); self.box.setContentsMargins(0, 0, 0, 0); self.box.setSpacing(spacing)
        for p_, st in parts:
            if isinstance(p_, QWidget): self.box.addWidget(p_, st)
            else: self.box.addLayout(p_, st)
        self._narrow = None

    def resizeEvent(self, e):
        narrow = self.width() < int(self.below * SCALE[0])
        if narrow != self._narrow:
            self._narrow = narrow; self.box.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        super().resizeEvent(e)

    def minimumSizeHint(self):
        s = super().minimumSizeHint(); return QSize(min(s.width(), 200), s.height())


def section_header(text):
    l = lab(text, "h2", TEXT); l.setContentsMargins(0, 16, 0, 4); return l


def combo(items, cur=0, name=""):
    c_ = QComboBox(); c_.addItems(items); c_.setCurrentIndex(cur)
    if name: c_.setAccessibleName(name)
    return c_


def edit_line(text="", ph="", name="", tip=""):
    e = QLineEdit(text); e.setPlaceholderText(ph)
    if name or ph: e.setAccessibleName(name or ph)
    if tip: e.setToolTip(tip)
    return e


def _arrow(kind, w=10, h=6, color="#1A1A1A"):
    """Small chevron as a PNG for style-sheet arrows (CSS border triangles render as squares on Windows)."""
    import tempfile
    from PySide6.QtGui import QPolygonF
    path = os.path.join(tempfile.gettempdir(), f"cpr_arrow_{kind}_{w}x{h}_{color.lstrip('#')}.png")
    if not os.path.exists(path):
        pm = QPixmap(w * 2, h * 2); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        W, H = w * 2, h * 2
        pts = [QPointF(0, 0), QPointF(W, 0), QPointF(W / 2, H)] if kind == "down" else [QPointF(0, H), QPointF(W, H), QPointF(W / 2, 0)]
        p.drawPolygon(QPolygonF(pts)); p.end()
        pm.save(path)
    return path.replace("\\", "/")


def qss():
    """Application style sheet built from the current colours (T) and the run bar colours (RB)."""
    if not T: T.update(colors_for(STATE["mode"])); RB.update(runbar_colors(STATE["mode"]))
    s = SCALE[0]; t = T; hc = STATE["mode"] == "hc"
    up, down = _arrow("up", 8, 5, t["text2"]), _arrow("down", 8, 5, t["text2"])
    cdown = _arrow("down", 10, 6, t["text2"])
    roles = "\n".join(f'QLabel[role="{k}"]{{color:{t[k]};}}' for k in TEXT_ROLES if k in t)
    rbmap = {"text": "text", "text2": "text2", "text3": "text2", "caution": "goldHi", "success": "goldHi", "critical": "goldHi", "info": "text",
             "neutral": "text2", "accent": "gold", "mark": "goldHi", "disabled": "text2"}
    rbroles = "\n".join(f'QWidget#cprRunBar QLabel[role="{k}"]{{color:{RB[v]};}}' for k, v in rbmap.items())
    focus_w = 2
    return f"""
QWidget{{background:transparent;color:{t['text']};}}
{roles}
QLabel[box="preview"]{{color:{t['text']};background:{t['input']};border:1px solid {t['strokeStrong']};border-radius:4px;padding:8px;}}
QWidget#cprRunBar QLabel[box="preview"]{{color:{RB['text']};background:{RB['preview']};border:1px solid {RB['previewBorder']};border-radius:4px;padding:8px;}}
{rbroles}
QLineEdit,QAbstractSpinBox{{background:{t['input']};border:1px solid {t['strokeStrong']};border-radius:4px;padding:5px 10px;color:{t['text']};selection-background-color:{t['selection']};selection-color:{t['onSelection']};min-height:{int(20 * s)}px;}}
QLineEdit:hover,QAbstractSpinBox:hover,QComboBox:hover,QPlainTextEdit:hover{{background:{t['cardHover'] if not hc else t['input']};}}
QLineEdit:focus,QAbstractSpinBox:focus,QPlainTextEdit:focus,QComboBox:focus{{border:{focus_w}px solid {t['focus']};padding:4px 9px;}}
QPlainTextEdit:focus{{padding:7px;}}
QLineEdit:disabled,QAbstractSpinBox:disabled,QComboBox:disabled,QPlainTextEdit:disabled{{color:{t['disabled']};border:1px solid {t['disabled'] if hc else t['stroke']};background:{t['disabledFill']};}}
QAbstractSpinBox::up-button,QAbstractSpinBox::down-button{{width:20px;border:none;background:transparent;}}
QAbstractSpinBox::up-button:hover,QAbstractSpinBox::down-button:hover{{background:{t['cardHover'] if not hc else t['selection']};}}
QAbstractSpinBox::up-arrow{{image:url("{up}");width:8px;height:5px;}}
QAbstractSpinBox::down-arrow{{image:url("{down}");width:8px;height:5px;}}
QPlainTextEdit{{background:{t['input']};border:1px solid {t['strokeStrong']};border-radius:4px;color:{t['text']};padding:8px;selection-background-color:{t['selection']};selection-color:{t['onSelection']};}}
QScrollBar:vertical{{background:transparent;width:12px;margin:2px;}}
QScrollBar::handle:vertical{{background:{t['scroll']};border-radius:3px;min-height:30px;margin:0 3px;}}
QScrollBar::handle:vertical:hover{{background:{t['text2']};margin:0 1px;}}
QScrollBar:horizontal{{background:transparent;height:12px;margin:2px;}}
QScrollBar::handle:horizontal{{background:{t['scroll']};border-radius:3px;min-width:30px;margin:3px 0;}}
QScrollBar::add-line,QScrollBar::sub-line{{height:0;width:0;}}
QScrollBar::add-page,QScrollBar::sub-page{{background:transparent;}}
QDialog{{background:{t['base']};}}
QComboBox{{background:{t['input']};border:1px solid {t['strokeStrong']};border-radius:4px;padding:4px 10px;color:{t['text']};min-height:{int(22 * s)}px;}}
QComboBox::drop-down{{border:none;width:28px;}}
QComboBox::down-arrow{{image:url("{cdown}");width:10px;height:6px;margin-right:10px;}}
QComboBox QAbstractItemView{{background:{t['overlay']};color:{t['text']};border:1px solid {t['strokeStrong'] if hc else t['stroke']};selection-background-color:{t['selection']};selection-color:{t['onSelection']};outline:0;padding:4px;}}
QTableWidget{{background:{t['card']};border:1px solid {t['stroke'] if not hc else t['text']};border-radius:4px;gridline-color:{t['divider']};color:{t['text']};selection-background-color:{t['selection']};selection-color:{t['onSelection']};alternate-background-color:{t['layer']};}}
QTableWidget:focus{{border:2px solid {t['focus']};}}
QHeaderView::section{{background:{t['layer']};color:{t['text2']};border:none;border-bottom:1px solid {t['divider']};padding:6px 8px;font-weight:600;}}
QScrollArea{{border:none;background:transparent;}}
QScrollArea > QWidget > QWidget{{background:transparent;}}
QToolTip{{background:{t['overlay']};color:{t['text']};border:1px solid {t['strokeStrong'] if hc else t['stroke']};padding:6px 8px;border-radius:4px;}}
QMessageBox{{background:{t['base']};}} QMessageBox QLabel{{color:{t['text']};}}
QMessageBox QPushButton,QInputDialog QPushButton,QFileDialog QPushButton{{background:{t['card']};border:1px solid {t['strokeStrong']};border-radius:4px;padding:6px 16px;color:{t['text']};min-width:80px;min-height:{int(20 * s)}px;}}
QMessageBox QPushButton:hover,QInputDialog QPushButton:hover{{background:{t['cardHover']};}}
QMessageBox QPushButton:default,QInputDialog QPushButton:default{{background:{t['primary']};color:{t['onPrimary']};border:1px solid {t['primary']};}}
QMessageBox QPushButton:focus,QInputDialog QPushButton:focus{{border:2px solid {t['focus']};}}
QTabWidget::pane{{border:none;}}
QTabBar{{qproperty-drawBase:0;}}
QTabBar::tab{{background:transparent;color:{t['text2']};padding:8px 12px;margin-right:4px;border:none;border-bottom:3px solid transparent;font-weight:400;}}
QTabBar::tab:hover{{color:{t['text']};background:{t['cardHover'] if not hc else t['base']};border-radius:4px;}}
QTabBar::tab:selected{{color:{t['text']};border-bottom:3px solid {t['accent']};font-weight:600;}}
QTabBar::tab:focus{{color:{t['text']};border:2px solid {t['focus']};border-radius:4px;}}
QMenu{{background:{t['overlay']};color:{t['text']};border:1px solid {t['strokeStrong'] if hc else t['stroke']};padding:4px;border-radius:8px;}}
QMenu::item{{padding:6px 24px 6px 12px;border-radius:4px;}} QMenu::item:selected{{background:{t['selection'] if hc else t['cardHover']};color:{t['onSelection'] if hc else t['text']};}}
QMenu::separator{{height:1px;background:{t['divider']};margin:4px 8px;}}
QCheckBox:focus{{outline:none;}}
"""


# ------------------------------------------------------------------ apply / switch
_STYLE_SET = [False]
_POLL = [None]


def set_palette(app):
    t = T; pal = QPalette()
    for grp in (QPalette.Active, QPalette.Inactive):
        pal.setColor(grp, QPalette.Window, QColor(t["base"])); pal.setColor(grp, QPalette.WindowText, QColor(t["text"]))
        pal.setColor(grp, QPalette.Base, QColor(t["input"])); pal.setColor(grp, QPalette.AlternateBase, QColor(t["layer"]))
        pal.setColor(grp, QPalette.Text, QColor(t["text"])); pal.setColor(grp, QPalette.Button, QColor(t["card"]))
        pal.setColor(grp, QPalette.ButtonText, QColor(t["text"])); pal.setColor(grp, QPalette.Highlight, QColor(t["selection"]))
        pal.setColor(grp, QPalette.HighlightedText, QColor(t["onSelection"])); pal.setColor(grp, QPalette.ToolTipBase, QColor(t["overlay"]))
        pal.setColor(grp, QPalette.ToolTipText, QColor(t["text"])); pal.setColor(grp, QPalette.PlaceholderText, QColor(t["text3"]))
        pal.setColor(grp, QPalette.Link, QColor(t["link"])); pal.setColor(grp, QPalette.Accent, QColor(t["accent"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(t["disabled"]))
    pal.setColor(QPalette.Disabled, QPalette.Window, QColor(t["base"])); pal.setColor(QPalette.Disabled, QPalette.Base, QColor(t["disabledFill"]))
    app.setPalette(pal)


def apply_theme(app=None, setting=None, reduce_motion=None, mica=None):
    """Switch the theme live. setting: 'system' (default), 'light' or 'dark'. High contrast follows Windows."""
    app = app or QApplication.instance()
    if setting is not None: STATE["setting"] = setting
    if reduce_motion is not None: STATE["reduce_motion"] = bool(reduce_motion)
    if mica is not None: STATE["mica"] = bool(mica)
    mode = resolve_mode(); STATE["mode"] = mode; STATE["hc"] = mode == "hc"
    T.clear(); T.update(colors_for(mode)); RB.clear(); RB.update(runbar_colors(mode))
    if app is None: return mode
    if not _STYLE_SET[0]:
        _STYLE_SET[0] = True
        from PySide6.QtWidgets import QStyleFactory
        keys = [k.lower() for k in QStyleFactory.keys()]
        for name in ("windows11", "fusion"):
            if name in keys and not os.environ.get("CPR_STYLE"):
                app.setStyle(name); break
        if os.environ.get("CPR_STYLE"): app.setStyle(os.environ["CPR_STYLE"])
        try: app.styleHints().colorSchemeChanged.connect(lambda *_: STATE["setting"] == "system" and apply_theme(app))
        except Exception: pass
        _POLL[0] = QTimer(app); _POLL[0].timeout.connect(lambda: _poll(app)); _POLL[0].start(2500)
        _POLL.append(system_high_contrast()); _POLL.append(taskbar_light())
    try:
        hints = app.styleHints()
        if STATE["setting"] == "light": hints.setColorScheme(Qt.ColorScheme.Light)
        elif STATE["setting"] == "dark": hints.setColorScheme(Qt.ColorScheme.Dark)
        elif _SIM_DARK[0] is not None: hints.setColorScheme(Qt.ColorScheme.Dark if _SIM_DARK[0] else Qt.ColorScheme.Light)   # dev aid only
        else: hints.unsetColorScheme()
    except Exception:
        pass
    set_palette(app); app.setStyleSheet(qss())
    for w in app.topLevelWidgets():
        if w.isWindow() and w.isVisible():
            window_chrome(w)
        w.update()
        for ch in w.findChildren(QWidget): ch.update()
    apply_app_icon(app)
    signals().changed.emit(mode)
    return mode


def _poll(app):
    """High contrast and the system scheme can change while CPR runs; follow them."""
    hc = system_high_contrast()
    if hc != _POLL[1]:
        _POLL[1] = hc; apply_theme(app); return
    if STATE["setting"] == "system" and not hc and resolve_mode() != STATE["mode"]:
        apply_theme(app); return
    tb = taskbar_light()
    if tb != _POLL[2]:
        _POLL[2] = tb; apply_app_icon(app)


# ------------------------------------------------------------------ window chrome (title bar colours, rounded corners, Mica)
def _build():
    try: return sys.getwindowsversion().build
    except Exception: return 0


def mica_available():
    return WIN and _build() >= 22621 and _reg_dword(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", 1) == 1


def uses_mica(win):
    return bool(getattr(win, "_mica", False))


def window_chrome(win, mica=False):
    """Title bar follows the theme; 8 px rounded corners; Mica backdrop on Windows 11 22H2+ for the main window
    (solid base colour everywhere else, in high contrast, or when transparency effects are off)."""
    if not WIN: return
    try:
        hwnd = int(win.winId()); dwm = ctypes.windll.dwmapi

        def setattr_(a, v):
            val = ctypes.c_uint(v & 0xFFFFFFFF); return dwm.DwmSetWindowAttribute(hwnd, a, ctypes.byref(val), 4)
        mode = STATE["mode"]
        setattr_(20, 1 if mode == "dark" or (mode == "hc" and luminance(T["base"]) < 0.2) else 0)   # DWMWA_USE_IMMERSIVE_DARK_MODE
        setattr_(33, 2)                                                                              # DWMWA_WINDOW_CORNER_PREFERENCE = round
        want = (mica or getattr(win, "_mica_wanted", False)) and STATE["mica"] and mode != "hc" and mica_available()
        win._mica_wanted = mica or getattr(win, "_mica_wanted", False)
        if want and setattr_(38, 2) == 0:                                                            # DWMWA_SYSTEMBACKDROP_TYPE = main window
            win._mica = True
            setattr_(35, 0xFFFFFFFF); setattr_(36, 0xFFFFFFFF)                                       # DWMWA_COLOR_DEFAULT caption / text
        else:
            if _build() >= 22000: setattr_(38, 1)                                                    # no backdrop
            win._mica = False
            q = QColor(T["base"]); setattr_(35, q.red() | (q.green() << 8) | (q.blue() << 16))        # DWMWA_CAPTION_COLOR
            q = QColor(T["text"]); setattr_(36, q.red() | (q.green() << 8) | (q.blue() << 16))        # DWMWA_TEXT_COLOR
        if win._mica:
            class MARGINS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]
            dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))
        if win.isVisible():     # redraw the frame now, so a live theme switch also recolours the title bar and the Mica tint
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)   # NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED
        win.update()
    except Exception:
        pass


def dark_title_bar(win):
    """Kept for callers from older versions: applies the themed window chrome."""
    window_chrome(win)


def paint_window_bg(widget, p=None):
    """Fill a top-level window with the base colour (or leave it clear for the Mica backdrop)."""
    p = p or QPainter(widget)
    if uses_mica(widget):
        p.setCompositionMode(QPainter.CompositionMode_Source); p.fillRect(widget.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver); p.fillRect(widget.rect(), qc("base", 60))
    else:
        p.fillRect(widget.rect(), qc("base"))


def clamp_to_screen(w, width, height, min_w=640, min_h=480):
    """Resize a top-level window to (width, height) but never larger than 92% of the screen it is on."""
    scr = (w.screen() if w.screen() else QGuiApplication.primaryScreen()).availableGeometry()
    width, height = min(width, int(scr.width() * 0.92)), min(height, int(scr.height() * 0.92))
    w.resize(max(width, min(min_w, scr.width())), max(height, min(min_h, scr.height())))


class Dlg(QDialog):
    """Themed dialog base: base background, themed title bar and 8 px corners, resizable, clamped to the screen; Esc closes."""
    def __init__(self, parent, title, w, h):
        super().__init__(parent); self.setWindowTitle(title); self.setSizeGripEnabled(True)
        clamp_to_screen(self, int(w * SCALE[0]), int(h * SCALE[0]))
        app = QApplication.instance()
        if app is not None: self.setWindowIcon(app.windowIcon())     # the themed icon (follows the Windows theme)

    def showEvent(self, e):
        super().showEvent(e); window_chrome(self)

    def paintEvent(self, _):
        paint_window_bg(self)


def button_row(*widgets, stretch_at=None):
    """Bottom button row (8 px between buttons)."""
    h = QHBoxLayout(); h.setSpacing(8)
    for i, w in enumerate(widgets):
        if stretch_at == i: h.addStretch()
        if w is None: h.addStretch()
        else: h.addWidget(w)
    return h


def screen_for_native(l, t):
    """The QScreen containing native (physical pixel) point l,t, plus its device pixel ratio."""
    for s in QGuiApplication.screens():
        g, d = s.geometry(), s.devicePixelRatio() or 1.0
        nx, ny = g.x() * d, g.y() * d   # Qt places screens at logical origins that equal native origins / dpr on Windows
        if nx <= l < nx + g.width() * d and ny <= t < ny + g.height() * d:
            return s, d
    s = QGuiApplication.primaryScreen(); return s, s.devicePixelRatio() or 1.0


class Overlay(QWidget):
    """Rectangle drawn over the screen to show where a window or element is (click-through): gold with a dark edge
    so it shows on light and dark apps; the Highlight colour in high contrast. Stays until hidden unless ms is given."""
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.t = QTimer(self); self.t.setSingleShot(True); self.t.timeout.connect(self.hide)

    def show_rect(self, rect, ms=0):
        l, t, r, b = rect
        if r - l < 2 or b - t < 2: return
        _, dpr = screen_for_native(l, t)
        self.setGeometry(int(l / dpr) - 4, int(t / dpr) - 4, int((r - l) / dpr) + 8, int((b - t) / dpr) + 8)
        self.show(); self.raise_()
        if ms: self.t.start(ms)
        else: self.t.stop()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect())
        hc = STATE["mode"] == "hc"
        p.setPen(QPen(QColor("#000000") if not hc else qc("base"), 5)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 4, 4)
        p.setPen(QPen(qc(RB["goldHi"]) if not hc else qc("accent"), 3)); p.setBrush(qc(RB["gold"], 36) if not hc else Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 4, 4)


def table(cols, widths, name=""):
    t = QTableWidget(0, len(cols)); t.setHorizontalHeaderLabels(cols); t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setAlternatingRowColors(True); t.setShowGrid(False)
    t.setFocusPolicy(Qt.StrongFocus); t.setTabKeyNavigation(False)
    t.horizontalHeader().setStretchLastSection(True); t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter); t.setFont(type_font("body"))
    t.verticalHeader().setDefaultSectionSize(int(32 * SCALE[0]))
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
