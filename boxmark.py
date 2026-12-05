"""Gold outlines around the message boxes CPR found while you set up a connection, so you can see what will be watched.
Each outline is a CPR-owned layered window drawn with UpdateLayeredWindow: click-through (WS_EX_TRANSPARENT), never
activated (WS_EX_NOACTIVATE, shown with SW_SHOWNOACTIVATE), not in the taskbar (WS_EX_TOOLWINDOW) and not topmost:
it is stacked just above the app's own window, so other apps in front still cover it. It only reads the app window's
position (it never sends it anything) and follows it when it moves; it hides while the app is minimised and goes away
when the window closes. Solid = the box CPR will use; dashed = a candidate while you choose."""
import ctypes, sys
from ctypes import wintypes

_ok = sys.platform == "win32"
if _ok:
    _u = ctypes.WinDLL("user32", use_last_error=True); _g = ctypes.WinDLL("gdi32"); _k = ctypes.WinDLL("kernel32")
    _H, _HW = wintypes.HANDLE, wintypes.HWND

    class _WC(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", _H), ("hIcon", _H), ("hCursor", _H), ("hbrBackground", _H),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", _H)]

    class _BF(ctypes.Structure):
        _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]

    class _BIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    for _n, _r, _a in (("RegisterClassExW", wintypes.ATOM, (ctypes.POINTER(_WC),)),
                       ("CreateWindowExW", _HW, (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                                 ctypes.c_int, ctypes.c_int, _HW, _H, _H, ctypes.c_void_p)),
                       ("DestroyWindow", wintypes.BOOL, (_HW,)), ("ShowWindow", wintypes.BOOL, (_HW, ctypes.c_int)),
                       ("IsWindow", wintypes.BOOL, (_HW,)), ("IsIconic", wintypes.BOOL, (_HW,)), ("IsWindowVisible", wintypes.BOOL, (_HW,)),
                       ("GetWindow", _HW, (_HW, wintypes.UINT)), ("GetWindowRect", wintypes.BOOL, (_HW, ctypes.POINTER(wintypes.RECT))),
                       ("SetWindowPos", wintypes.BOOL, (_HW, _HW, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)),
                       ("UpdateLayeredWindow", wintypes.BOOL, (_HW, _H, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE), _H,
                                                              ctypes.POINTER(wintypes.POINT), wintypes.DWORD, ctypes.POINTER(_BF), wintypes.DWORD)),
                       ("GetDC", _H, (_HW,)), ("ReleaseDC", ctypes.c_int, (_HW, _H))):
        _f = getattr(_u, _n); _f.restype = _r; _f.argtypes = _a
    for _n, _r, _a in (("CreateCompatibleDC", _H, (_H,)), ("DeleteDC", wintypes.BOOL, (_H,)), ("SelectObject", _H, (_H, _H)),
                       ("DeleteObject", wintypes.BOOL, (_H,)),
                       ("CreateDIBSection", _H, (_H, ctypes.POINTER(_BIH), wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), _H, wintypes.DWORD))):
        _f = getattr(_g, _n); _f.restype = _r; _f.argtypes = _a
    _k.GetModuleHandleW.restype = _H; _k.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)

WS_POPUP = 0x80000000
WS_EX = 0x00080000 | 0x00000020 | 0x08000000 | 0x00000080      # LAYERED | TRANSPARENT | NOACTIVATE | TOOLWINDOW
SWP = 0x0010 | 0x0200                                          # NOACTIVATE | NOOWNERZORDER
SWP_NOSIZE, SWP_NOZORDER, GW_HWNDPREV, SW_HIDE, SW_SHOWNOACTIVATE = 0x0001, 0x0004, 3, 0, 4
CLASS = "CPR.BoxOutline"
_class = []


def available():
    return _ok


def _register():
    if not _class:
        wc = _WC(); wc.cbSize = ctypes.sizeof(_WC); wc.lpfnWndProc = ctypes.cast(_u.DefWindowProcW, ctypes.c_void_p).value
        wc.hInstance = _k.GetModuleHandleW(None); wc.lpszClassName = CLASS
        _u.RegisterClassExW(ctypes.byref(wc)); _class.append(wc)


def _pixels(w, h, t, dashed, gold):
    """Premultiplied BGRA, top-down: a frame t px wide (black edge, gold middle, black edge), transparent inside."""
    r, g, b = (int(gold[i:i + 2], 16) for i in (1, 3, 5))
    G, K, Z = bytes((b, g, r, 255)), bytes((0, 0, 0, 255)), bytes(4)
    def band(i):                           # i = distance from the outside edge
        return K if i in (0, t - 1) else G
    dash = max(4, 3 * t)
    def run(n, i, along):                  # one row of a horizontal band, n px
        if not dashed: return band(i) * n
        return b"".join((band(i) if (x // dash) % 2 == 0 else Z) for x in range(n)) if along else band(i) * n
    rows = []
    for y in range(h):
        if y < t or y >= h - t:
            i = y if y < t else h - 1 - y; rows.append(run(w, i, True))
        else:
            on = not dashed or (y // dash) % 2 == 0
            edge = [band(i) if on else Z for i in range(t)]
            rows.append(b"".join(edge) + Z * (w - 2 * t) + b"".join(reversed(edge)) if w > 2 * t else band(0) * w)
    return b"".join(rows)


class _Mark:
    def __init__(self, target, rect, win, dashed, t, gold):
        self.target, self.dashed = target, dashed
        self.off = (rect[0] - win[0], rect[1] - win[1])            # follows the window: same offset from its corner
        g = t + 2                                                  # a little outside the box so its border stays visible
        self.size = (max(rect[2] - rect[0] + 2 * g, 2 * t + 2), max(rect[3] - rect[1] + 2 * g, 2 * t + 2)); self.g = g
        _register()
        self.h = _u.CreateWindowExW(WS_EX, CLASS, "CPR box outline", WS_POPUP, 0, 0, self.size[0], self.size[1], None, None, _k.GetModuleHandleW(None), None)
        self.shown = False; self.pos = None
        if self.h: self._paint(t, gold)

    def _paint(self, t, gold):
        w, h = self.size; data = _pixels(w, h, t, self.dashed, gold)
        bih = _BIH(); bih.biSize = ctypes.sizeof(_BIH); bih.biWidth, bih.biHeight, bih.biPlanes, bih.biBitCount = w, -h, 1, 32
        bits = ctypes.c_void_p(); sdc = _u.GetDC(None); mdc = _g.CreateCompatibleDC(sdc)
        bmp = _g.CreateDIBSection(mdc, ctypes.byref(bih), 0, ctypes.byref(bits), None, 0)
        try:
            ctypes.memmove(bits, data, len(data)); old = _g.SelectObject(mdc, bmp)
            bf = _BF(0, 0, 255, 1); sz = wintypes.SIZE(w, h); src = wintypes.POINT(0, 0)
            _u.UpdateLayeredWindow(self.h, sdc, None, ctypes.byref(sz), mdc, ctypes.byref(src), 0, ctypes.byref(bf), 2)
            _g.SelectObject(mdc, old)
        finally:
            _g.DeleteObject(bmp); _g.DeleteDC(mdc); _u.ReleaseDC(None, sdc)

    def follow(self):
        """False when the app window is gone."""
        if not self.h: return False
        if not _u.IsWindow(self.target): return False
        if _u.IsIconic(self.target) or not _u.IsWindowVisible(self.target):
            if self.shown: _u.ShowWindow(self.h, SW_HIDE); self.shown = False
            return True
        wr = wintypes.RECT(); _u.GetWindowRect(self.target, ctypes.byref(wr))
        x, y = wr.left + self.off[0] - self.g, wr.top + self.off[1] - self.g
        above = _u.GetWindow(self.target, GW_HWNDPREV)            # stack directly above the app window, nothing more
        flags = SWP | SWP_NOSIZE
        if above == self.h: flags |= SWP_NOZORDER
        _u.SetWindowPos(self.h, above or None, x, y, 0, 0, flags); self.pos = (x, y)
        if not self.shown: _u.ShowWindow(self.h, SW_SHOWNOACTIVATE); self.shown = True
        return True

    def destroy(self):
        if self.h: _u.DestroyWindow(self.h); self.h = None


class Marks:
    """The set of outlines on screen. set() takes {key: (target hwnd, rect, window rect at read time, dashed)}."""
    def __init__(self, root, thickness=3, gold="#FFD60A", interval_ms=150, on_gone=None):
        self.root, self.t, self.gold, self.ms, self.on_gone = root, thickness, gold, interval_ms, on_gone
        self.marks, self.want, self.job = {}, {}, None

    def set(self, want):
        if not _ok: return
        if want == self.want: return
        self.clear(); self.want = dict(want)
        for k, (hw, rect, win, dashed) in want.items():
            m = _Mark(hw, rect, win, dashed, self.t, self.gold)
            if m.h: self.marks[k] = m
        self._tick()

    def _tick(self):
        self.job = None
        gone = [k for k, m in self.marks.items() if not m.follow()]
        for k in gone:
            self.marks.pop(k).destroy()
        if gone and self.on_gone:
            self.on_gone(sorted({k[0] for k in gone}))
        if self.marks:
            self.job = self.root.after(self.ms, self._tick)

    def clear(self):
        if self.job:
            try: self.root.after_cancel(self.job)
            except Exception: pass
            self.job = None
        for m in self.marks.values(): m.destroy()
        self.marks, self.want = {}, {}

    def state(self):
        """For tests: [(key, hwnd, (x, y), (w, h), dashed, shown)]."""
        return [(k, m.h, m.pos, m.size, m.dashed, m.shown) for k, m in sorted(self.marks.items())]
