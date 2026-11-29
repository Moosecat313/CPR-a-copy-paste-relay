"""Window finding, capture, and state detection for the CopyPasteRelay dry run.
Read-only: never focuses, clicks or types into any window."""
import asyncio, ctypes, os, re
import cv2, numpy as np
import win32con, win32gui, win32process, win32ui

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


# ---------------------------------------------------------------- windows
def exe_of(hwnd):
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.c_uint(1024)
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        k32.CloseHandle(h)


def _matches(h, spec):
    title = win32gui.GetWindowText(h)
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

    def cb(h, _):
        if not win32gui.IsWindowVisible(h) or win32gui.IsIconic(h):
            return
        if win32process.GetWindowThreadProcessId(h)[1] == own:
            return
        m = _matches(h, spec)
        if m:
            l, t, r, b = win32gui.GetWindowRect(h)
            hits.append(dict(hwnd=h, title=m[0], exe=m[1], area=(r - l) * (b - t)))

    win32gui.EnumWindows(cb, None)
    return sorted(hits, key=lambda w: -w["area"])


def find_window(spec):
    """(hwnd, title) of the biggest matching window, else None (see find_windows for all of them)."""
    hits = find_windows(spec)
    return (hits[0]["hwnd"], hits[0]["title"]) if hits else None


def window_info(hwnd):
    """dict(alive, title, exe, visible, minimised) for one window handle. Read-only."""
    if not win32gui.IsWindow(hwnd):
        return dict(alive=False, title="", exe="", visible=False, minimised=False)
    return dict(alive=True, title=win32gui.GetWindowText(hwnd), exe=exe_of(hwnd),
                visible=bool(win32gui.IsWindowVisible(hwnd)), minimised=bool(win32gui.IsIconic(hwnd)))


def capture(hwnd):
    """PrintWindow capture (works while occluded). Returns a BGR numpy array."""
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    w, h = r - l, b - t
    wdc = win32gui.GetWindowDC(hwnd)
    src, mem = win32ui.CreateDCFromHandle(wdc), None
    mem = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(src, w, h)
    mem.SelectObject(bmp)
    ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)  # 2 = PW_RENDERFULLCONTENT
    info, bits = bmp.GetInfo(), bmp.GetBitmapBits(True)
    img = np.frombuffer(bits, np.uint8).reshape(info["bmHeight"], info["bmWidth"], 4)[:, :, :3].copy()
    win32gui.DeleteObject(bmp.GetHandle()); mem.DeleteDC(); src.DeleteDC(); win32gui.ReleaseDC(hwnd, wdc)
    return img  # BGRA -> BGR


# ---------------------------------------------------------------- button
def find_button(img, cfg):
    """Locate the round blue composer button. Returns dict(cx, cy, r, glyph metrics) or None."""
    H, W = img.shape[:2]
    fx0, fy0, fx1, fy1 = cfg["search_frac"]
    x0, y0, x1, y1 = int(fx0 * W), int(fy0 * H), int(fx1 * W), int(fy1 * H)
    hsv = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(cfg["hsv_lo"]), np.array(cfg["hsv_hi"]))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    for c in cnts:
        area = cv2.contourArea(c)
        per = cv2.arcLength(c, True)
        if not cfg["min_area"] <= area <= cfg["max_area"] or per == 0:
            continue
        if 4 * np.pi * area / per ** 2 < cfg["min_circularity"]:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if best is None or x > best[0]:  # the right-most round blue blob
            best = (x, y, w, h)
    if best is None:
        return None
    x, y, w, h = best
    cx, cy, r = x0 + x + w // 2, y0 + y + h // 2, max(w, h) // 2
    return dict(cx=cx, cy=cy, r=r, **glyph_metrics(img, cx, cy, r))


def glyph_metrics(img, cx, cy, r):
    """Bounding box of the white glyph inside the button. A stop square is solid (fill ~1, aspect ~1);
    the voice waveform and the send arrow are not."""
    k = int(r * 0.65)
    crop = img[max(cy - k, 0):cy + k, max(cx - k, 0):cx + k]
    white = (crop.min(axis=2) > 170).astype(np.uint8)
    ys, xs = np.nonzero(white)
    if len(xs) < 8:
        return dict(fill=0.0, aspect=0.0, glyph="none")
    bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    return dict(fill=round(float(len(xs) / (bw * bh)), 2), aspect=round(bw / bh, 2), glyph="?")


def classify_glyph(btn, cfg):
    if btn["glyph"] == "none":
        return "none"
    solid = btn["fill"] >= cfg["stop_fill_min"] and cfg["stop_aspect_min"] <= btn["aspect"] <= cfg["stop_aspect_max"]
    return "stop" if solid else "other"


def match_ref(img, ref_path, near=None):
    """Best normalised template-match score for a reference crop (None if the ref file is missing)."""
    if not ref_path or not os.path.exists(ref_path):
        return None
    ref = cv2.imread(ref_path)
    if near:  # restrict to the neighbourhood of the detected button
        cx, cy = near
        m = max(ref.shape[:2])
        img = img[max(cy - m, 0):cy + m, max(cx - m, 0):cx + m]
    if img.shape[0] < ref.shape[0] or img.shape[1] < ref.shape[1]:
        return None
    return round(float(cv2.matchTemplate(img, ref, cv2.TM_CCOEFF_NORMED).max()), 2)


def composer_state(img, refs, cfg):
    """refs = dict(idle=path, busy=path) reference crops ('' = none). Returns (state, info): busy / done / unknown."""
    bcfg = cfg["button"]
    btn = find_button(img, bcfg)
    if btn is None:
        return "unknown", dict(reason="no round blue button found")
    glyph = classify_glyph(btn, bcfg)
    near = (btn["cx"], btn["cy"])
    idle = match_ref(img, refs.get("idle", ""), near)
    busy = match_ref(img, refs.get("busy", ""), near)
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


def ocr_lines(img_bgr, scale=2):
    """OCR a BGR image. Returns [(text, y_top, y_bottom)] in the input image's pixel units."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    if gray.mean() < 128:
        gray = 255 - gray  # dark theme -> dark text on light, which Windows OCR prefers
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    ok, png = cv2.imencode(".png", gray)
    return [(t, y0 / scale, y1 / scale) for t, y0, y1 in asyncio.run(_ocr_async(png.tobytes()))]


def banner_ocr(img, btn, cfg, regex):
    """OCR the strip just above the composer for `regex` (e.g. a usage-limit banner)."""
    o = cfg["ocr"]
    if not o["enabled"] or btn is None:
        return dict(banner=None)
    top, bottom = o["above_button_px"]
    y0, y1 = max(btn["cy"] - top, 0), max(btn["cy"] - bottom, 1)
    lines = ocr_lines(img[y0:y1], o["scale"])
    s_top, s_bot = o["banner_strip_above_button_px"]
    sy0, sy1 = btn["cy"] - s_top, btn["cy"] - s_bot
    banner = None
    for text, a, b in lines:
        ymid = y0 + (a + b) / 2
        if regex and re.search(regex, text, re.I) and sy0 <= ymid <= sy1:
            banner = text
    return dict(banner=banner)


def annotate(img, btn, strip=None):
    """Debug overlay: green circle on the detected button, red box on the banner strip."""
    out = img.copy()
    if btn:
        cv2.circle(out, (btn["cx"], btn["cy"]), btn["r"] + 6, (0, 255, 0), 2)
        if strip:
            cv2.rectangle(out, (0, btn["cy"] - strip[0]), (out.shape[1] - 1, btn["cy"] - strip[1]), (0, 0, 255), 2)
    return out



# ---------------------------------------------------------------- window list (for the GUI picker)
def list_windows(exclude_titles=("Program Manager",)):
    """Visible top-level windows worth relaying to/from: [dict(hwnd, title, exe, size)]. Read-only."""
    out = []
    dwm = ctypes.windll.dwmapi

    def cb(h, _):
        if not win32gui.IsWindowVisible(h):
            return
        title = win32gui.GetWindowText(h).strip()
        if not title or title in exclude_titles or win32process.GetWindowThreadProcessId(h)[1] == os.getpid():
            return
        if win32gui.GetWindowLong(h, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
            return
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)   # DWMWA_CLOAKED (hidden UWP ghosts)
        l, t, r, b = win32gui.GetWindowRect(h)
        if cloaked.value or (r - l) < 120 or (b - t) < 80:
            return
        out.append(dict(hwnd=h, title=title, exe=exe_of(h), size=(r - l, b - t)))

    win32gui.EnumWindows(cb, None)
    return sorted(out, key=lambda w: (os.path.basename(w["exe"]).lower(), w["title"].lower()))


def window_rect(hwnd):
    """(left, top, right, bottom) in physical pixels, or None."""
    try:
        return win32gui.GetWindowRect(hwnd)
    except Exception:
        return None
