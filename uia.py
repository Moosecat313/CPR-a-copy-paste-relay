"""UIA (pywinauto) targets + actions + clipboard for the relay. Reading functions are side-effect free;
only copy_via / paste / send change anything (clipboard, focus, keystrokes)."""
import ctypes, re, time
import win32clipboard, win32con, win32gui
from pywinauto import Desktop
from pywinauto.keyboard import send_keys


class Halt(Exception):
    """Raised for any condition where the relay must stop (safety)."""


class Item:
    def __init__(self, idx, ctype, name, rect, wrapper):
        self.idx, self.ctype, self.name, self.rect, self.w = idx, ctype, name, rect, wrapper

    def __repr__(self):
        r = self.rect
        return f"#{self.idx} {self.ctype} {self.name[:40]!r} (L{r.left},T{r.top},R{r.right},B{r.bottom})"


def snapshot(hwnd, min_elements=60):
    """Flat list of UIA elements in tree order. Some apps only expose their accessibility tree after the first query,
    so a tiny first result is retried once."""
    w = Desktop(backend="uia").window(handle=hwnd)
    for attempt in (1, 2):
        out = []
        for i, e in enumerate(w.descendants()):
            try:
                ei = e.element_info
                out.append(Item(i, ei.control_type, ei.name or "", ei.rectangle, e))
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
    """The composer: the last Edit with this name (exact, or 're:<regex>'); name '' = the last Edit in the window."""
    c = [it for it in items if it.ctype == "Edit" and (not name or _name_match(it.name, name))]
    if not c and name:  # some Electron apps expose the composer as a Document
        c = [it for it in items if it.ctype == "Document" and _name_match(it.name, name)]
    return c[-1] if c else None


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
    h = hashlib.sha1()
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


def current_banner(items, edit, gap_px, regex, copy_names=()):
    """Stop text counts only if it is near the composer or after every message item (not history).
    'Message items' = Copy-type buttons / 'Worked for' buttons; apps without them use 'last text above the composer'."""
    if not regex:
        return None
    pats = [re.escape(x) for x in copy_names if x] + [r"Worked for.*"]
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
    ("composer", lambda it: it.ctype == "Edit"),
    ("copy", lambda it: it.ctype == "Button" and re.search(r"copy", it.name, re.I)),
    ("send/stop", lambda it: it.ctype == "Button" and re.search(r"\b(send|stop|submit|cancel|interrupt|generat|regenerate)\w*", it.name, re.I)),
    ("voice/other", lambda it: it.ctype == "Button" and re.search(r"voice|dictat|mic\b|attach|add files", it.name, re.I)),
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
            win32clipboard.OpenClipboard()
            try:
                return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT) if \
                    win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT) else ""
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            time.sleep(0.1)
    return ""


def clip_set(text):
    for _ in range(10):
        try:
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                return
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            time.sleep(0.1)
    raise Halt("could not write the clipboard")


# ---------------------------------------------------------------- actions
def foreground(hwnd):
    """Bring a window to the foreground (restore if minimised). True if it ended up in front."""
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)       # ALT tap lets SetForegroundWindow through
    ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    for _ in range(10):
        time.sleep(0.1)
        if win32gui.GetForegroundWindow() == hwnd:
            return True
    return False


def copy_via(item, hwnd, wait_s, click_fallback, log):
    """Invoke a Copy button and return the clipboard text. Verifies the clipboard sequence number changed
    and the text is non-empty. Falls back to a real mouse click if Invoke did not change the clipboard."""
    if not foreground(hwnd):  # some apps only allow clipboard writes from a focused window
        raise Halt("could not bring the source window to the foreground")
    seq0, prev = clip_seq(), clip_get()

    def changed():
        end = time.time() + wait_s
        while time.time() < end:
            if clip_seq() != seq0 and clip_get().strip():
                return True
            time.sleep(0.1)
        return False

    try:
        item.w.invoke()
        log.info("  invoked %s", item)
    except Exception as e:
        log.warning("  invoke failed (%r)", e)
    ok = changed()
    if not ok and click_fallback:
        log.warning("  clipboard unchanged after Invoke -> real mouse click on the Copy button")
        item.w.click_input()
        ok = changed()
    text = clip_get()
    if not ok or not text.strip():
        raise Halt("clipboard did not change / is empty after Copy")
    if text == prev:
        log.warning("  copied text equals the previous clipboard text")
    return text


def _norm(s):
    return re.sub(r"\s+", " ", s).strip()


def paste_text(win_hwnd, find_edit_fn, text, u, log, confirm, pixel_nonempty=None):
    """Focus the composer, Ctrl+V, verify it took. Never sends Enter (see send_enter)."""
    if not foreground(win_hwnd):
        raise Halt("could not bring the destination window to the foreground")
    edit = find_edit_fn()
    if edit is None:
        raise Halt("destination composer (Edit) not found")
    if edit_text(edit):
        raise Halt("destination composer is not empty (would clobber a draft)")
    if clip_get() != text:
        clip_set(text)
        log.info("  clipboard had changed since the copy; re-set it to the relay text")
    confirm(f"PASTE {len(text)} chars into '{edit.name}'")
    edit.w.set_focus()
    time.sleep(0.2)
    if win32gui.GetForegroundWindow() != win_hwnd:
        raise Halt("destination window lost the foreground before paste")
    try:
        focused = edit.w.has_keyboard_focus()
    except Exception:
        focused = None
    log.info("  composer focused=%s; sending Ctrl+V", focused)
    if focused is False:
        raise Halt("composer did not take keyboard focus")
    send_keys("^v", pause=0.05)
    if _verify_text(find_edit_fn, text, u["paste_wait_s"], pixel_nonempty):
        return
    if u["paste_value_fallback"]:
        log.warning("  Ctrl+V not visible in composer -> trying UIA ValuePattern.SetValue")
        edit = find_edit_fn()
        edit.w.iface_value.SetValue(text)
        if _verify_text(find_edit_fn, text, u["paste_wait_s"], pixel_nonempty):
            return
    raise Halt("paste could not be verified in the composer")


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
    confirm("SEND (press Enter in the composer)")
    if win32gui.GetForegroundWindow() != win_hwnd:
        raise Halt("destination window lost the foreground before Enter")
    send_keys("{ENTER}", pause=0.05)
    end = time.time() + u["sent_wait_s"]
    while time.time() < end:
        e = find_edit_fn()
        if e is not None and not edit_text(e):
            log.info("  composer cleared -> message sent")
            return
        time.sleep(0.3)
    raise Halt("composer still has text after Enter (not sent?)")
