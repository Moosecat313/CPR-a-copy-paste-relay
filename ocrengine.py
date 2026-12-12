"""ocrengine.py -- offline OCR with system or bundled engine."""

import os
import sys
import threading

import detect

_lock = threading.Lock()
_api = None
_api_err = None
_sys_ok = None

INVERT = bytes(range(255, -1, -1))


def data_dir():
    """Return the first candidate folder containing eng.traineddata, else None."""
    candidates = []
    env = os.environ.get("CPR_OCR_DATA", "")
    if env:
        candidates.append(env)
    if getattr(sys, "frozen", False):
        meipass = os.path.join(getattr(sys, "_MEIPASS", ""), "ocrdata")
        candidates.append(meipass)
        exe_dir = os.path.join(
            os.path.dirname(os.path.abspath(sys.executable)), "ocrdata"
        )
        candidates.append(exe_dir)
    script_dir = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "ocrdata"
    )
    candidates.append(script_dir)
    for d in candidates:
        if d and os.path.isfile(os.path.join(d, "eng.traineddata")):
            return d
    return None


def _bundled_api():
    """Lazily initialise the bundled OCR engine. Returns API or None."""
    global _api, _api_err
    if _api is not None or _api_err is not None:
        return _api
    try:
        import tesserocr
        d = data_dir()
        if d is None:
            _api_err = "language file ocrdata/eng.traineddata not found"
            return None
        _api = tesserocr.PyTessBaseAPI(
            path=d + os.sep,
            lang="eng",
            psm=tesserocr.PSM.SINGLE_BLOCK,
            oem=tesserocr.OEM.LSTM_ONLY,
        )
    except Exception as e:
        _api_err = f"bundled OCR engine unavailable: {e}"
        return _api
    return _api


def bundled_available():
    """Return True if the bundled OCR engine loaded successfully."""
    return _bundled_api() is not None


def bundled_error():
    """Return the error string from the bundled engine, or None."""
    _bundled_api()
    return _api_err


def system_available():
    """Return True if the Windows system OCR engine is available."""
    global _sys_ok
    if _sys_ok is not None:
        return _sys_ok
    try:
        from winrt.windows.media.ocr import OcrEngine
        _sys_ok = (
            OcrEngine.try_create_from_user_profile_languages() is not None
        )
    except Exception:
        _sys_ok = False
    return _sys_ok


def grey_for_ocr(img):
    """Extract a greyscale byte buffer from *img* for OCR.

    Uses the green channel as a fast luma approximation.  If the mean
    intensity is below 128 (light text on dark background) the values are
    inverted so the result is dark text on a light background.
    """
    if img.w == 0 or img.h == 0:
        return b""
    g = img.buf[1::4]
    if len(g) == 0:
        return b""
    mean = sum(g) / len(g)
    if mean < 128:
        return g.translate(INVERT)
    return bytes(g)


def bundled_lines(img, scale=1):
    """Run the bundled OCR engine on *img*.

    Returns a list of ``(text, y_top, y_bottom)`` tuples where coordinates
    are in original image pixel space.
    """
    if img.w == 0 or img.h == 0:
        return []
    api = _bundled_api()
    if api is None:
        raise RuntimeError(_api_err)

    g = grey_for_ocr(img)
    w, h = img.w, img.h
    s = max(1, int(scale))

    if s > 1:
        # Nearest-neighbour upscale: repeat each row s times vertically
        # and each byte s times horizontally.
        rows = []
        for y in range(h):
            row = g[y * w:(y + 1) * w]
            upscaled_row = bytes(
                v for v in row for _ in range(s)
            )
            rows.append(upscaled_row * s)
        g = b"".join(rows)
        w2, h2 = w * s, h * s
    else:
        w2, h2 = w, h

    import tesserocr

    out = []
    with _lock:
        api.SetImageBytes(g, w2, h2, 1, w2)
        api.SetSourceResolution(96 * s)
        api.Recognize()
        level = tesserocr.RIL.TEXTLINE
        for r in tesserocr.iterate_level(api.GetIterator(), level):
            try:
                t = r.GetUTF8Text(level).strip()
                bb = r.BoundingBox(level)
            except RuntimeError:
                continue
            if t and bb:
                out.append((t, bb[1] / s, bb[3] / s))
    return out


def active(o):
    """Determine which engine will run.

    Returns ``"system"``, ``"bundled"``, or ``"none"``.
    """
    want = o.get("engine", "system")
    order_map = {
        "bundled": ("bundled", "system"),
        "auto": ("system", "bundled"),
    }
    order = order_map.get(want, ("system", "bundled"))
    for name in order:
        if name == "system" and system_available():
            return "system"
        if name == "bundled" and bundled_available():
            return "bundled"
    return "none"


def reader(o):
    """Return a callable ``(img) -> [(text, y_top, y_bottom)]`` for *o*."""
    name = active(o)
    if name == "bundled":
        return lambda img: bundled_lines(img, o.get("bundled_scale", 1))
    if name == "system":
        return lambda img: detect.ocr_lines(img, o.get("scale", 2))
    return lambda img: []


def describe(o):
    """Return a short human-readable description of the active engine."""
    name = active(o)
    if name == "bundled":
        return "bundled (offline)"
    if name == "system":
        return "system (Windows)"
    return f"none: {bundled_error()}"
