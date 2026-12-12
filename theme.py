"""CPR theme (tkinter / ttk), 0.10 style: graphite-on-black surfaces, one warm gold accent, green for "good",
red only for Stop and failure, the system UI font, and thin outline icons (icons.py).

Colours come from assets/tokens.json: a palette of named slots and roles that point at them. Every text pair the
UI uses is listed in tokens.json "pairs" and checked by the smoke test (text 7:1, captions 4.5:1, control edges 3:1).
Meaning never rides on colour alone: every state also has a symbol (\u2713 \u2717 \u26a0 ? \u25cf \u25a0) and words. When high
contrast is on in the system settings, every slot takes a system colour instead (Window, WindowText, GrayText,
Highlight, HighlightText, HotLight).

The widgets here are drawn with plain Tk so they look the same everywhere: flat buttons with a border and a 2 px
white focus ring, surface cards with a thin outline, segmented selectors, On / Off switches and a slider. Every
focusable widget carries a name (.a11y) used for its tooltip and the tests."""
import ctypes, json, os, sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
import icons, pngio

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(getattr(sys, "_MEIPASS", HERE), "assets")
TOKENS = json.load(open(os.path.join(ASSETS, "tokens.json"), encoding="utf-8"))
PALETTE = {k: v["hex"] for k, v in TOKENS["palette"].items() if not k.startswith("$")}
ROLES = TOKENS["roles"]
WIN = sys.platform == "win32"

C = {}                       # role -> colour in use (fixed palette, or system colours in high contrast)
STATE = {"hc": False, "scale": 1.0, "px": 1.0, "reduce_motion": False, "sim_hc": os.environ.get("CPR_HC", "")}
F = {}                       # type role -> tkfont.Font
_LOGO = {}

# ------------------------------------------------------------------ colours
_SYS = {"COLOR_WINDOW": 5, "COLOR_WINDOWTEXT": 8, "COLOR_HIGHLIGHT": 13, "COLOR_HIGHLIGHTTEXT": 14, "COLOR_GRAYTEXT": 17, "COLOR_HOTLIGHT": 26}
# a typical "High contrast black" scheme, used when CPR_HC=sim (screenshots and tests on a PC without high contrast on)
_SIM = {"COLOR_WINDOW": "#000000", "COLOR_WINDOWTEXT": "#FFFFFF", "COLOR_HIGHLIGHT": "#1AEBFF", "COLOR_HIGHLIGHTTEXT": "#000000",
        "COLOR_GRAYTEXT": "#3FF23F", "COLOR_HOTLIGHT": "#FFFF00"}


def hc_on():
    """True when Windows high contrast is on (SPI_GETHIGHCONTRAST)."""
    if STATE["sim_hc"]:
        return STATE["sim_hc"] != "0"
    if not WIN:
        return False
    class HC(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwFlags", ctypes.c_uint), ("lpszDefaultScheme", ctypes.c_wchar_p)]
    hc = HC(); hc.cbSize = ctypes.sizeof(HC)
    try:
        ctypes.windll.user32.SystemParametersInfoW(0x42, hc.cbSize, ctypes.byref(hc), 0)
        return bool(hc.dwFlags & 1)
    except Exception:
        return False


def sys_colour(name):
    if STATE["sim_hc"] and STATE["sim_hc"] != "0":
        return _SIM[name]
    v = ctypes.windll.user32.GetSysColor(_SYS[name])
    return "#%02X%02X%02X" % (v & 255, (v >> 8) & 255, (v >> 16) & 255)


def slots():
    """palette slot -> colour in use."""
    if not STATE["hc"]:
        return dict(PALETTE)
    m = TOKENS["hc"]
    return {k: sys_colour(m[k]) for k in PALETTE}


def refresh_colours():
    STATE["hc"] = hc_on(); s = slots()
    C.clear()
    for role, slot in ROLES.items():
        C[role] = s[slot]
    if STATE["hc"]:
        C["onAccent"] = C["onDanger"] = C["onPrimary"] = sys_colour(TOKENS["hc"]["onAccent"])
        C["link"] = sys_colour(TOKENS["hc"]["link"])
    else:
        C["link"] = s["text"]
    return C


def colours_in_use():
    """Every distinct colour the UI can paint right now (tested: only palette colours)."""
    return sorted({v.upper() for v in C.values()})


def luminance(hexc):
    def lin(c):
        c /= 255; return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def grey(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return round(0.299 * r + 0.587 * g + 0.114 * b)


def contrast(a, b):
    x, y = sorted((luminance(a), luminance(b)))
    return (y + 0.05) / (x + 0.05)


refresh_colours()


# ------------------------------------------------------------------ sizes, fonts
def px(n):
    """Pixels at 100% -> pixels on this screen."""
    return int(round(n * STATE["px"]))


def ipx(n):
    """Icon pixels: like px(), and icons also grow with the text size setting so they stay in step with the words."""
    return int(round(n * STATE["px"] * max(1.0, STATE.get("scale", 1.0))))


SP = {k: v for k, v in TOKENS["spacing"].items() if not k.startswith("$")}


def init(root, text_scale=1.0, reduce_motion=False):
    """Fonts, DPI scale, colours and the ttk style. Call once after creating the Tk root."""
    STATE["scale"] = float(text_scale or 1.0); STATE["reduce_motion"] = bool(reduce_motion)
    try: STATE["px"] = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except Exception: STATE["px"] = 1.0
    base = tkfont.nametofont("TkDefaultFont").actual()["family"]
    mono = "Consolas" if WIN else tkfont.nametofont("TkFixedFont").actual()["family"]
    for k, size in TOKENS["font"].items():
        if k.startswith("$"): continue
        bold = k in ("strong", "h2", "h1", "title", "status")
        F[k] = tkfont.Font(root=root, family=mono if k == "mono" else base, size=int(round(size * STATE["scale"])), weight="bold" if bold else "normal")
    F["glyph"] = tkfont.Font(root=root, family="Segoe UI Symbol" if WIN else base, size=int(round(10 * STATE["scale"])))
    refresh_colours(); style(root)


def style(root):
    """ttk styles (clam base, which honours every colour option) + defaults for plain Tk widgets."""
    s = ttk.Style(root)
    try: s.theme_use("clam")
    except tk.TclError: pass
    bg, fg, mu, ln, hv, ac, oa = C["bg"], C["text"], C["muted"], C["line"], C["hover"], C["accent"], C["onAccent"]
    root.configure(bg=bg)
    s.configure(".", background=bg, foreground=fg, fieldbackground=bg, bordercolor=ln, lightcolor=bg, darkcolor=bg, troughcolor=bg,
                focuscolor=ac, selectbackground=ac, selectforeground=oa, insertcolor=fg, font=F["body"], arrowcolor=fg)
    s.map(".", foreground=[("disabled", mu)])
    s.configure("TFrame", background=bg)
    s.configure("TLabel", background=bg, foreground=fg)
    # tabs: the selected tab is white with black text and a check-free heavy underline look (fill + border)
    s.configure("TNotebook", background=bg, bordercolor=ln, tabmargins=(0, 0, 0, 0), padding=0)
    s.configure("TNotebook.Tab", background=bg, foreground=fg, bordercolor=ln, lightcolor=bg, darkcolor=bg,
                padding=(px(16), px(6)), font=F["strong"])
    s.map("TNotebook.Tab", background=[("selected", C["primary"]), ("active", hv)], foreground=[("selected", C["onPrimary"])],
          lightcolor=[("selected", C["primary"])], expand=[("selected", (0, 0, 0, 0))])
    for w in ("TEntry", "TCombobox", "TSpinbox"):
        s.configure(w, fieldbackground=bg, background=bg, foreground=fg, bordercolor=ln, lightcolor=bg, darkcolor=bg,
                    padding=(px(6), px(4)), insertcolor=fg, arrowsize=px(12))
        s.map(w, bordercolor=[("focus", ac), ("disabled", hv)], lightcolor=[("focus", ac)], darkcolor=[("focus", ac)],
              fieldbackground=[("readonly", bg), ("disabled", bg)], foreground=[("disabled", mu)],
              selectbackground=[("!focus", hv)], selectforeground=[("!focus", fg)], arrowcolor=[("disabled", hv)])
    s.configure("Vertical.TScrollbar", background=bg, troughcolor=bg, bordercolor=bg, lightcolor=bg, darkcolor=bg, arrowcolor=fg, gripcount=0)
    s.map("Vertical.TScrollbar", background=[("active", hv), ("!active", bg)])
    s.configure("Meter.Horizontal.TProgressbar", troughcolor=bg, background=fg, bordercolor=ln, lightcolor=fg, darkcolor=fg, thickness=px(8))
    s.configure("Treeview", background=bg, fieldbackground=bg, foreground=fg, bordercolor=ln, rowheight=int(F["body"].metrics("linespace") + px(8)))
    s.map("Treeview", background=[("selected", ac)], foreground=[("selected", oa)])
    s.configure("Treeview.Heading", background=bg, foreground=fg, bordercolor=ln, font=F["strong"], relief="flat")
    s.map("Treeview.Heading", background=[("active", hv)])
    root.option_add("*TCombobox*Listbox.background", bg); root.option_add("*TCombobox*Listbox.foreground", fg)
    root.option_add("*TCombobox*Listbox.selectBackground", ac); root.option_add("*TCombobox*Listbox.selectForeground", oa)
    root.option_add("*TCombobox*Listbox.font", F["body"])
    root.option_add("*Frame.background", bg); root.option_add("*Menu.background", bg); root.option_add("*Menu.foreground", fg); root.option_add("*Menu.activeBackground", ac)
    root.option_add("*Menu.activeForeground", oa); root.option_add("*Menu.font", F["body"]); root.option_add("*Menu.relief", "solid")


def motion_on():
    """Animations: off when Reduce animations is on, or when animations are off in Windows."""
    if STATE["reduce_motion"]:
        return False
    if WIN:
        v = ctypes.c_int(1)
        try: ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(v), 0)    # SPI_GETCLIENTAREAANIMATION
        except Exception: pass
        return bool(v.value)
    return True


# ------------------------------------------------------------------ logo and icons (black and white only, see tools/make_icons.py)
SMALL_LOGOS = (16, 20, 24, 32, 40, 48, 64)        # assets/logo_small_<n>.png: the simplified, pixel-aligned design


def logo_file(size):
    """The source image for a logo of size px: the small design for 48 px and less (the ornate ring of the full logo
    turns to grey mush there), else the full one-colour logo."""
    if size <= 48:
        n = next(n for n in SMALL_LOGOS if n >= size)
        return os.path.join(ASSETS, f"logo_small_{n}.png")
    return os.path.join(ASSETS, "logo_mono.png")


def logo_rgba(size, colour=None):
    """(w, h, rgba) of the logo scaled to size x size (box filter) in one colour (default: the text colour)."""
    colour = (colour or C["text"]).lstrip("#"); cr, cg, cb = (int(colour[i:i + 2], 16) for i in (0, 2, 4))
    w, h, src = pngio.read(logo_file(size))
    out = bytearray(size * size * 4)
    for y in range(size):
        y0, y1 = y * h // size, max(y * h // size + 1, (y + 1) * h // size)
        for x in range(size):
            x0, x1 = x * w // size, max(x * w // size + 1, (x + 1) * w // size)
            a = n = 0
            for yy in range(y0, y1, max(1, (y1 - y0) // 4)):
                row = yy * w * 4
                for xx in range(x0, x1, max(1, (x1 - x0) // 4)):
                    a += src[row + xx * 4 + 3]; n += 1
            i = (y * size + x) * 4; out[i:i + 4] = bytes((cr, cg, cb, a // max(n, 1)))
    return size, size, bytes(out)


def set_window_icon(win, default=False):
    """The window / taskbar icon: assets/relay_icon.ico (all sizes, the same as the exe and the Desktop shortcut) on
    Windows, else the 16 / 32 / 48 px PNGs of it."""
    ico = os.path.join(ASSETS, "relay_icon.ico")
    try:
        if sys.platform == "win32" and os.path.exists(ico):
            win.iconbitmap(default=ico) if default else win.iconbitmap(ico); return
    except tk.TclError: pass
    try:
        imgs = []
        for n in (48, 32, 16):
            if ("icon", n) not in _LOGO:
                _LOGO[("icon", n)] = tk.PhotoImage(master=win, file=os.path.join(ASSETS, f"icon_{n}.png"))
            imgs.append(_LOGO[("icon", n)])
        win.iconphoto(default, *imgs)
    except (tk.TclError, OSError): pass


_BLANK = []


def hide_title_icon(win):
    """No icon in CPR's own title bar (less on screen), while the taskbar and Alt+Tab keep CPR's icon. Uses the
    system's "don't draw the caption icon" window attribute; if that isn't available, the small icon (WM_SETICON,
    ICON_SMALL) becomes a fully transparent one as well. The big icon (taskbar, Alt+Tab) stays CPR's: if the window has
    none of its own, it gets the window class icon."""
    if not WIN: return False
    try:                       # the documented way: don't draw the title bar icon (WTA_NONCLIENT, WTNCA_NODRAWICON)
        class WTA(ctypes.Structure): _fields_ = [("flags", ctypes.c_uint), ("mask", ctypes.c_uint)]
        o = WTA(2, 2); ux = ctypes.windll.uxtheme
        ux.SetWindowThemeAttribute.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint]
        ux.SetWindowThemeAttribute(hwnd_of(win), 1, ctypes.byref(o), ctypes.sizeof(o))
    except Exception: pass     # some title bars ignore the attribute, so the transparent small icon is set as well
    try:                       # and a fully transparent small icon
        u = ctypes.windll.user32
        u.CreateIcon.restype = ctypes.c_void_p
        u.CreateIcon.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_void_p, ctypes.c_void_p]
        u.SendMessageW.restype = ctypes.c_void_p
        u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
        if not _BLANK:
            w, h = u.GetSystemMetrics(49) or 16, u.GetSystemMetrics(50) or 16      # SM_CXSMICON, SM_CYSMICON
            n = ((w + 15) // 16 * 2) * h                                          # 1 bit per pixel, rows padded to 16 bits
            and_bits, xor_bits = (ctypes.c_ubyte * n)(*([0xFF] * n)), (ctypes.c_ubyte * n)()   # all transparent
            _BLANK.append(u.CreateIcon(None, w, h, 1, 1, and_bits, xor_bits))
        if not _BLANK[0]: return False
        h = hwnd_of(win)
        if not u.SendMessageW(h, 0x007F, 1, None):                               # no big icon (WM_GETICON, ICON_BIG):
            u.GetClassLongPtrW.restype = ctypes.c_void_p                         # give the taskbar the class icon as the
            u.GetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]       # big one, so it never falls back to the blank
            big = u.GetClassLongPtrW(h, -14)                                     # GCLP_HICON
            if big: u.SendMessageW(h, 0x0080, 1, big)                            # WM_SETICON, ICON_BIG
        u.SendMessageW(h, 0x0080, 0, _BLANK[0])                                  # WM_SETICON, ICON_SMALL
        return True
    except Exception:
        return False


def logo_image(master, size, colour=None):
    key = (size, colour or C["text"], str(master.tk.call("winfo", "id", ".")))
    if key not in _LOGO:
        import base64
        w, h, rgba = logo_rgba(size, colour)
        _LOGO[key] = tk.PhotoImage(master=master, data=base64.b64encode(pngio.encode(w, h, rgba, "RGBA")).decode())
    return _LOGO[key]


# ------------------------------------------------------------------ widgets
def lab(parent, text="", role="body", colour="text", wrap=False, bg=None, **kw):
    """A label. colour is a role (text, muted, caution, critical, success). wrap=True wraps to the parent's width."""
    kw.setdefault("anchor", "w"); kw.setdefault("justify", "left")
    l = tk.Label(parent, text=text, font=F[role], fg=C.get(colour, colour), bg=bg or _bg_of(parent), bd=0, **kw)
    l.colour = colour
    if wrap:
        def resize(e):
            # Hidden notebook pages can be laid out at width 1 before mapping.
            # Do not feed their provisional geometry back into the layout.
            if e.width > 40 and l.winfo_ismapped() and int(l.cget("wraplength")) != e.width - 2:
                l.configure(wraplength=e.width - 2)
        l.bind("<Configure>", resize)
    return l


def _bg_of(w):
    while w is not None:
        try:
            b = str(w.cget("bg"))
            if b.startswith("#"): return b
        except (tk.TclError, AttributeError): pass
        w = getattr(w, "master", None)
    return C["bg"]


def fr(parent, **kw):
    """A plain frame with its parent's fill (so frames inside a card stay graphite)."""
    kw.setdefault("bg", _bg_of(parent)); kw.setdefault("bd", 0)
    return tk.Frame(parent, **kw)


def adopt(container, bg=None):
    """Repaint everything inside container that still has the window background with the container's own fill
    (cards are graphite surfaces; widgets made with the default background inherit it)."""
    bg = bg or _bg_of(container); old = {C["bg"].lower()}
    for w in walk(container):
        if w is container: continue
        if hasattr(w, "pbg") and w.pbg.lower() in old | {bg.lower()}:
            w.pbg = bg
        try:
            if str(w.cget("bg")).lower() in old: w.configure(bg=bg)
            if "highlightbackground" in w.keys() and str(w.cget("highlightbackground")).lower() in old: w.configure(highlightbackground=bg)
        except tk.TclError: pass
        if hasattr(w, "pbg") and hasattr(w, "paint"):
            try: w.paint()
            except tk.TclError: pass


def set_colour(label, colour):
    label.colour = colour; label.configure(fg=C.get(colour, colour))


def keyboard_tips(root):
    """Tooltips also show when a control gets keyboard focus, once the keyboard is used (Tab / Shift+Tab)."""
    root.bind_all("<KeyPress-Tab>", lambda e: STATE.update(kbd=True), add="+")
    root.bind_all("<Shift-Tab>", lambda e: STATE.update(kbd=True), add="+")


def tip(widget, text):
    """A small high contrast tooltip after a short hover."""
    state = {"job": None, "win": None}

    def show():
        if state["win"] or not text: return
        x, y = widget.winfo_rootx() + px(8), widget.winfo_rooty() + widget.winfo_height() + px(4)
        t = tk.Toplevel(widget); t.wm_overrideredirect(True); t.attributes("-topmost", True); t.configure(bg=C["text"])
        tk.Label(t, text=text, font=F["caption"], fg=C["bg"], bg=C["text"], padx=px(8), pady=px(4), justify="left", wraplength=px(360)).pack()
        t.geometry(f"+{x}+{y}"); state["win"] = t

    def enter(_):
        state["job"] = widget.after(600, show)

    def leave(_):
        if state["job"]: widget.after_cancel(state["job"]); state["job"] = None
        if state["win"]: state["win"].destroy(); state["win"] = None
    widget.bind("<Enter>", enter, add="+"); widget.bind("<Leave>", leave, add="+"); widget.bind("<ButtonPress>", leave, add="+")
    widget.bind("<FocusIn>", lambda e: e.widget is widget and STATE.get("kbd") and enter(e), add="+"); widget.bind("<FocusOut>", leave, add="+")
    widget.tip_text = text


def _mnemonic(widget, text, fn):
    """'&Save' -> 'Save' with S underlined; Alt+S on the toplevel runs fn."""
    i = text.find("&")
    if i < 0 or i == len(text) - 1:
        return text, -1
    ch = text[i + 1].lower(); top = widget.winfo_toplevel()
    def run(_e=None):
        if str(widget.cget("state") if "state" in widget.keys() else "normal") != "disabled" and getattr(widget, "enabled", True) and widget.winfo_viewable():
            fn(); return "break"
    top.bind(f"<Alt-KeyPress-{ch}>", run, add="+")
    return text[:i] + text[i + 1:], i


class Button(tk.Frame):
    """Flat button: kind primary (gold fill, one per view), secondary (outline), danger (red fill, Stop only), subtle
    (no border), selected (gold tint, gold border), warn (outline with a gold border). Icons are gold on outlines,
    black on fills, muted when disabled; keep_icon keeps an icon's colour when disabled (the idle Stop stays red).
    2 px white focus ring outside the border. Space or Enter presses it; '&' gives an Alt+letter key."""
    def __init__(self, parent, text, command=None, kind="secondary", name=None, tipt=None, takefocus=True, pad=(16, 6), big=False, minwidth=0, bg=None,
                 icon=None, isize=None, keep_icon=None, font=None):
        self.pbg = bg or _bg_of(parent); self.keep_icon = keep_icon
        super().__init__(parent, bg=self.pbg, highlightthickness=px(2), highlightbackground=self.pbg, highlightcolor=C["focus"], takefocus=1 if takefocus else 0, bd=0)
        self.command, self.kind, self.enabled, self._hover, self._down, self._tf = command, kind, True, False, False, bool(takefocus)
        self.border = tk.Frame(self, bd=0); self.border.pack(fill="both", expand=True)
        txt, ul = _mnemonic(self, text, self.invoke)
        self.label = tk.Label(self.border, text=txt, underline=ul, font=font or F["h2" if big else "strong"], padx=px(pad[0]), pady=px(pad[1]), bd=0, cursor="hand2")
        self.label.pack(fill="both", expand=True, padx=0 if kind == "subtle" else 1, pady=0 if kind == "subtle" else 1)
        if minwidth: self.label.configure(width=minwidth)
        self.icon, self.isize = icon, isize or ipx(22 if big else 18)
        if icon: self.label.configure(compound="left" if txt.strip() else "center", text=(" " + txt) if txt.strip() else "", underline=ul + 1 if ul >= 0 else -1)
        if icon and not txt.strip():        # an image label ignores padx / pady: size the click target explicitly (>= 32 px)
            self.label.configure(width=max(self.isize + 2 * px(pad[0]), px(30)), height=max(self.isize + 2 * px(pad[1]), px(30)))
        self.a11y = name or txt.strip() or icons.MEANING.get(icon, "")
        for w in (self, self.border, self.label):
            w.bind("<Enter>", self._enter); w.bind("<Leave>", self._leave)
            w.bind("<ButtonPress-1>", self._press); w.bind("<ButtonRelease-1>", self._release)
        self.bind("<KeyPress-space>", lambda e: self.invoke()); self.bind("<Return>", lambda e: self.invoke())
        if tipt: tip(self, tipt)
        self.paint()

    def colours(self):
        """(fill, text, edge, icon colour)."""
        k = self.kind
        if not self.enabled:
            return self.pbg, C["muted"], C["disabled"], C.get(self.keep_icon, C["muted"]) if self.keep_icon else C["muted"]
        if k == "primary": fill, fg, edge, ic = C["primary"], C["onPrimary"], C["primary"], C["onPrimary"]
        elif k == "danger": fill, fg, edge, ic = C["danger"], C["onDanger"], C["danger"], C["onDanger"]
        elif k == "selected": fill, fg, edge, ic = C["goldTint"], C["text"], C["accent"], C["accent"]
        else: fill, fg, edge, ic = self.pbg, C["text"], (self.pbg if k == "subtle" else C["accent"] if k == "warn" else C["line"]), C["accent"]
        if self.keep_icon and k not in ("primary", "danger"): ic = C.get(self.keep_icon, ic)
        if (self._hover or self._down) and k in ("secondary", "subtle", "warn"):
            fill, edge = C["hover"], (C["text"] if k != "subtle" else C["hover"])
        elif (self._hover or self._down):
            edge = C["text"] if not STATE["hc"] else C["accent"]
        return fill, fg, edge, ic

    def paint(self):
        fill, fg, edge, ic = self.colours()
        self.configure(bg=self.pbg, highlightbackground=self.pbg, highlightcolor=C["focus"])
        thick = 2 if self.kind in ("selected", "warn") and self.enabled else (0 if self.kind == "subtle" else 1)
        if getattr(self, "_thick", None) != thick:
            self._thick = thick; self.label.pack_configure(padx=thick, pady=thick)
        self.border.configure(bg=edge); self.label.configure(bg=fill, fg=fg, activebackground=fill, cursor="hand2" if self.enabled else "")
        if self.icon: self.label.configure(image=icons.image(self, self.icon, self.isize, ic))

    def _enter(self, _): self._hover = True; self.paint()
    def _leave(self, _): self._hover = self._down = False; self.paint()
    def _press(self, _):
        if self.enabled:
            self._down = True; self.paint()
            if self.cget("takefocus"): self.focus_set()
    def _release(self, e):
        was = self._down; self._down = False; self.paint()
        x, y = e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty()
        if was and 0 <= x < self.winfo_width() and 0 <= y < self.winfo_height(): self.invoke()

    def invoke(self):
        if self.enabled and self.command: self.command()

    def set_enabled(self, on):
        self.enabled = bool(on); self.configure(takefocus=1 if (on and self._tf) else 0); self.paint()

    def set_text(self, text, icon=None):
        t = text.replace("&", ""); self.label.configure(text=(" " + t) if (self.icon or icon) and t else t); self.a11y = t.strip() or self.a11y
        if icon is not None: self.icon = icon or None; self.label.configure(image="" if not icon else "", compound="left" if t else "center"); self.paint()

    def set_kind(self, kind):
        self.kind = kind; self.paint()

    def text(self): return self.label.cget("text")


def icon_label(parent, name, colour="text", size=None, bg=None):
    """A status icon (always next to words that say the same thing)."""
    l = tk.Label(parent, bg=bg or C["bg"], bd=0); l.isize = size or ipx(18); set_icon(l, name, colour); return l


def set_icon(label, name, colour="text"):
    label.icon, label.colour = name, colour
    label.configure(image=icons.image(label, name, label.isize, C.get(colour, colour)) if name else "")


class Toggle(tk.Frame):
    """On / Off switch: a drawn track plus the words On / Off (never colour alone). Space toggles."""
    def __init__(self, parent, text="", value=False, command=None, name=None, bg=None):
        self.pbg = bg or _bg_of(parent)
        super().__init__(parent, bg=self.pbg, highlightthickness=px(2), highlightbackground=self.pbg, highlightcolor=C["focus"], takefocus=1, bd=0)
        self.value, self.command, self.enabled = bool(value), command, True
        self.cv = tk.Canvas(self, width=px(40), height=px(22), bg=self.pbg, highlightthickness=0, bd=0, cursor="hand2"); self.cv.pack(side="left", padx=(px(2), px(6)), pady=px(2))
        self.state_l = tk.Label(self, font=F["strong"], bg=self.pbg, width=3, anchor="w"); self.state_l.pack(side="left")
        self.text_l = None
        if text:
            self.text_l = tk.Label(self, text=text, font=F["body"], bg=self.pbg, fg=C["text"], anchor="w", justify="left"); self.text_l.pack(side="left", padx=(px(4), px(2)))
        self.a11y = name or text
        for w in [self, self.cv, self.state_l] + ([self.text_l] if self.text_l else []):
            w.bind("<Button-1>", lambda e: (self.focus_set(), self.toggle()))
        self.bind("<KeyPress-space>", lambda e: self.toggle()); self.bind("<Return>", lambda e: self.toggle())
        self.paint()

    def paint(self):
        c, w, h, on = self.cv, px(40), px(22), self.value
        c.delete("all"); en = self.enabled
        edge = (C["accent"] if on else C["line"]) if en else C["disabled"]
        c.configure(bg=self.pbg); self.state_l.configure(bg=self.pbg)
        if self.text_l: self.text_l.configure(bg=self.pbg)
        r = h // 2
        fill = C["accent"] if (on and en) else self.pbg
        for x0 in (1, w - h):
            c.create_oval(x0, 1, x0 + h - 2, h - 1, fill=fill, outline=edge, width=px(1))
        c.create_rectangle(r, 1, w - r, h - 1, fill=fill, outline="")
        c.create_line(r, 1, w - r, 1, fill=edge, width=px(1)); c.create_line(r, h - 1, w - r, h - 1, fill=edge, width=px(1))
        k = px(4); kx = (w - h + k // 2) if on else (k // 2 + 1)
        c.create_oval(kx + 1, k, kx + h - k - 1, h - k, fill=C["onAccent"] if (on and en) else (C["text"] if en else C["disabled"]), outline="")
        self.state_l.configure(text="On" if on else "Off", fg=(C["text"] if en else C["muted"]))
        if self.text_l: self.text_l.configure(fg=C["text"] if en else C["muted"])
        self.configure(highlightcolor=C["focus"])

    def toggle(self):
        if not self.enabled: return
        self.value = not self.value; self.paint()
        if self.command: self.command(self.value)

    def get(self): return self.value

    def set(self, v, notify=False):
        self.value = bool(v); self.paint()
        if notify and self.command: self.command(self.value)

    def set_enabled(self, on):
        self.enabled = bool(on); self.configure(takefocus=1 if on else 0); self.paint()


class Segmented(tk.Frame):
    """A segmented selector (one Tab stop; Left / Right or click to choose). The chosen segment has a gold tint and
    starts with a check mark, so it reads without colour."""
    def __init__(self, parent, options, value=None, command=None, name="", bg=None, width=0):
        self.pbg = bg or _bg_of(parent)
        super().__init__(parent, bg=self.pbg, highlightthickness=px(2), highlightbackground=self.pbg, highlightcolor=C["focus"], takefocus=1, bd=0)
        self.options, self.command, self.enabled = list(options), command, True
        self.value = value if value is not None else options[0][0]
        self.edge = tk.Frame(self, bg=C["line"]); self.edge.pack()
        self.segs = {}
        for i, (key, label) in enumerate(self.options):
            l = tk.Label(self.edge, text=label, font=F["strong"], padx=px(14), pady=px(5), bd=0, cursor="hand2", width=width or 0)
            l.grid(row=0, column=i, padx=(1 if i == 0 else 0, 1), pady=1)
            l.bind("<Button-1>", lambda e, k=key: (self.focus_set(), self.choose(k)))
            self.segs[key] = (l, label)
        self.a11y = name
        self.bind("<Left>", lambda e: self.step(-1)); self.bind("<Right>", lambda e: self.step(1))
        self.paint()

    def visible_keys(self):
        return [k for k, _ in self.options if self.segs[k][0].winfo_ismapped() or not getattr(self.segs[k][0], "hidden", False)]

    def step(self, d):
        keys = [k for k, _ in self.options if not getattr(self.segs[k][0], "hidden", False)]
        if self.value in keys: self.choose(keys[(keys.index(self.value) + d) % len(keys)])

    def choose(self, key):
        if not self.enabled: return
        self.value = key; self.paint()
        if self.command: self.command(key)

    def set(self, key):
        self.value = key; self.paint()

    def get(self): return self.value

    def paint(self):
        for k, (l, label) in self.segs.items():
            sel = k == self.value
            if not self.enabled:
                l.configure(text=("\u2713 " if sel else "") + label, bg=self.pbg, fg=C["muted"])
            else:
                l.configure(text=("\u2713 " if sel else "") + label, bg=C["goldTint"] if sel else self.pbg, fg=C["text"])
        self.edge.configure(bg=C["line"] if self.enabled else C["disabled"]); self.configure(bg=self.pbg, highlightbackground=self.pbg)

    def set_label(self, key, label):
        l, _ = self.segs[key]; self.segs[key] = (l, label); self.paint()

    def show_key(self, key, on):
        l, _ = self.segs[key]; l.hidden = not on
        if on: l.grid()
        else: l.grid_remove()

    def set_enabled(self, on):
        self.enabled = bool(on); self.configure(takefocus=1 if on else 0); self.paint()


class Card(tk.Frame):
    """A grouped section on a graphite surface: thin outline, 12 / 8 px padding, optional heading. Put content in
    .body; widgets made with the window background take the card's fill (adopt) once the card is built."""
    def __init__(self, parent, title=None, edge=None, pad=(12, 8), icon=None, fill=None, thick=1):
        self.fill = fill or C["surface"]
        super().__init__(parent, bg=self.fill, highlightthickness=thick, highlightbackground=edge or C["hair"], highlightcolor=edge or C["hair"], bd=0)
        self.body = tk.Frame(self, bg=self.fill); self.body.pack(fill="both", expand=True, padx=px(pad[0]), pady=px(pad[1]))
        self.title = None
        if title:
            self.title = lab(self.body, ((icon + "  ") if icon else "") + title, "h2"); self.title.pack(anchor="w", pady=(0, px(4)))
        self.after_idle(self.adopt)

    def adopt(self):
        try: adopt(self, self.fill)
        except tk.TclError: pass

    def set_edge(self, colour, thick=None):
        self.configure(highlightbackground=colour, highlightcolor=colour)
        if thick is not None: self.configure(highlightthickness=thick)

    def set_fill(self, colour):
        old, self.fill = self.fill, colour
        for w in walk(self):
            try:
                if str(w.cget("bg")).lower() == old.lower(): w.configure(bg=colour)
            except tk.TclError: pass
            if getattr(w, "pbg", "").lower() == old.lower():
                w.pbg = colour
                if hasattr(w, "paint"): w.paint()


def section_header(parent, text):
    f = tk.Frame(parent, bg=C["bg"])
    lab(f, text, "strong", "muted").pack(side="left")
    tk.Frame(f, bg=C["line"], height=1).pack(side="left", fill="x", expand=True, padx=(px(8), 0), pady=(px(2), 0))
    return f


class NumberBox(ttk.Spinbox):
    def __init__(self, parent, lo, hi, value, step=1, decimals=0, suffix="", name=""):
        self.var = tk.StringVar(value=self._fmt(value, decimals))
        super().__init__(parent, from_=lo, to=hi, increment=step, textvariable=self.var, width=8, font=F["body"],
                         format=f"%.{decimals}f")
        self.lo, self.hi, self.decimals, self.suffix, self.a11y = lo, hi, decimals, suffix, name

    @staticmethod
    def _fmt(v, d): return f"{float(v):.{d}f}"

    def value(self):
        try: v = float(self.var.get().replace(",", ""))
        except ValueError: v = self.lo
        return min(self.hi, max(self.lo, v))

    def set_value(self, v): self.var.set(self._fmt(v, self.decimals))


class Entry(ttk.Entry):
    def __init__(self, parent, text="", name="", mono=False, width=24, placeholder=""):
        self.var = tk.StringVar(value=text)
        super().__init__(parent, textvariable=self.var, font=F["mono" if mono else "body"], width=width)
        self.a11y = name; self.placeholder = placeholder
        if placeholder: tip(self, placeholder)

    def text(self): return self.var.get()
    def set_text(self, t): self.var.set(t)


class Combo(ttk.Combobox):
    def __init__(self, parent, items, index=0, name="", width=24):
        super().__init__(parent, values=list(items), state="readonly", font=F["body"], width=width)
        self.a11y = name
        if items: self.current(index)

    def index(self): return self.current()


class Meter(ttk.Progressbar):
    def __init__(self, parent, name=""):
        super().__init__(parent, style="Meter.Horizontal.TProgressbar", maximum=100, value=0, mode="determinate")
        self.a11y = name

    def set_value(self, v): self.configure(value=max(0, min(100, v)))


class ScrollFrame(tk.Frame):
    """A vertically scrolling area; put content in .inner. The mouse wheel scrolls it while the pointer is over it."""
    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"])
        self.cv = tk.Canvas(self, bg=C["bg"], highlightthickness=0, bd=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.inner = tk.Frame(self.cv, bg=C["bg"])
        self.win = self.cv.create_window(0, 0, window=self.inner, anchor="nw")
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.pack(side="left", fill="both", expand=True); self.sb.pack(side="right", fill="y")
        def fit(e=None):
            width = self.cv.winfo_width()
            if width > 1 and self.cv.winfo_ismapped() and int(float(self.cv.itemcget(self.win, "width"))) != width:
                self.cv.itemconfigure(self.win, width=width)

        def region(e=None):
            box = self.cv.bbox("all")
            if self.cv.winfo_ismapped() and box and self.cv.cget("scrollregion") != " ".join(map(str, box)):
                self.cv.configure(scrollregion=box)

        self.inner.bind("<Configure>", region)
        self.cv.bind("<Configure>", fit)
        self.cv.bind("<Map>", lambda e: (fit(), region()))
        for w in (self.cv, self.inner):
            w.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel)); w.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))
        self.inner.bind("<FocusIn>", lambda e: None)

    def _wheel(self, e):
        if self.cv.yview() != (0.0, 1.0):
            self.cv.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

    def see(self, widget):
        """Scroll so widget is visible."""
        self.update_idletasks()
        y = widget.winfo_rooty() - self.inner.winfo_rooty(); h = max(1, self.inner.winfo_height())
        self.cv.yview_moveto(max(0, (y - px(8)) / h))


def follow_focus(scroll):
    """Keep the focused widget visible in a ScrollFrame (keyboard users)."""
    def on_focus(e):
        w = e.widget
        try:
            if str(w).startswith(str(scroll.inner)):
                top, bot = w.winfo_rooty(), w.winfo_rooty() + w.winfo_height(); vt, vb = scroll.cv.winfo_rooty(), scroll.cv.winfo_rooty() + scroll.cv.winfo_height()
                if top < vt or bot > vb: scroll.see(w)
        except Exception: pass
    scroll.winfo_toplevel().bind("<FocusIn>", on_focus, add="+")


class Dlg(tk.Toplevel):
    """A modal dialog: Esc closes, focus stays inside, centred on the parent, 1 px frame."""
    def __init__(self, parent, title, w=720, h=520, minw=480, minh=360):
        super().__init__(parent); self.parent, self.result = parent, None
        self.title(title); self.configure(bg=C["bg"]); self.transient(parent.winfo_toplevel() if parent else None)
        self.minsize(px(minw), px(minh))
        set_window_icon(self)
        W, H = px(w), px(h)
        if parent is not None:
            p = parent.winfo_toplevel(); x = p.winfo_rootx() + (p.winfo_width() - W) // 2; y = p.winfo_rooty() + (p.winfo_height() - H) // 2
        else:
            x, y = 120, 80
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W, H = min(W, sw - 40), min(H, sh - 80); x, y = max(10, min(x, sw - W - 10)), max(10, min(y, sh - H - 40))
        self.geometry(f"{W}x{H}+{x}+{y}")
        self.bind("<Escape>", lambda e: self.reject()); self.protocol("WM_DELETE_WINDOW", self.reject)
        self.body = tk.Frame(self, bg=C["bg"]); self.body.pack(fill="both", expand=True, padx=px(SP["xl"]), pady=px(SP["l"]))

    def accept(self, result=True):
        self.result = result; self.on_close(); self.destroy()

    def reject(self):
        self.result = None; self.on_close(); self.destroy()

    def on_close(self): pass

    def exec(self):
        self.wait_visibility(); self.grab_set(); self.focus_force() if os.environ.get("CPR_DIALOG") is None else None
        self.wait_window(); return self.result


def ask(parent, title, text, yes="Yes", no="Cancel", danger=False):
    """A themed Yes / Cancel question. Cancel is the default (Enter / Esc)."""
    d = Dlg(parent, title, 520, 220, 360, 180)
    lab(d.body, title, "h2").pack(anchor="w")
    lab(d.body, text, "body", wrap=True).pack(anchor="w", fill="x", pady=(px(8), px(16)))
    row = tk.Frame(d.body, bg=C["bg"]); row.pack(side="bottom", fill="x")
    cb = Button(row, no, d.reject); cb.pack(side="right")
    Button(row, yes, lambda: d.accept(True), kind="danger" if danger else "primary").pack(side="right", padx=(0, px(8)))
    d.bind("<Return>", lambda e: d.reject() if d.focus_get() in (cb, None) else None); cb.focus_set()
    return bool(d.exec())


def ask_text(parent, title, prompt, text=""):
    d = Dlg(parent, title, 520, 220, 360, 180)
    lab(d.body, prompt, "body").pack(anchor="w")
    e = Entry(d.body, text, prompt, width=40); e.pack(fill="x", pady=(px(8), px(16)))
    row = tk.Frame(d.body, bg=C["bg"]); row.pack(side="bottom", fill="x")
    Button(row, "Cancel", d.reject).pack(side="right")
    Button(row, "OK", lambda: d.accept(e.text()), kind="primary").pack(side="right", padx=(0, px(8)))
    e.bind("<Return>", lambda _e: d.accept(e.text())); e.focus_set(); e.select_range(0, "end")
    r = d.exec(); return r if isinstance(r, str) else None


def flash_taskbar(widget):
    """Flash the taskbar button (the high contrast-safe way to say 'look at me')."""
    if not WIN: return
    try:
        class FW(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint), ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]
        hwnd = ctypes.windll.user32.GetParent(widget.winfo_toplevel().winfo_id())
        fw = FW(ctypes.sizeof(FW), hwnd, 3 | 12, 3, 0); ctypes.windll.user32.FlashWindowEx(ctypes.byref(fw))
    except Exception: pass


def hwnd_of(top):
    """The Windows handle of a Tk toplevel (its wrapper window)."""
    if not WIN: return 0
    return ctypes.windll.user32.GetParent(top.winfo_id()) or top.winfo_id()


# ------------------------------------------------------------------ window opacity and stacking
OPACITY_MIN, OPACITY_MAX = 30, 100          # percent; the slider on the main window and ui.opacity in config.json


def clamp_opacity(pct):
    try: pct = int(round(float(pct)))
    except (TypeError, ValueError): pct = OPACITY_MAX
    return max(OPACITY_MIN, min(OPACITY_MAX, pct))


def set_alpha(win, pct):
    """Window opacity in percent (30-100), live."""
    try: win.attributes("-alpha", clamp_opacity(pct) / 100.0)
    except tk.TclError: pass


def alpha_of(win):
    try: return int(round(float(win.attributes("-alpha")) * 100))
    except (tk.TclError, ValueError): return 100


_Z = {"top": 0, "bottom": 1, "topmost": -1, "notopmost": -2}


def z_order(win, where, after=None):
    """Move a window in the stacking order without activating it or taking focus: "bottom" (behind every other
    window), "top" (above the normal windows), "topmost" / "notopmost" (always-on-top on / off). after= a window
    handle puts it directly behind that window (used by the screenshot demo)."""
    if where in ("topmost", "notopmost"):
        win._cpr_topmost = where == "topmost"
        try: win.attributes("-topmost", where == "topmost")
        except tk.TclError: pass
    if WIN:
        try:
            u = ctypes.windll.user32
            u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
            fl, h = 0x0001 | 0x0002 | 0x0010 | 0x0200, hwnd_of(win)
            if where == "top" and after is None and not is_topmost(win):
                # Windows ignores a plain "to the top" from an app that isn't in front; a brief always-on-top
                # on / off brings the window above the other apps without activating it.
                u.SetWindowPos(h, _Z["topmost"], 0, 0, 0, 0, fl); u.SetWindowPos(h, _Z["notopmost"], 0, 0, 0, 0, fl)
            else:
                u.SetWindowPos(h, after if after is not None else _Z[where], 0, 0, 0, 0, fl)
        except Exception: pass
    else:
        try: win.lower() if where == "bottom" else (win.lift() if where in ("top", "topmost") else None)
        except tk.TclError: pass


def is_topmost(win):
    if WIN:
        try:
            u = ctypes.windll.user32; get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
            get.restype = ctypes.c_ssize_t; get.argtypes = [ctypes.c_void_p, ctypes.c_int]
            return bool(get(hwnd_of(win), -20) & 0x8)                # GWL_EXSTYLE & WS_EX_TOPMOST
        except Exception: pass
    try: return bool(getattr(win, "_cpr_topmost", None) if hasattr(win, "_cpr_topmost") else int(win.attributes("-topmost")))
    except tk.TclError: return False


class Slider(tk.Frame):
    """A small slider for a percentage: a 1 px track, a 2 px filled part and a square thumb, with the value written
    next to it (never position alone). Left / Right (or Down / Up) step 5, Page Down / Page Up 10, Home / End go to
    the ends; drag or click with the mouse. command(value) runs on every change."""
    def __init__(self, parent, lo, hi, value, command=None, name="", width=72, step=5, bg=None):
        self.pbg = bg or _bg_of(parent)
        super().__init__(parent, bg=self.pbg, highlightthickness=px(2), highlightbackground=self.pbg, highlightcolor=C["focus"], takefocus=1, bd=0)
        self.lo, self.hi, self.step, self.command, self.enabled = lo, hi, step, command, True
        self.value = self._clamp(value); self.w, self.h = px(width), px(16)
        self.cv = tk.Canvas(self, width=self.w, height=self.h, bg=self.pbg, highlightthickness=0, bd=0, cursor="hand2"); self.cv.pack(side="left", padx=(px(2), px(4)))
        self.val_l = tk.Label(self, font=F["caption"], bg=self.pbg, fg=C["text"], width=4, anchor="e", bd=0); self.val_l.pack(side="left", padx=(px(2), px(2)))
        self.a11y = name
        for w in (self.cv, self.val_l):
            w.bind("<ButtonPress-1>", self._mouse); w.bind("<B1-Motion>", self._mouse)
        for k, d in (("Left", -1), ("Down", -1), ("Right", 1), ("Up", 1)):
            self.bind(f"<KeyPress-{k}>", lambda e, d=d: self._key(self.value + d * self.step))
        self.bind("<KeyPress-Prior>", lambda e: self._key(self.value + 2 * self.step)); self.bind("<KeyPress-Next>", lambda e: self._key(self.value - 2 * self.step))
        self.bind("<KeyPress-Home>", lambda e: self._key(self.lo)); self.bind("<KeyPress-End>", lambda e: self._key(self.hi))
        self.paint()

    def _clamp(self, v): return max(self.lo, min(self.hi, int(round(v))))

    def _x(self, v):
        k = px(5); return k + (self.w - 2 * k) * (v - self.lo) / max(1, self.hi - self.lo)

    def paint(self):
        c, h = self.cv, self.h; c.delete("all"); en = self.enabled; y = h // 2; k = px(5)
        fg = C["accent"] if en else C["disabled"]; c.configure(bg=self.pbg); self.val_l.configure(bg=self.pbg)
        c.create_line(k, y, self.w - k, y, fill=C["line"] if en else C["disabled"], width=px(1))
        x = self._x(self.value); c.create_line(k, y, x, y, fill=fg, width=px(2))
        c.create_rectangle(x - px(4), y - px(6), x + px(4), y + px(6), fill=C["text"] if en else C["disabled"], outline=self.pbg)
        self.val_l.configure(text=f"{self.value}%", fg=C["text"] if en else C["muted"]); self.configure(highlightcolor=C["focus"])

    def _mouse(self, e):
        if not self.enabled: return
        self.focus_set(); k = px(5)
        x = e.x if e.widget is self.cv else self.w
        self.set(self.lo + (x - k) / max(1, self.w - 2 * k) * (self.hi - self.lo), notify=True)

    def _key(self, v):
        if self.enabled: self.set(v, notify=True)
        return "break"

    def get(self): return self.value

    def set(self, v, notify=False):
        v = self._clamp(v); changed = v != self.value; self.value = v; self.paint()
        if notify and changed and self.command: self.command(v)

    def set_enabled(self, on):
        self.enabled = bool(on); self.configure(takefocus=1 if on else 0); self.paint()


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)
