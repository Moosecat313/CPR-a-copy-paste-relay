"""Window finding, capture, and state detection for the CopyPasteRelay dry run.
Read-only: never focuses, clicks or types into any window. Plain ctypes (user32 / gdi32) and pure Python pixel
checks: no imaging or numeric library is needed."""
import asyncio, ctypes, math, os, re, sys
from collections import deque
import pngio

WIN = sys.platform == "win32"
if WIN:
    from ctypes import wintypes as wt
    user32, gdi32, k32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    k32.GetCurrentProcess.restype = wt.HANDLE; k32.OpenProcess.restype = wt.HANDLE; k32.CloseHandle.argtypes = [wt.HANDLE]
    advapi.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)]
    advapi.GetTokenInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowTextLengthW.argtypes = [wt.HWND]; user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    for _f in ("IsWindowVisible", "IsIconic", "IsWindow"): getattr(user32, _f).argtypes = [wt.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowDC.argtypes = [wt.HWND]; user32.GetWindowDC.restype = wt.HDC
    user32.GetDC.argtypes = [wt.HWND]; user32.GetDC.restype = wt.HDC
    user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
    user32.WindowFromPoint.argtypes = [wt.POINT]; user32.WindowFromPoint.restype = wt.HWND
    user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]; user32.GetAncestor.restype = wt.HWND
    user32.GetWindow.argtypes = [wt.HWND, wt.UINT]; user32.GetWindow.restype = wt.HWND
    gdi32.CreateCompatibleDC.argtypes = [wt.HDC]; gdi32.CreateCompatibleDC.restype = wt.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]; gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]; gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]; gdi32.DeleteDC.argtypes = [wt.HDC]
    gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
    try: user32.GetDpiForWindow.argtypes = [wt.HWND]; user32.GetDpiForWindow.restype = wt.UINT
    except AttributeError: pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def dpi_scale(hwnd):
    """Display scale of a window (1.0 at 100 %, 1.5 at 150 %). CPR is DPI aware, so captures are in real pixels."""
    try:
        d = user32.GetDpiForWindow(hwnd)
        return d / 96 if d else 1.0
    except Exception:
        return 1.0


# ---------------------------------------------------------------- windows
def _text(h):
    n = user32.GetWindowTextLengthW(h)
    if n <= 0: return ""
    buf = ctypes.create_unicode_buffer(n + 1); user32.GetWindowTextW(h, buf, n + 1); return buf.value


def _pid(h):
    pid = wt.DWORD(); user32.GetWindowThreadProcessId(h, ctypes.byref(pid)); return pid.value


def _rect(h):
    r = wt.RECT()
    if not user32.GetWindowRect(h, ctypes.byref(r)): raise OSError("GetWindowRect failed")
    return r.left, r.top, r.right, r.bottom


def _enum(cb):
    out = []
    proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(lambda h, _: (out.append(h), True)[1])
    user32.EnumWindows(proc, 0)
    for h in out: cb(h)


def is_elevated(hwnd=None):
    """True when the window's program (or CPR itself when hwnd is None) runs as administrator. None when it can't be
    read. Windows blocks a normal program from reading or sending input to an elevated window, so CPR can't control it."""
    if not WIN:
        return None
    if hwnd is None:
        proc, opened = k32.GetCurrentProcess(), None          # pseudo-handle, no need to close
    else:
        proc = opened = k32.OpenProcess(0x1000, False, _pid(hwnd))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not proc:
            return None
    try:
        tok = wt.HANDLE()
        if not advapi.OpenProcessToken(proc, 0x0008, ctypes.byref(tok)):  # TOKEN_QUERY
            return None
        try:
            val, ret = wt.DWORD(), wt.DWORD()
            if not advapi.GetTokenInformation(tok, 20, ctypes.byref(val), ctypes.sizeof(val), ctypes.byref(ret)):  # TokenElevation
                return None
            return bool(val.value)
        finally:
            k32.CloseHandle(tok)
    finally:
        if opened:
            k32.CloseHandle(opened)


def exe_of(hwnd):
    h = k32.OpenProcess(0x1000, False, _pid(hwnd))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024); n = ctypes.c_uint(1024)
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        k32.CloseHandle(h)


def _matches(h, spec):
    title = _text(h)
    if not title or not any(re.search(p, title) for p in spec.get("title_regex") or []):
        return None
    exe = exe_of(h)
    if spec.get("require_exe_contains") and spec["require_exe_contains"].lower() not in exe.lower():
        return None
    if spec.get("exclude_exe_contains") and spec["exclude_exe_contains"].lower() in exe.lower():
        return None
    return title, exe


def find_windows(spec):
    """Every visible, non-minimised window matching spec: [dict(hwnd, title, exe, area)], biggest first. Read-only."""
    hits, own = [], os.getpid()

    def cb(h):
        if not user32.IsWindowVisible(h) or user32.IsIconic(h) or _pid(h) == own:
            return
        m = _matches(h, spec)
        if m:
            l, t, r, b = _rect(h); hits.append(dict(hwnd=h, title=m[0], exe=m[1], area=(r - l) * (b - t)))
    _enum(cb)
    return sorted(hits, key=lambda w: -w["area"])


def find_window(spec):
    """(hwnd, title) of the biggest matching window, else None (see find_windows for all of them)."""
    hits = find_windows(spec)
    return (hits[0]["hwnd"], hits[0]["title"]) if hits else None


def window_info(hwnd):
    """dict(alive, title, exe, visible, minimised) for one window handle. Read-only."""
    if not user32.IsWindow(hwnd):
        return dict(alive=False, title="", exe="", visible=False, minimised=False)
    return dict(alive=True, title=_text(hwnd), exe=exe_of(hwnd), visible=bool(user32.IsWindowVisible(hwnd)), minimised=bool(user32.IsIconic(hwnd)))


def _cloaked(h):
    v = ctypes.c_int(0)
    try: ctypes.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(h), 14, ctypes.byref(v), 4)   # DWMWA_CLOAKED
    except Exception: pass
    return bool(v.value)


def window_at(x, y, own_pid=None):
    """The top-level window under screen point (x, y), skipping CPR's own windows (the picker overlay, the outline,
    the tooltip). -> dict(hwnd, title, exe, rect) or None (desktop, taskbar-free spot). Read-only:
    WindowFromPoint + GetAncestor(GA_ROOT), then the next windows down the Z order while the hit is one of CPR's."""
    if not WIN:
        return None
    own = os.getpid() if own_pid is None else own_pid
    h = user32.WindowFromPoint(wt.POINT(int(x), int(y)))
    h = (user32.GetAncestor(h, 2) or h) if h else None           # GA_ROOT
    seen = 0
    while h and seen < 500:
        seen += 1
        r = window_rect(h)
        if (_pid(h) != own and user32.IsWindowVisible(h) and not user32.IsIconic(h) and not _cloaked(h)
                and r and r[0] <= x < r[2] and r[1] <= y < r[3]):
            title = _text(h)
            if not title or title == "Program Manager":
                return None
            return dict(hwnd=h, title=title, exe=exe_of(h), rect=r)
        h = user32.GetWindow(h, 2)                                # GW_HWNDNEXT: the window below
    return None


# ---------------------------------------------------------------- images
class Img:
    """A captured image: width, height and BGRA bytes, rows top to bottom."""
    __slots__ = ("w", "h", "buf")

    def __init__(self, w, h, buf):
        self.w, self.h, self.buf = w, h, buf

    @property
    def shape(self): return (self.h, self.w, 3)

    def px(self, x, y):
        i = (y * self.w + x) * 4; b = self.buf; return b[i], b[i + 1], b[i + 2]

    def crop(self, x0, y0, x1, y1):
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(self.w, x1), min(self.h, y1)
        if x1 <= x0 or y1 <= y0: return Img(0, 0, b"")
        s = self.w * 4
        return Img(x1 - x0, y1 - y0, b"".join(self.buf[y * s + x0 * 4:y * s + x1 * 4] for y in range(y0, y1)))

    def resize(self, w, h):
        """Nearest-neighbour copy at w x h (for comparing a reference taken at another display scale)."""
        w, h = max(1, int(w)), max(1, int(h)); s, b = self.w * 4, self.buf
        xs = [min(self.w - 1, x * self.w // w) * 4 for x in range(w)]
        return Img(w, h, b"".join(b"".join(b[r + x:r + x + 4] for x in xs) for r in (min(self.h - 1, y * self.h // h) * s for y in range(h))))

    def gray(self):
        """Luma (0.299 R + 0.587 G + 0.114 B) bytes."""
        b = self.buf
        return bytes((114 * b[i] + 587 * b[i + 1] + 299 * b[i + 2]) // 1000 for i in range(0, len(b), 4))

    @classmethod
    def from_png(cls, path):
        w, h, rgba = pngio.read(path); out = bytearray(rgba)
        out[0::4], out[2::4] = rgba[2::4], rgba[0::4]       # RGBA -> BGRA
        return cls(w, h, bytes(out))

    def to_png(self, path=None):
        rgba = bytearray(self.buf); rgba[0::4], rgba[2::4] = self.buf[2::4], self.buf[0::4]; rgba[3::4] = b"\xff" * (self.w * self.h)
        data = pngio.encode(self.w, self.h, rgba, "RGBA")
        if path:
            open(path, "wb").write(data)
        return data


def capture(hwnd, rect=None):
    """PrintWindow capture (works while occluded). Returns an Img (BGRA); an empty Img (w = 0) when the window has no
    size (minimised) or refuses to draw, so a failed capture never reads as a real picture."""
    l, t, r, b = rect or _rect(hwnd)
    w, h = r - l, b - t
    if w <= 0 or h <= 0 or user32.IsIconic(hwnd):
        return Img(0, 0, b"")
    wdc = user32.GetWindowDC(hwnd); mem = gdi32.CreateCompatibleDC(wdc)
    bmp = gdi32.CreateCompatibleBitmap(wdc, w, h); old = gdi32.SelectObject(mem, bmp)
    try:
        if not user32.PrintWindow(hwnd, mem, 2):  # 2 = PW_RENDERFULLCONTENT
            gdi32.SelectObject(mem, old); return Img(0, 0, b"")
        hdr = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)   # BITMAPINFOHEADER, top-down, 32 bpp
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.SelectObject(mem, old)
        gdi32.GetDIBits(mem, bmp, 0, h, buf, hdr, 0)
        return Img(w, h, buf.raw)
    finally:
        gdi32.DeleteObject(bmp); gdi32.DeleteDC(mem); user32.ReleaseDC(hwnd, wdc)


def capture_screen(rect):
    """Copy of a screen area (left, top, right, bottom) as an Img: what is on screen, overlays included (screenshots)."""
    l, t, r, b = rect; w, h = r - l, b - t
    sdc = user32.GetDC(None); mem = gdi32.CreateCompatibleDC(sdc)
    bmp = gdi32.CreateCompatibleBitmap(sdc, w, h); old = gdi32.SelectObject(mem, bmp)
    try:
        gdi32.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD]
        gdi32.BitBlt(mem, 0, 0, w, h, sdc, l, t, 0x00CC0020 | 0x40000000)        # SRCCOPY | CAPTUREBLT (layered windows too)
        hdr = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4); gdi32.SelectObject(mem, old); gdi32.GetDIBits(mem, bmp, 0, h, buf, hdr, 0)
        return Img(w, h, buf.raw)
    finally:
        gdi32.DeleteObject(bmp); gdi32.DeleteDC(mem); user32.ReleaseDC(None, sdc)


def _hsv(b, g, r):
    """OpenCV-scale HSV (H 0-179, S and V 0-255) for one BGR pixel."""
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == 0: return 0, 0, 0
    d = mx - mn; s = d * 255 // mx
    if d == 0: return 0, s, mx
    if mx == r: h = 60 * (g - b) / d
    elif mx == g: h = 120 + 60 * (b - r) / d
    else: h = 240 + 60 * (r - g) / d
    return int(round((h % 360) / 2)) % 180, s, mx


# ---------------------------------------------------------------- button
def find_button(img, cfg, scale=1.0):
    """Locate the round blue composer button. Returns dict(cx, cy, r, glyph metrics) or None.
    Blue pixels in the search area are grouped into connected blobs; a blob counts as round when its bounding box is
    about square and its filled area (holes such as the white glyph included) is close to the circle that fits the box.
    scale = the window's display scale: the size limits (set at 100 %) only widen with it, never narrow."""
    H, W = img.h, img.w
    a_lo, a_hi = cfg["min_area"] * min(1.0, scale * scale), cfg["max_area"] * max(1.0, scale * scale)
    fx0, fy0, fx1, fy1 = cfg["search_frac"]
    x0, y0, x1, y1 = int(fx0 * W), int(fy0 * H), int(fx1 * W), int(fy1 * H)
    lo, hi = cfg["hsv_lo"], cfg["hsv_hi"]; buf, bw = img.buf, img.w
    mask = set()
    for y in range(y0, y1):
        row = y * bw * 4
        for x in range(x0, x1):
            i = row + x * 4; b, g, r = buf[i], buf[i + 1], buf[i + 2]
            if b < lo[2] or b < g or b < r:            # blue hues have blue as the largest channel (quick reject)
                continue
            h, s, v = _hsv(b, g, r)
            if lo[0] <= h <= hi[0] and lo[1] <= s <= hi[1] and lo[2] <= v <= hi[2]:
                mask.add((x, y))
    best, seen = None, set()
    for p in mask:
        if p in seen: continue
        q, comp = deque([p]), []; seen.add(p)
        while q:
            cx, cy = q.popleft(); comp.append((cx, cy))
            for n in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if n in mask and n not in seen: seen.add(n); q.append(n)
        xs, ys = [c[0] for c in comp], [c[1] for c in comp]
        bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys); w, h = bx1 - bx0 + 1, by1 - by0 + 1
        area = _filled_area(set(comp), bx0, by0, w, h) * (w - 1) * (h - 1) / (w * h)   # pixel count -> outline area
        if not a_lo <= area <= a_hi or not 0.75 <= w / h <= 1.33:
            continue
        roundness = area / (math.pi * ((max(w, h) - 1) / 2) ** 2)     # 1.0 for a circle, 1.27 for a square
        if not cfg["min_circularity"] <= roundness <= 1.12:
            continue
        if best is None or bx0 > best[0]:  # the right-most round blue blob
            best = (bx0, by0, w, h)
    if best is None:
        return None
    x, y, w, h = best
    cx, cy, r = x + w // 2, y + h // 2, max(w, h) // 2
    return dict(cx=cx, cy=cy, r=r, **glyph_metrics(img, cx, cy, r))


def _filled_area(comp, x0, y0, w, h):
    """Pixels inside the blob's outer edge: the bounding box minus the background reachable from the box border."""
    out, q = set(), deque()
    for x in range(x0, x0 + w):
        for y in (y0, y0 + h - 1): q.append((x, y))
    for y in range(y0, y0 + h):
        for x in (x0, x0 + w - 1): q.append((x, y))
    while q:
        p = q.popleft()
        if p in out or p in comp or not (x0 <= p[0] < x0 + w and y0 <= p[1] < y0 + h): continue
        out.add(p); x, y = p; q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return w * h - len(out)


def glyph_metrics(img, cx, cy, r):
    """Bounding box of the white glyph inside the button. A stop square is solid (fill ~1, aspect ~1);
    the voice waveform and the send arrow are not."""
    k = int(r * 0.65); xs, ys = [], []
    for y in range(max(cy - k, 0), min(cy + k, img.h)):
        for x in range(max(cx - k, 0), min(cx + k, img.w)):
            if min(img.px(x, y)) > 170: xs.append(x); ys.append(y)
    if len(xs) < 8:
        return dict(fill=0.0, aspect=0.0, glyph="none")
    bw, bh = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    return dict(fill=round(len(xs) / (bw * bh), 2), aspect=round(bw / bh, 2), glyph="?")


def classify_glyph(btn, cfg):
    if btn["glyph"] == "none":
        return "none"
    solid = btn["fill"] >= cfg["stop_fill_min"] and cfg["stop_aspect_min"] <= btn["aspect"] <= cfg["stop_aspect_max"]
    return "stop" if solid else "other"


_REFS = {}


def _ref(path, bcfg):
    """Reference crop and the radius of the button in it, cached until the file changes (read once, not every poll)."""
    mt = os.path.getmtime(path); hit = _REFS.get(path)
    if not hit or hit[0] != mt:
        hit = _REFS[path] = [mt, Img.from_png(path), None]
    if bcfg and hit[2] is None:
        rb = find_button(hit[1], dict(bcfg, search_frac=[0, 0, 1, 1], min_area=1, max_area=10 ** 7))
        hit[2] = rb["r"] if rb else 0
    return hit[1], hit[2]


def match_ref(img, ref_path, near=None, reach=3, r_now=None, bcfg=None):
    """Best normalised correlation (grey) of a reference crop placed on the detected button, trying shifts of up to
    `reach` pixels (the crop is saved centred on the button by capture_refs.py). None if the ref file is missing.
    With r_now (the button radius found now) a reference taken at another display scale is also tried resized to
    match, and the better score counts."""
    if not ref_path or not os.path.exists(ref_path):
        return None
    ref, r_ref = _ref(ref_path, bcfg)
    best = _ncc(img, ref, near, reach)
    if r_now and r_ref and abs(r_now / r_ref - 1) > 0.08:
        k = r_now / r_ref; alt = _ncc(img, ref.resize(round(ref.w * k), round(ref.h * k)), near, reach)
        if alt is not None and (best is None or alt > best):
            best = alt
    return best


def _ncc(img, ref, near, reach):
    rg = ref.gray(); rw, rh = ref.w, ref.h
    if near is None:
        near = (img.w // 2, img.h // 2)
    cx, cy = near; m = max(rw, rh)
    reg = img.crop(cx - m // 2 - reach, cy - m // 2 - reach, cx - m // 2 + m + reach, cy - m // 2 + m + reach)
    if reg.w < rw or reg.h < rh:
        return None
    gg = reg.gray(); n = rw * rh; mr = sum(rg) / n; dr = [v - mr for v in rg]; sr = math.sqrt(sum(v * v for v in dr)) or 1.0
    best = -1.0
    for oy in range(0, reg.h - rh + 1):
        for ox in range(0, reg.w - rw + 1):
            win = [gg[(oy + y) * reg.w + ox + x] for y in range(rh) for x in range(rw)]
            mw = sum(win) / n; dw = [v - mw for v in win]; sw = math.sqrt(sum(v * v for v in dw)) or 1.0
            best = max(best, sum(a * b for a, b in zip(dr, dw)) / (sr * sw))
    return round(best, 2)


def composer_state(img, refs, cfg, scale=1.0):
    """refs = dict(idle=path, busy=path) reference crops ('' = none). Returns (state, info): busy / done / unknown."""
    bcfg = cfg["button"]
    if not img.w:
        return "unknown", dict(reason="window could not be captured (minimised or not drawing)")
    btn = find_button(img, bcfg, scale)
    if btn is None:
        return "unknown", dict(reason="no round blue button found")
    glyph = classify_glyph(btn, bcfg)
    near = (btn["cx"], btn["cy"])
    idle = match_ref(img, refs.get("idle", ""), near, r_now=btn["r"], bcfg=bcfg)
    busy = match_ref(img, refs.get("busy", ""), near, r_now=btn["r"], bcfg=bcfg)
    info = dict(btn=(btn["cx"], btn["cy"], btn["r"]), fill=btn["fill"], aspect=btn["aspect"],
                glyph=glyph, idle_score=idle, busy_score=busy)
    thr = bcfg["idle_template_threshold"]
    if busy is not None and busy >= thr:
        return "busy", info
    if glyph == "stop":
        return "busy", info
    if idle is not None and idle >= thr:
        return "done", info
    if glyph == "other":  # blue button, no stop square: idle (voice waveform, or send arrow with text typed)
        return "done", info
    return "unknown", info


# ---------------------------------------------------------------- OCR (Windows.Media.Ocr)
_engine = None


async def _ocr_async(png):
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    global _engine
    _engine = _engine or OcrEngine.try_create_from_user_profile_languages()
    stream = InMemoryRandomAccessStream()
    w = DataWriter(stream)
    w.write_bytes(png)
    await w.store_async()
    w.detach_stream()
    stream.seek(0)
    bmp = await (await BitmapDecoder.create_async(stream)).get_software_bitmap_async()
    res = await _engine.recognize_async(bmp)
    out = []
    for line in res.lines:
        ys = [wd.bounding_rect.y for wd in line.words]
        hs = [wd.bounding_rect.y + wd.bounding_rect.height for wd in line.words]
        out.append((line.text, min(ys), max(hs)))
    return out


def ocr_png(img, scale=2):
    """Grey PNG of img, scaled up (nearest neighbour) and made dark-on-light, which Windows OCR prefers."""
    g = img.gray(); w, h = img.w, img.h
    if g and sum(g) / len(g) < 128:
        g = bytes(255 - v for v in g)
    s = max(1, int(scale)); rows = []
    for y in range(h):
        row = bytes(v for v in g[y * w:(y + 1) * w] for _ in range(s))
        rows.extend([row] * s)
    return pngio.encode(w * s, h * s, b"".join(rows), "L")


def ocr_lines(img, scale=2):
    """OCR an Img. Returns [(text, y_top, y_bottom)] in the input image's pixel units."""
    s = max(1, int(scale))
    return [(t, y0 / s, y1 / s) for t, y0, y1 in asyncio.run(_ocr_async(ocr_png(img, s)))]


def banner_ocr(img, btn, cfg, regex, scale=1.0, reader=None):
    """OCR the strip just above the composer for `regex` (e.g. a usage-limit banner). Pixel offsets are set at
    100 %; at another display scale the strip only grows (never misses what it saw before)."""
    o = cfg["ocr"]
    if not o["enabled"] or btn is None or not img.w:
        return dict(banner=None)
    up, dn = max(1.0, scale), min(1.0, scale)
    top, bottom = o["above_button_px"]; top, bottom = int(top * up), int(bottom * dn)
    y0, y1 = max(btn["cy"] - top, 0), max(btn["cy"] - bottom, 1)
    crop = img.crop(0, y0, img.w, y1)
    lines = reader(crop) if reader else ocr_lines(crop, o["scale"])     # reader: the active engine, reading only what changed
    s_top, s_bot = o["banner_strip_above_button_px"]; s_top, s_bot = int(s_top * up), int(s_bot * dn)
    sy0, sy1 = btn["cy"] - s_top, btn["cy"] - s_bot
    banner = None
    for text, a, b in lines:
        ymid = y0 + (a + b) / 2
        if regex and re.search(regex, text, re.I) and sy0 <= ymid <= sy1:
            banner = text
    return dict(banner=banner)


# ---------------------------------------------------------------- window list (for the GUI picker)
def list_windows(exclude_titles=("Program Manager",)):
    """Visible top-level windows worth relaying to/from: [dict(hwnd, title, exe, size)]. Read-only."""
    out = []

    def cb(h):
        if not user32.IsWindowVisible(h):
            return
        title = _text(h).strip()
        if not title or title in exclude_titles or _pid(h) == os.getpid():
            return
        if user32.GetWindowLongW(h, -20) & 0x80:          # GWL_EXSTYLE & WS_EX_TOOLWINDOW
            return
        l, t, r, b = _rect(h)
        if _cloaked(h) or (r - l) < 120 or (b - t) < 80:          # cloaked = hidden UWP ghosts
            return
        out.append(dict(hwnd=h, title=title, exe=exe_of(h), size=(r - l, b - t)))
    _enum(cb)
    return sorted(out, key=lambda w: (os.path.basename(w["exe"]).lower(), w["title"].lower()))


def window_rect(hwnd):
    """(left, top, right, bottom) in physical pixels, or None."""
    try:
        return _rect(hwnd)
    except Exception:
        return None
