"""CPR's interface icons: one small, self-drawn set (no icon font, no emoji, no image library).

Each icon is a few shapes on a 24 x 24 grid (lines, outlines, filled polygons, circles and arcs), rasterised here
at the size asked with 4 x 4 supersampling into an alpha mask, then coloured with one theme colour and handed to Tk
as a PNG. Masks and images are cached, so each (icon, size, colour) is drawn once. Icons are functional symbols
only; the CPR logo (theme.logo_image) is the brand and is never drawn here."""
import base64, math
import pngio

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
    # run control
    "play": [_O(12, 12, 9, 2.1), _P((10, 7.6), (16, 12), (10, 16.4))],
    "pause": [_O(12, 12, 9, 2.1), _R(8.5, 8, 10.5, 16), _R(13.5, 8, 15.5, 16)],
    "stop": [_R(5.5, 5.5, 18.5, 18.5)],
    "preview": [_A(12, 17, 10, 25, 155, 2.0), _A(12, 7, 10, 205, 335, 2.0), _D(12, 12, 3.2)],          # an eye
    # windows and connections
    "pick": [_B(2.5, 3.5, 17, 15.5, 1.8), _L(2.5, 6.5, 17, 6.5, 1.8),
             _P((13, 11), (13, 22.5), (16, 19.5), (18.2, 23.5), (20.2, 22.4), (18, 18.6), (22, 18.2))],   # window + pointer
    "list": [_B(3, 3.5, 21, 20.5, 1.8), _L(6.5, 9, 17.5, 9, 1.8), _L(6.5, 12.5, 17.5, 12.5, 1.8), _L(6.5, 16, 14, 16, 1.8)],
    "link": [_A(8, 12, 4.6, 90, 270, 2.2), _L(8, 7.4, 11, 7.4, 2.2), _L(8, 16.6, 11, 16.6, 2.2),
             _A(16, 12, 4.6, -90, 90, 2.2), _L(13, 7.4, 16, 7.4, 2.2), _L(13, 16.6, 16, 16.6, 2.2), _L(9, 12, 15, 12, 2.2)],
    "unlink": [_A(7, 12, 4.4, 90, 270, 2.2), _L(7, 7.6, 9.5, 7.6, 2.2), _L(7, 16.4, 9.5, 16.4, 2.2),
               _A(17, 12, 4.4, -90, 90, 2.2), _L(14.5, 7.6, 17, 7.6, 2.2), _L(14.5, 16.4, 17, 16.4, 2.2),
               _L(12, 3, 12, 6, 1.8), _L(12, 18, 12, 21, 1.8)],
    "folder": [_P((2.5, 6), (9.5, 6), (11.5, 8.5), (21.5, 8.5), (21.5, 19.5), (2.5, 19.5))],
    "plus": [_L(12, 4.5, 12, 19.5, 2.6), _L(4.5, 12, 19.5, 12, 2.6)],
    "edit": [_P((15.5, 4), (20, 8.5), (9, 19.5), (4.5, 19.5), (4.5, 15))],                               # a pencil
    "save": [_B(4, 4, 20, 20, 2.0), _R(8, 4, 15, 9.5), _R(7.5, 13.5, 16.5, 20)],
    "trash": [_L(4, 6.5, 20, 6.5, 2.0), _L(9.5, 4, 14.5, 4, 2.0), _P((6, 8.5), (18, 8.5), (16.8, 20.5), (7.2, 20.5))],
    "refresh": [_A(12, 12, 7, 40, 320, 2.4), _P((18.8, 2.8), (19.6, 10.4), (12.4, 8.6))],
    "a_to_b": [_L(3, 12, 17, 12, 2.6), _P((14, 6), (21.5, 12), (14, 18))],
    "b_to_a": [_L(7, 12, 21, 12, 2.6), _P((10, 6), (2.5, 12), (10, 18))],
    "two_way": [_L(3.5, 8, 16, 8, 2.2), _P((14, 3.5), (20.5, 8), (14, 12.5)), _L(8, 16, 20.5, 16, 2.2), _P((10, 11.5), (3.5, 16), (10, 20.5))],
    "down": [_L(12, 3, 12, 17, 2.6), _P((6, 14), (12, 21.5), (18, 14))],
    "up": [_L(12, 7, 12, 21, 2.6), _P((6, 10), (12, 2.5), (18, 10))],
    "up_down": [_L(8, 3, 8, 16, 2.2), _P((3.5, 14), (8, 20.5), (12.5, 14)),
                _L(16, 8, 16, 20.5, 2.2), _P((11.5, 10), (16, 3.5), (20.5, 10))],
    "copy": [_B(8, 8, 20, 20, 1.8), _L(4, 16, 4, 4, 1.8), _L(4, 4, 16, 4, 1.8)],
    "import": [_L(4, 14, 4, 20, 2.0), _L(4, 20, 20, 20, 2.0), _L(20, 20, 20, 14, 2.0), _L(12, 3, 12, 13, 2.2), _P((7.5, 10), (12, 15.5), (16.5, 10))],
    "export": [_L(4, 14, 4, 20, 2.0), _L(4, 20, 20, 20, 2.0), _L(20, 20, 20, 14, 2.0), _L(12, 16, 12, 6, 2.2), _P((7.5, 8.5), (12, 3), (16.5, 8.5))],
    "help": [_O(12, 12, 9.2, 2.0), _A(12, 9.5, 3.2, -60, 180, 2.2), _L(13.6, 12.3, 12, 14.2, 2.2), _D(12, 17.4, 1.4)],
    "log": [_P((5, 3), (14.5, 3), (19, 7.5), (19, 21), (5, 21)), ],
    "settings": _gear(),
    "more": [_D(5, 12, 2), _D(12, 12, 2), _D(19, 12, 2)],
    "home": [_P((12, 3.5), (21, 11.5), (18.5, 11.5), (18.5, 20), (5.5, 20), (5.5, 11.5), (3, 11.5))],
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
CUT = {"log": [_L(14.5, 3, 14.5, 7.5, 1.6), _L(14.5, 7.5, 19, 7.5, 1.6), _L(8, 11.5, 16, 11.5, 1.6), _L(8, 14.5, 16, 14.5, 1.6), _L(8, 17.5, 13, 17.5, 1.6)],
       "folder": [_L(2.5, 8.5, 9.5, 8.5, 1.0)], "save": [_R(10, 15.5, 14, 18)]}

# what each icon means (used for tooltips / names, and checked by the tests so no icon is used for two meanings)
MEANING = {"down": "Top to bottom", "up": "Bottom to top", "up_down": "Both ways (stacked)", "play": "Start", "pause": "Pause", "stop": "Stop", "preview": "Preview (Dry-run)", "pick": "Select a window",
           "list": "Choose a window from a list", "link": "Saved connections", "unlink": "Disconnected", "folder": "Open folder",
           "plus": "New connection", "edit": "Edit", "save": "Save", "trash": "Remove", "refresh": "Recheck", "a_to_b": "A to B",
           "b_to_a": "B to A", "two_way": "Two-way", "copy": "Copy", "import": "Import", "export": "Export", "help": "Help",
           "log": "Log", "settings": "Settings", "more": "More options", "home": "Back to the connection", "check": "Ready / done",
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


def mask(name, size):
    """Coverage 0..255 per pixel (bytes, size*size) for icon name drawn in a size x size box."""
    key = (name, size)
    if key in _MASK: return _MASK[key]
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
