"""CPR's interface icons (no icon font, no emoji, no image library at run time).

0.10: the action icons are a shared thin outline set (24 px grid, 2 px stroke, round caps and joins), rendered from
the SVG sources in assets/icons/ by tools/gen_icon_masks.py into alpha masks embedded in icon_masks.py (licence:
assets/icons/LICENSE). The few state symbols that have no outline icon (check, cross, warning, ...) are still drawn
here from shapes.

Each drawn icon is a few shapes on a 24 x 24 grid (lines, outlines, filled polygons, circles and arcs), rasterised here
at the size asked with 4 x 4 supersampling into an alpha mask, then coloured with one theme colour and handed to Tk
as a PNG. Masks and images are cached, so each (icon, size, colour) is drawn once. Icons are functional symbols
only; the CPR logo (theme.logo_image) is the brand and is never drawn here."""
import base64, math
import pngio, zlib
import icon_masks

SS = 4                      # supersampling per axis
_MASK, _IMG = {}, {}


def _L(x1, y1, x2, y2, w=2.0): return ("line", x1, y1, x2, y2, w)
def _B(x1, y1, x2, y2, w=2.0): return ("box", x1, y1, x2, y2, w)
def _R(x1, y1, x2, y2): return ("rect", x1, y1, x2, y2)
def _P(*pts): return ("poly", pts)
def _O(cx, cy, r, w=2.0): return ("ring", cx, cy, r, w)
def _D(cx, cy, r): return ("disc", cx, cy, r)
def _A(cx, cy, r, a0, a1, w=2.0): return ("arc", cx, cy, r, a0, a1, w)   # degrees, 0 = right, counter-clockwise


def _gear():
    s = [_O(12, 12, 5.2, 2.6)]
    for k in range(8):
        a = math.radians(k * 45); c, n = math.cos(a), math.sin(a)
        s.append(_L(12 + 6.2 * c, 12 - 6.2 * n, 12 + 9.4 * c, 12 - 9.4 * n, 3.4))
    return s


ICONS = {
    # states (always shown next to words)
    "check": [_L(4.5, 12.5, 9.5, 17.5, 2.8), _L(9.5, 17.5, 19.5, 6.5, 2.8)],
    "warn": [_L(12, 3.5, 21.5, 20, 2.0), _L(21.5, 20, 2.5, 20, 2.0), _L(2.5, 20, 12, 3.5, 2.0), _L(12, 9, 12, 14.5, 2.4), _D(12, 17.3, 1.4)],
    "cross": [_L(5.5, 5.5, 18.5, 18.5, 2.8), _L(18.5, 5.5, 5.5, 18.5, 2.8)],
    "idle": [_O(12, 12, 6.5, 2.0)],
    "busy": [_A(12, 12, 7, 0, 270, 2.4)],
    "expand": [_L(9, 5, 16, 12, 2.6), _L(16, 12, 9, 19, 2.6)],          # chevron right: show more
    "collapse": [_L(5, 9, 12, 16, 2.6), _L(12, 16, 19, 9, 2.6)],        # chevron down: shown, click to hide
    "question": [_A(12, 8.5, 4.2, -60, 180, 2.6), _L(14.1, 12.1, 12, 14.8, 2.6), _D(12, 19, 1.6)],
}
# the document icon's folded corner and lines are drawn in the background colour (cut out)
CUT = {}

# what each icon means (used for tooltips / names, and checked by the tests so no icon is used for two meanings)
MEANING = {"play": "Start", "pause": "Pause", "stop": "Stop", "preview": "Preview (Dry-run)", "pick": "Pick window",
           "folder": "Open", "plus": "New connection", "save": "Save", "refresh": "Look again", "a_to_b": "A to B",
           "b_to_a": "B to A", "two_way": "Both ways", "copy": "Copy", "help": "Help", "log": "Log", "settings": "Settings",
           "more": "More options", "info": "Why is this locked?", "app": "App window", "check": "Ready / done",
           "warn": "Warning", "cross": "Failed / not found", "idle": "Not checked", "busy": "Working", "question": "Needs a choice",
           "expand": "Show details", "collapse": "Hide details"}


def _seg_d2(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1; L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L))
    ex, ey = x1 + t * dx - px, y1 + t * dy - py
    return ex * ex + ey * ey


def _in_poly(x, y, pts):
    inside, j = False, len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]; xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: inside = not inside
        j = i
    return inside


def _bbox(s):
    k = s[0]
    if k == "line": _, x1, y1, x2, y2, w = s; m = w / 2 + 0.5; return min(x1, x2) - m, min(y1, y2) - m, max(x1, x2) + m, max(y1, y2) + m
    if k in ("box", "rect"): m = (s[5] / 2 + 0.5) if k == "box" else 0.5; return s[1] - m, s[2] - m, s[3] + m, s[4] + m
    if k == "poly": xs, ys = [p[0] for p in s[1]], [p[1] for p in s[1]]; return min(xs), min(ys), max(xs), max(ys)
    r = s[3] + (s[-1] / 2 if k in ("ring", "arc") else 0) + 0.5
    return s[1] - r, s[2] - r, s[1] + r, s[2] + r


def _hit(s, x, y):
    k = s[0]
    if k == "line": return _seg_d2(x, y, *s[1:5]) <= (s[5] / 2) ** 2
    if k == "rect": return s[1] <= x <= s[3] and s[2] <= y <= s[4]
    if k == "box":
        h = s[5] / 2; x1, y1, x2, y2 = s[1:5]
        return (x1 - h <= x <= x2 + h and y1 - h <= y <= y2 + h) and not (x1 + h < x < x2 - h and y1 + h < y < y2 - h)
    if k == "poly": return _in_poly(x, y, s[1])
    d = math.hypot(x - s[1], y - s[2])
    if k == "disc": return d <= s[3]
    if k == "ring": return abs(d - s[3]) <= s[4] / 2
    if k == "arc":
        if abs(d - s[3]) > s[6] / 2: return False
        a = math.degrees(math.atan2(-(y - s[2]), x - s[1])) % 360; a0, a1 = s[4] % 360, s[5] % 360
        return (a0 <= a <= a1) if a0 <= a1 else (a >= a0 or a <= a1)
    return False


NAMES = tuple(icon_masks.MASKS) + tuple(ICONS)


def _outline(name, size):
    """An embedded outline-set mask, area-averaged from icon_masks.SIZE down to size x size."""
    S = icon_masks.SIZE; src = zlib.decompress(__import__("base64").b64decode(icon_masks.MASKS[name])); out = bytearray(size * size)
    for y in range(size):
        y0, y1 = y * S // size, max(y * S // size + 1, (y + 1) * S // size)
        for x in range(size):
            x0, x1 = x * S // size, max(x * S // size + 1, (x + 1) * S // size)
            t = sum(sum(src[yy * S + x0:yy * S + x1]) for yy in range(y0, y1))
            out[y * size + x] = min(255, t // ((y1 - y0) * (x1 - x0)))
    return bytes(out)


def mask(name, size):
    """Coverage 0..255 per pixel (bytes, size*size) for icon name drawn in a size x size box."""
    key = (name, size)
    if key in _MASK: return _MASK[key]
    if name in icon_masks.MASKS:
        _MASK[key] = _outline(name, size); return _MASK[key]
    n = size * SS; sc = 24.0 / n; cov = bytearray(n * n)
    for shapes, val in ((ICONS[name], 1), (CUT.get(name, []), 0)):
        for s in shapes:
            x0, y0, x1, y1 = _bbox(s)
            for sy in range(max(0, int(y0 / sc)), min(n, int(y1 / sc) + 2)):
                y = (sy + 0.5) * sc; row = sy * n
                for sx in range(max(0, int(x0 / sc)), min(n, int(x1 / sc) + 2)):
                    if _hit(s, (sx + 0.5) * sc, y): cov[row + sx] = val
    out = bytearray(size * size)
    for y in range(size):
        for x in range(size):
            t = 0
            for yy in range(y * SS, y * SS + SS):
                b = yy * n + x * SS; t += sum(cov[b:b + SS])
            out[y * size + x] = t * 255 // (SS * SS)
    _MASK[key] = bytes(out)
    return _MASK[key]


def png(name, size, colour):
    c = colour.lstrip("#"); r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4)); m = mask(name, size)
    rgba = bytearray(size * size * 4); rgba[0::4] = bytes([r]) * (size * size); rgba[1::4] = bytes([g]) * (size * size)
    rgba[2::4] = bytes([b]) * (size * size); rgba[3::4] = m
    return pngio.encode(size, size, bytes(rgba), "RGBA")


def image(master, name, size, colour):
    """A cached Tk PhotoImage of the icon in one colour."""
    key = (name, size, colour.lower(), str(master.tk.call("winfo", "id", ".")))   # one cache per Tk interpreter
    if key not in _IMG:
        import tkinter as tk
        _IMG[key] = tk.PhotoImage(master=master, data=base64.b64encode(png(name, size, colour)).decode())
    return _IMG[key]
