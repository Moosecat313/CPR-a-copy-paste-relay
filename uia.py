"""UI Automation targets + actions + clipboard for the relay. Reading functions are side-effect free;
only copy_via / paste / send change anything (clipboard, focus, keystrokes).
0.8.1: UI Automation is used directly through comtypes, and the clipboard, focus, keys and clicks through ctypes, the
same Windows calls (in the same order, with the same pauses) the earlier helper libraries made."""
import ctypes, re, sys, time
from ctypes import wintypes
if not hasattr(sys, "coinit_flags"):
    sys.coinit_flags = 0       # COM in the importing (main) thread stays multithreaded, as before
import comtypes, comtypes.client  # noqa: E402

# ---------------------------------------------------------------- Windows API (own instances: prototypes stay local)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_H = wintypes.HANDLE
for _n, _res, _args in (
        ("GetForegroundWindow", wintypes.HWND, ()), ("IsIconic", wintypes.BOOL, (wintypes.HWND,)),
        ("ShowWindow", wintypes.BOOL, (wintypes.HWND, ctypes.c_int)), ("SetForegroundWindow", wintypes.BOOL, (wintypes.HWND,)), ("BringWindowToTop", wintypes.BOOL, (wintypes.HWND,)),
        ("OpenClipboard", wintypes.BOOL, (wintypes.HWND,)), ("CloseClipboard", wintypes.BOOL, ()),
        ("EmptyClipboard", wintypes.BOOL, ()), ("IsClipboardFormatAvailable", wintypes.BOOL, (wintypes.UINT,)),
        ("GetClipboardData", _H, (wintypes.UINT,)), ("SetClipboardData", _H, (wintypes.UINT, _H)),
        ("EnumClipboardFormats", wintypes.UINT, (wintypes.UINT,)), ("MapVirtualKeyW", wintypes.UINT, (wintypes.UINT, wintypes.UINT)),
        ("VkKeyScanW", ctypes.c_short, (wintypes.WCHAR,)), ("SetCursorPos", wintypes.BOOL, (ctypes.c_int, ctypes.c_int)),
        ("GetCursorPos", wintypes.BOOL, (ctypes.POINTER(wintypes.POINT),)), ("GetDoubleClickTime", wintypes.UINT, ()),
        ("keybd_event", None, (ctypes.c_ubyte, ctypes.c_ubyte, wintypes.DWORD, ctypes.c_size_t)),
        ("mouse_event", None, (wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t))):
    _f = getattr(_u32, _n); _f.restype = _res; _f.argtypes = _args
for _n, _res, _args in (("GlobalAlloc", _H, (wintypes.UINT, ctypes.c_size_t)), ("GlobalLock", ctypes.c_void_p, (_H,)),
                        ("GlobalUnlock", wintypes.BOOL, (_H,)), ("GlobalFree", _H, (_H,)), ("GlobalSize", ctypes.c_size_t, (_H,))):
    _f = getattr(_k32, _n); _f.restype = _res; _f.argtypes = _args
CF_TEXT, CF_OEMTEXT, CF_UNICODETEXT, CF_LOCALE = 1, 7, 13, 16
SW_RESTORE, GMEM_MOVEABLE, KEYEVENTF_KEYUP, VK_CONTROL, VK_RETURN = 9, 0x0002, 0x0002, 0x11, 0x0D
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004


def _check(ok):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    return ok


def _fg():
    return _u32.GetForegroundWindow() or 0


# ---------------------------------------------------------------- UI Automation (comtypes)
comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as _C  # noqa: E402
_IUIA = comtypes.CoCreateInstance(_C.CUIAutomation._reg_clsid_, interface=_C.IUIAutomation, clsctx=comtypes.CLSCTX_INPROC_SERVER)
_TRUE = _IUIA.CreateTrueCondition()
_CTYPES = {getattr(_C, a): a[4:-13] for a in dir(_C) if a.startswith("UIA_") and a.endswith("ControlTypeId")}   # 50004 -> "Edit"


class NoPattern(Exception):
    """The element does not offer that UI Automation pattern (e.g. no Value on a button)."""


def _pattern(e, pid, iface):
    p = e.GetCurrentPattern(pid)
    if not p:
        raise NoPattern(iface.__name__)
    return p.QueryInterface(iface)


class Rect:
    __slots__ = ("left", "top", "right", "bottom")

    def __init__(self, r):
        self.left, self.top, self.right, self.bottom = r.left, r.top, r.right, r.bottom

    def width(self):
        return self.right - self.left

    def height(self):
        return self.bottom - self.top

    def __repr__(self):
        return f"(L{self.left}, T{self.top}, R{self.right}, B{self.bottom})"


class Element:
    """One UI Automation element: the few reads and actions CPR uses."""
    __slots__ = ("e",)

    def __init__(self, e):
        self.e = e

    @property
    def iface_value(self):
        return _pattern(self.e, _C.UIA_ValuePatternId, _C.IUIAutomationValuePattern)

    def invoke(self):
        _pattern(self.e, _C.UIA_InvokePatternId, _C.IUIAutomationInvokePattern).Invoke()

    def set_focus(self):
        try:
            self.e.SetFocus()
        except comtypes.COMError:
            pass    # as before: not fatal here; the focus and foreground checks that follow decide

    def has_keyboard_focus(self):
        return self.e.CurrentHasKeyboardFocus == 1

    def click_input(self):
        """A real left click at the element's centre (pointer moved there first)."""
        r = self.e.CurrentBoundingRectangle
        x, y = r.left + int((r.right - r.left) / 2), r.top + int((r.bottom - r.top) / 2)
        while 0 < user_idle_s() * 1000 < _u32.GetDoubleClickTime():   # don't turn it into a double click
            time.sleep(0.09)
        for _ in (1, 2):
            _u32.SetCursorPos(x, y); time.sleep(0.01)
            pt = wintypes.POINT(); _u32.GetCursorPos(ctypes.byref(pt))
            if (pt.x, pt.y) == (x, y):
                break
        _u32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0); _u32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        time.sleep(0.09)


def _key(vk, up=False):
    _u32.keybd_event(vk, _u32.MapVirtualKeyW(vk, 0) & 0xFF, KEYEVENTF_KEYUP if up else 0, 0)


def _send_ctrl_v(pause=0.05):
    """Ctrl down, V down+up, Ctrl up, with a pause after each step."""
    vk = _u32.VkKeyScanW("v") & 0xFF
    _key(VK_CONTROL); time.sleep(pause)
    _key(vk); _key(vk, up=True); time.sleep(pause)
    _key(VK_CONTROL, up=True); time.sleep(pause)


def _send_enter_key(pause=0.05):
    _key(VK_RETURN); _key(VK_RETURN, up=True); time.sleep(pause)


class Halt(Exception):
    """Raised for any condition where the relay must stop (safety). `code` selects the plain-language
    explanation in messages.py; `extra` carries details for it (who, n, detail)."""
    def __init__(self, msg, code=None, **extra):
        super().__init__(msg); self.code, self.extra = code, extra


class Skip(Exception):
    """Step mode: you chose Skip at the paste prompt; nothing was pasted."""


OWN_CLIP = [None]     # clipboard sequence number right after CPR's own last write (or the Copy it triggered)
PRIVATE = [True]      # mark relayed clipboard text 'not for clipboard history / cloud clipboard' (privacy setting)
LAST_INJECT = [0.0]   # time of the last keystroke / click CPR itself sent (to tell your input from ours)


def _mark():
    LAST_INJECT[0] = time.time()


def user_idle_s():
    """Seconds since the last keyboard/mouse input of any kind (Windows GetLastInputInfo)."""
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LII(); li.cbSize = ctypes.sizeof(LII)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 999.0
    return max(0.0, (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0)


def user_active(within=2.0):
    """True when YOU (not CPR) used the keyboard or mouse in the last `within` seconds."""
    idle = user_idle_s(); last_input = time.time() - idle
    return idle < within and last_input > LAST_INJECT[0] + 0.5


class Item:
    def __init__(self, idx, ctype, name, rect, wrapper):
        self.idx, self.ctype, self.name, self.rect, self.w = idx, ctype, name, rect, wrapper

    def __repr__(self):
        r = self.rect
        return f"#{self.idx} {self.ctype} {self.name[:40]!r} (L{r.left},T{r.top},R{r.right},B{r.bottom})"


def snapshot(hwnd, min_elements=60):
    """Flat list of UIA elements in tree order. Some apps only expose their accessibility tree after the first query,
    so a tiny first result is retried once."""
    try:
        root = _IUIA.ElementFromHandle(hwnd)
    except (comtypes.COMError, ValueError, OSError):     # window busy or just closed: one short retry, then nothing
        time.sleep(0.3)
        try: root = _IUIA.ElementFromHandle(hwnd)
        except (comtypes.COMError, ValueError, OSError): return []
    for attempt in (1, 2):
        out = []
        try:
            arr = root.FindAll(_C.TreeScope_Descendants, _TRUE)
            n = arr.Length if arr else 0
        except (comtypes.COMError, ValueError):
            n = 0
        for i in range(n):
            try:
                e = arr.GetElement(i)
                out.append(Item(i, _CTYPES.get(e.CurrentControlType), e.CurrentName or "", Rect(e.CurrentBoundingRectangle), Element(e)))
            except Exception:
                pass
        if len(out) >= min_elements or attempt == 2:
            return out
        time.sleep(2.5)


def _is(it, ctype, pattern):
    return it.ctype == ctype and re.fullmatch(pattern, it.name.strip(), re.I) is not None


def _name_match(name, spec):
    """spec: '' (anything) | 're:<regex>' | exact text (case-insensitive)."""
    name = name.strip()
    if spec.startswith("re:"):
        return re.search(spec[3:], name, re.I) is not None
    return name.lower() == spec.strip().lower()


def find_edit(items, name):
    """The composer: the last Edit with this name (exact, or 're:<regex>'). With name '' it is the chat box: of the
    visible Edits (or Documents, if there are none) the lowest one on screen, so a search box at the top never wins."""
    if name:
        c = [it for it in items if it.ctype == "Edit" and _name_match(it.name, name)]
        if not c:  # some apps expose the composer as a Document
            c = [it for it in items if it.ctype == "Document" and _name_match(it.name, name)]
        return c[-1] if c else None
    for ct in ("Edit", "Document"):
        c = [it for it in items if it.ctype == ct and it.rect.right > it.rect.left and it.rect.bottom > it.rect.top]
        if c:
            return max(c, key=lambda it: (it.rect.bottom, it.idx))
    return None


def last_index(items, ctype, pattern):
    idx = [n for n, it in enumerate(items) if _is(it, ctype, pattern)]
    return idx[-1] if idx else -1


def _re(name):
    return re.escape(name.strip()) if name else r"(?!)"   # empty name never matches


def last_writing_copy(items, cp):
    """mode after_label: Copy button on the header row of the LAST label (e.g. 'Writing') in tree order."""
    n = last_index(items, "Text", _re(cp["label"]))
    if n < 0:
        return None, f"no '{cp['label']}' label in the window"
    label = items[n]
    if cp.get("require_after_last_user_msg") and cp.get("user_msg_copy") and last_index(items, "Button", _re(cp["user_msg_copy"])) > n:
        return None, f"last '{cp['label']}' box is older than your last message (latest reply has none)"
    for it in items[n + 1:]:
        if _is(it, "Button", _re(cp["button"])):
            if abs(it.rect.top - label.rect.top) > 80:
                return None, f"first {cp['button']} after '{cp['label']}' is not on its header row ({it})"
            return it, f"label {label}"
    return None, f"no {cp['button']} button after the last '{cp['label']}' label"


def last_reply_copy(items, cp):
    """mode last_button: the last button called cp['button'], which must come after the last user-message copy button."""
    n = last_index(items, "Button", _re(cp["button"]))
    if n < 0:
        return None, f"no {cp['button']} button in the window"
    if cp.get("user_msg_copy") and last_index(items, "Button", _re(cp["user_msg_copy"])) > n:
        return None, "latest item is your message, no reply after it yet"
    return items[n], "ok"


def _above_composer(items, edit):
    top = edit.rect.top if edit is not None else None
    return [it for it in items if it.ctype == "Text" and it.name.strip() and (top is None or it.rect.bottom <= top + 4)]


def last_text(items, edit, cp):
    """mode last_text: the last Text element (>= min_chars) above the composer; with block_gap_px > 0 the
    consecutive elements above it (vertical gap <= block_gap_px) are joined. Returns (text, reason)."""
    texts = _above_composer(items, edit)
    long_ = [it for it in texts if len(it.name.strip()) >= cp.get("min_chars", 20)]
    if not long_:
        return None, "no message text found above the composer"
    last = long_[-1]; block = [last]; gap = cp.get("block_gap_px", 0)
    if gap > 0:
        pos = texts.index(last)
        for prev in reversed(texts[:pos]):
            if block[0].rect.top - prev.rect.bottom <= gap: block.insert(0, prev)
            else: break
    return "\n".join(it.name.strip() for it in block), f"{len(block)} text element(s), last {last}"


def text_signature(items, edit):
    """Hash of the visible message text above the composer; a change means the app is still producing output."""
    import hashlib
    h = hashlib.sha1(usedforsecurity=False)
    for it in _above_composer(items, edit):
        h.update(it.name.encode("utf-8", "ignore")); h.update(b"\x00")
    return h.hexdigest()


def stop_button(items, edit, regex):
    """A visible Stop-like button within the composer band => busy."""
    if edit is None or not regex:
        return None
    top, bot = edit.rect.top - 80, edit.rect.bottom + 80
    for it in items:
        if it.ctype == "Button" and top <= it.rect.top <= bot and re.search(regex, it.name.strip(), re.I):
            return it
    return None


def current_banner(items, edit, gap_px, regex, copy_names=(), extra_item_regex=""):
    """Stop text counts only if it is near the composer or after every message item (not history).
    'Message items' = the profile's Copy-type buttons, plus buttons matching the profile's optional
    'message_item_regex'; apps without them use 'last text above the composer'."""
    if not regex:
        return None
    pats = [re.escape(x) for x in copy_names if x] + ([extra_item_regex] if extra_item_regex else [])
    last_msg = max((n for n, it in enumerate(items) if it.ctype == "Button" and
                    any(re.fullmatch(pt, it.name.strip(), re.I) for pt in pats)), default=-1)
    texts = _above_composer(items, edit)
    last_text_idx = max((it.idx for it in texts), default=-1)
    for n, it in enumerate(items):
        if it.ctype == "Text" and re.search(regex, it.name, re.I):
            near = edit is not None and 0 <= edit.rect.top - it.rect.bottom <= gap_px
            after = n > last_msg if last_msg >= 0 else it.idx >= last_text_idx
            if near or after:
                return it.name
    return None


def edit_text(edit):
    """Current composer text ('' when empty or only the placeholder)."""
    try:
        v = edit.w.iface_value.CurrentValue or ""
    except Exception:
        v = ""
    v = v.strip()
    return "" if v == edit.name.strip() else v


# ---------------------------------------------------------------- probe (read-only, for the GUI)
PROBE_ROLES = [
    ("message box", lambda it: it.ctype == "Edit"),
    ("copy button", lambda it: it.ctype == "Button" and re.search(r"copy", it.name, re.I)),
    ("send/stop button", lambda it: it.ctype == "Button" and re.search(r"\b(send|stop|submit|cancel|interrupt|generat|regenerate)\w*", it.name, re.I)),
    ("message text", lambda it: it.ctype == "Text" and len(it.name.strip()) >= 20),
]


def probe(items):
    """Candidate elements for a profile: [dict(idx, role, ctype, name, rect)]. Never touches the app."""
    out = []
    for it in items:
        for role, fn in PROBE_ROLES:
            if fn(it):
                r = it.rect
                out.append(dict(idx=it.idx, role=role, ctype=it.ctype, name=it.name.strip(), rect=(r.left, r.top, r.right, r.bottom)))
                break
    return out


# ---------------------------------------------------------------- clipboard
def clip_seq():
    return ctypes.windll.user32.GetClipboardSequenceNumber()


def clip_get():
    for _ in range(10):
        try:
            _check(_u32.OpenClipboard(None))
            try:
                return _get_text() if _u32.IsClipboardFormatAvailable(CF_UNICODETEXT) else ""
            finally:
                _u32.CloseClipboard()
        except Exception:
            time.sleep(0.1)
    return ""


_EXCLUDE = {}


def _get_text():
    """CF_UNICODETEXT of the open clipboard (up to the first NUL)."""
    h = _check(_u32.GetClipboardData(CF_UNICODETEXT))
    p = _check(_k32.GlobalLock(h))
    try:
        return ctypes.wstring_at(p, _k32.GlobalSize(h) // 2).split("\0", 1)[0]
    finally:
        _k32.GlobalUnlock(h)


def _set_data(fmt, data):
    """Put str (as UTF-16 + NUL) or bytes on the open clipboard under `fmt`."""
    raw = (data + "\0").encode("utf-16-le") if isinstance(data, str) else bytes(data)
    h = _check(_k32.GlobalAlloc(GMEM_MOVEABLE, len(raw)))
    try:
        p = _check(_k32.GlobalLock(h)); ctypes.memmove(p, raw, len(raw)); _k32.GlobalUnlock(h)
        _check(_u32.SetClipboardData(fmt, h))
    except Exception:
        _k32.GlobalFree(h); raise


def _private_formats():
    """Clipboard formats that ask Windows clipboard history, cloud clipboard and clipboard monitors to skip an entry."""
    if not _EXCLUDE:
        reg = ctypes.windll.user32.RegisterClipboardFormatW
        _EXCLUDE.update(monitor=reg("ExcludeClipboardContentFromMonitorProcessing"),
                        history=reg("CanIncludeInClipboardHistory"), cloud=reg("CanUploadToCloudClipboard"))
    return _EXCLUDE


def clip_set(text, private=None):
    """Put text on the clipboard. private=True also marks it 'do not keep in clipboard history / cloud clipboard'."""
    private = PRIVATE[0] if private is None else private
    for _ in range(10):
        try:
            _check(_u32.OpenClipboard(None))
            try:
                _check(_u32.EmptyClipboard())
                _set_data(CF_UNICODETEXT, text)
                if private:
                    try:
                        f = _private_formats(); zero = b"\x00\x00\x00\x00"
                        _set_data(f["history"], zero)
                        _set_data(f["cloud"], zero)
                        _set_data(f["monitor"], b"\x00")
                    except Exception:
                        pass
            finally:
                _u32.CloseClipboard()
            OWN_CLIP[0] = clip_seq()
            return
        except Exception:
            time.sleep(0.1)
    raise Halt("could not write the clipboard", code="clipboard")


def clip_snapshot():
    """What was on the clipboard before the relay touched it: dict(text, other) - other=True when there was
    something besides text (an image, files), which CPR cannot put back."""
    for _ in range(10):
        try:
            _check(_u32.OpenClipboard(None))
            try:
                fmts, f = [], 0
                while True:
                    ctypes.set_last_error(0)
                    f = _u32.EnumClipboardFormats(f)
                    if not f:
                        if ctypes.get_last_error():
                            raise ctypes.WinError(ctypes.get_last_error())
                        break
                    fmts.append(f)
                text = _get_text() if CF_UNICODETEXT in fmts else None
                textish = {CF_UNICODETEXT, CF_TEXT, CF_OEMTEXT, CF_LOCALE}
                OWN_CLIP[0] = None
                return dict(text=text, other=any(x not in textish and x < 0xC000 for x in fmts))
            finally:
                _u32.CloseClipboard()
        except Exception:
            time.sleep(0.1)
    return None


def clip_restore(snap, log=None):
    """Put the earlier clipboard text back (kept out of clipboard history so it isn't duplicated there).
    If there was no text before, empty the clipboard so the relayed text doesn't linger."""
    if not snap:
        return
    if OWN_CLIP[0] is None:
        return                                  # CPR never changed the clipboard: nothing to put back
    if clip_seq() != OWN_CLIP[0]:               # something else copied since CPR's last write: that wins
        if log: log.info("  clipboard left as is: something new was copied while CPR worked")
        return
    try:
        if snap.get("text") is not None:
            clip_set(snap["text"], private=True)
            if log: log.info("  clipboard restored to what you had before")
        else:
            _check(_u32.OpenClipboard(None))
            try:
                _check(_u32.EmptyClipboard())
            finally:
                _u32.CloseClipboard()
            if log: log.info("  clipboard emptied (it held %s before)", "an image or files that CPR can't put back" if snap.get("other") else "nothing")
    except Exception as e:
        if log: log.warning("  could not restore the clipboard: %s", e)


# ---------------------------------------------------------------- actions
def foreground(hwnd):
    """Bring a window to the foreground (restore if minimised). True if it ended up in front."""
    if _fg() == hwnd and not _u32.IsIconic(hwnd):
        return True
    if _u32.IsIconic(hwnd):
        _u32.ShowWindow(hwnd, SW_RESTORE)
    _mark()
    ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)       # ALT tap lets SetForegroundWindow through
    ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
    for attempt in (1, 2):                 # Windows may refuse the first request; one more try, then give up
        _u32.SetForegroundWindow(hwnd)
        for _ in range(10):
            time.sleep(0.1)
            if _fg() == hwnd:
                return True
        if attempt == 1:
            _u32.BringWindowToTop(hwnd); _mark()
            ctypes.windll.user32.keybd_event(0x12, 0, 0, 0); ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
    return False


def copy_via(item, hwnd, wait_s, click_fallback, log):
    """Invoke a Copy button and return the clipboard text. Verifies the clipboard sequence number changed
    and the text is non-empty. Falls back to a real mouse click if Invoke did not change the clipboard."""
    if not foreground(hwnd):  # some apps only allow clipboard writes from a focused window
        raise Halt("could not bring the source window to the foreground", code="foreground", who="src")
    seq0, prev = clip_seq(), clip_get()

    def changed():
        end = time.time() + wait_s
        while time.time() < end:
            s = clip_seq()
            if s != seq0 and clip_get().strip():
                time.sleep(0.15)                 # let an app that writes in several steps finish
                if clip_seq() == s:
                    return True
                continue
            time.sleep(0.1)
        return False

    try:
        _mark(); item.w.invoke()
        log.info("  invoked %s", item)
    except Exception as e:
        log.warning("  invoke failed (%r)", e)
    ok = changed()
    if not ok and click_fallback:
        log.warning("  clipboard unchanged after Invoke -> real mouse click on the Copy button")
        _mark(); item.w.click_input()
        ok = changed()
    text = clip_get(); OWN_CLIP[0] = clip_seq()
    if not ok or not text.strip():
        raise Halt("clipboard did not change / is empty after Copy", code="copy_failed")
    if text == prev:
        log.warning("  copied text equals the previous clipboard text")
    return text


def _norm(s):
    return re.sub(r"\s+", " ", s).strip()


def paste_text(win_hwnd, find_edit_fn, text, u, log, confirm, pixel_nonempty=None, progress=None):
    """Focus the composer, Ctrl+V, verify it took. Never sends Enter (see send_enter).
    confirm('paste', composer=...) may raise Skip (nothing pasted) or Halt (stopped)."""
    if not foreground(win_hwnd):
        raise Halt("could not bring the destination window to the foreground", code="foreground", who="dest")
    edit = find_edit_fn()
    if edit is None:
        raise Halt("destination composer (Edit) not found", code="no_composer")
    if edit_text(edit):
        raise Halt("destination composer is not empty (would clobber a draft)", code="composer_not_empty")
    confirm("paste", composer=edit.name)
    if not foreground(win_hwnd):          # you may have clicked elsewhere while the prompt was up
        raise Halt("could not bring the destination window to the foreground", code="foreground", who="dest")
    edit = find_edit_fn()
    if edit is None:
        raise Halt("destination composer (Edit) not found", code="no_composer")
    if edit_text(edit):
        raise Halt("destination composer is not empty (would clobber a draft)", code="composer_not_empty")
    if clip_get() != text:
        clip_set(text)
        log.info("  clipboard set to the relay text")
    _mark(); edit.w.set_focus()
    time.sleep(0.2)
    if _fg() != win_hwnd:
        raise Halt("destination window lost the foreground before paste", code="lost_focus")
    try:
        focused = edit.w.has_keyboard_focus()
    except Exception:
        focused = None
    log.info("  composer focused=%s; sending Ctrl+V", focused)
    if focused is False:
        raise Halt("composer did not take keyboard focus", code="no_focus")
    _mark(); _send_ctrl_v(); _mark()
    if progress is not None:
        progress["pasted"] = "maybe"
    if _verify_text(find_edit_fn, text, u["paste_wait_s"], pixel_nonempty):
        return
    if u["paste_value_fallback"]:
        log.warning("  Ctrl+V not visible in composer -> trying UIA ValuePattern.SetValue")
        edit = find_edit_fn()
        _mark(); edit.w.iface_value.SetValue(text)
        if _verify_text(find_edit_fn, text, u["paste_wait_s"], pixel_nonempty):
            return
    raise Halt("paste could not be verified in the composer", code="paste_unverified")


def _verify_text(find_edit_fn, text, wait_s, pixel_nonempty):
    end = time.time() + wait_s
    while time.time() < end:
        e = find_edit_fn()
        v = edit_text(e) if e else ""
        if v and _norm(text)[:25] in _norm(v):
            return True
        if v and pixel_nonempty and pixel_nonempty():
            return True
        time.sleep(0.3)
    return False


def send_enter(win_hwnd, find_edit_fn, u, log, confirm):
    confirm("send")
    if _fg() != win_hwnd:
        if not foreground(win_hwnd):
            raise Halt("destination window lost the foreground before Enter", code="lost_focus")
        e = find_edit_fn()
        if e is None:
            raise Halt("destination composer (Edit) not found", code="no_composer")
        _mark(); e.w.set_focus(); time.sleep(0.2)
        if _fg() != win_hwnd:
            raise Halt("destination window lost the foreground before Enter", code="lost_focus")
    _mark(); _send_enter_key(); _mark()
    end = time.time() + u["sent_wait_s"]
    while time.time() < end:
        e = find_edit_fn()
        if e is not None and not edit_text(e):
            log.info("  composer cleared -> message sent")
            return
        time.sleep(0.3)
    raise Halt("composer still has text after Enter (not sent?)", code="send_unverified")
