"""Pick a window with the mouse (optional; the list picker does the same from the keyboard).

pick(root, hide=[...], done=fn): CPR hides its windows, a nearly invisible full-screen layer shows a crosshair and
catches the click (so the click never reaches the other app), the window under the pointer is outlined with a
two-tone frame and its title is shown in a small high contrast tooltip. Click = choose, Esc or right-click = cancel.
The hit test is detect.window_at (WindowFromPoint + GetAncestor(GA_ROOT)), which skips CPR's own windows.
done(hit) gets dict(hwnd, title, exe, rect), or None when cancelled. Nothing is clicked, focused or typed."""
import ctypes, os, re, sys
import tkinter as tk
import detect, guards
from theme import C, F, px


def spec_for(hit):
    """The window match for a picked window: its exact title and its program, so it can never match every window."""
    exe = re.split(r"[\\/]", hit.get("exe") or "")[-1]          # the file name (Windows or / separators)
    return {"title_regex": ["^" + re.escape(hit["title"]) + "$"], "require_exe_contains": exe, "exclude_exe_contains": ""}


def match_text(spec, hits):
    """(text, colour role) for the 'Matches N windows' check under a window choice."""
    pats = [p for p in spec.get("title_regex", []) if p.strip()]
    if not pats:
        return "\u2717 No window chosen yet \u2014 use Pick with mouse or Choose from list.", "critical"
    if any(guards.is_wildcard(p) for p in pats) and not spec.get("require_exe_contains", "").strip():
        return "\u2717 This pattern matches every window. Pick the window again or add a program.", "critical"
    if not hits:
        return "\u25cb Matches no open window right now (that's fine if it isn't open).", "muted"
    if len(hits) == 1:
        return f"\u2713 Matches 1 window: \u201c{hits[0]['title'][:70]}\u201d", "success"
    return (f"\u26a0 Matches {len(hits)} windows \u2014 CPR will ask which one: " + "; ".join(f"\u201c{h['title'][:30]}\u201d" for h in hits[:3]), "caution")


def virtual_screen():
    if sys.platform != "win32":
        return 0, 0, 1280, 800
    g = ctypes.windll.user32.GetSystemMetrics
    return g(76), g(77), g(78), g(79)     # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN


def cursor_pos():
    if sys.platform != "win32":
        return 0, 0
    from ctypes import wintypes
    p = wintypes.POINT(); ctypes.windll.user32.GetCursorPos(ctypes.byref(p)); return p.x, p.y


class Picker:
    """One mouse pick. Use pick() below."""
    EDGE = 4

    def __init__(self, root, hide, done, hit_test=None):
        self.root, self.hide, self.done, self.hit_test = root, [w for w in hide if w is not None], done, hit_test or detect.window_at
        self.hit, self.closed, self.states = None, False, {}
        for w in self.hide:                                # get CPR out of the way
            try: self.states[w] = w.state(); w.withdraw()
            except tk.TclError: pass
        x, y, w, h = virtual_screen()
        self.layer = tk.Toplevel(root); self.layer.overrideredirect(True); self.layer.attributes("-topmost", True)
        self.layer.geometry(f"{w}x{h}+{x}+{y}"); self.layer.configure(bg=C["bg"], cursor="crosshair")
        try: self.layer.attributes("-alpha", 0.01)          # almost invisible, still catches the click
        except tk.TclError: pass
        self.layer.title("CPR window picker")
        # outline: four bars, yellow with a black edge (visible on any background), and the title tooltip
        self.bars = []
        for _ in range(4):
            b = tk.Toplevel(root); b.overrideredirect(True); b.attributes("-topmost", True); b.configure(bg=C["accent"], highlightthickness=1, highlightbackground=C["bg"])
            b.withdraw(); self.bars.append(b)
        self.tipw = tk.Toplevel(root); self.tipw.overrideredirect(True); self.tipw.attributes("-topmost", True); self.tipw.configure(bg=C["text"])
        self.tip = tk.Label(self.tipw, font=F["strong"], fg=C["bg"], bg=C["text"], padx=px(8), pady=px(4), justify="left")
        self.tip.pack(padx=1, pady=1); self.tip2 = tk.Label(self.tipw, font=F["caption"], fg=C["bg"], bg=C["text"], padx=px(8), justify="left"); self.tip2.pack(anchor="w", pady=(0, px(4)))
        self.help = tk.Toplevel(root); self.help.overrideredirect(True); self.help.attributes("-topmost", True); self.help.configure(bg=C["accent"])
        tk.Label(self.help, text="\u271b  Click the window to use  \u00b7  Esc cancels", font=F["h2"], fg=C["onAccent"], bg=C["accent"], padx=px(16), pady=px(8)).pack()
        self.help.update_idletasks(); self.help.geometry(f"+{x + (w - self.help.winfo_reqwidth()) // 2}+{y + px(12)}")
        self.layer.bind("<ButtonPress-1>", self.click); self.layer.bind("<ButtonPress-3>", lambda e: self.finish(None))
        self.layer.bind("<Escape>", lambda e: self.finish(None)); self.root.bind_all("<Escape>", lambda e: self.finish(None), add="+")
        self.layer.focus_force(); self.layer.grab_set()
        self.poll()

    def poll(self):
        if self.closed: return
        x, y = cursor_pos()
        try: hit = self.hit_test(x, y)
        except Exception: hit = None
        self.show(hit, x, y)
        self.layer.after(60, self.poll)

    def show(self, hit, x, y):
        if not hit or not hit.get("rect"):
            for b in self.bars: b.withdraw()
            self.tipw.withdraw(); self.hit = None; return
        if not self.hit or self.hit["hwnd"] != hit["hwnd"] or self.hit.get("rect") != hit["rect"]:
            l, t, r, b_ = hit["rect"]; e = px(self.EDGE)
            for bar, g in zip(self.bars, ((r - l, e, l, t), (r - l, e, l, b_ - e), (e, b_ - t, l, t), (e, b_ - t, r - e, t))):
                bar.geometry(f"{max(g[0], 1)}x{max(g[1], 1)}+{g[2]}+{g[3]}"); bar.deiconify(); bar.lift()
            self.tip.configure(text=hit["title"][:90] + ("\u2026" if len(hit["title"]) > 90 else ""))
            self.tip2.configure(text=os.path.basename(hit.get("exe") or "") or "program unknown")
        self.hit = hit
        self.tipw.deiconify(); self.tipw.update_idletasks()
        self.tipw.geometry(f"+{x + px(18)}+{y + px(22)}"); self.tipw.lift(); self.help.lift()

    def click(self, e):
        x, y = cursor_pos()
        try: hit = self.hit_test(x, y)
        except Exception: hit = None
        self.finish(hit)

    def finish(self, hit):
        if self.closed: return
        self.closed = True
        try: self.layer.grab_release()
        except tk.TclError: pass
        for w in [self.layer, self.tipw, self.help] + self.bars:
            try: w.destroy()
            except tk.TclError: pass
        try: self.root.unbind_all("<Escape>")
        except tk.TclError: pass
        for w, st in self.states.items():                 # bring CPR back
            try:
                w.deiconify()
                if st == "zoomed": w.state("zoomed")
                w.lift(); w.focus_force()
            except tk.TclError: pass
        self.done(hit)


def available():
    return sys.platform == "win32" or bool(os.environ.get("CPR_PICK_FAKE"))


def pick(root, hide, done, hit_test=None):
    """Start a mouse pick. done(hit or None) is called when it ends."""
    return Picker(root, hide, done, hit_test)


class Outline:
    """Outline a screen rectangle (a window or a part of one) with a two-tone frame for a moment. Read-only."""
    def __init__(self, root):
        self.root, self.bars, self.job = root, [], None

    def show_rect(self, rect, ms=None):
        self.hide()
        if not rect: return
        l, t, r, b = rect; e = px(3)
        for g in ((r - l, e, l, t), (r - l, e, l, b - e), (e, b - t, l, t), (e, b - t, r - e, t)):
            w = tk.Toplevel(self.root); w.overrideredirect(True); w.attributes("-topmost", True)
            w.configure(bg=C["accent"], highlightthickness=1, highlightbackground=C["bg"])
            w.geometry(f"{max(g[0], 1)}x{max(g[1], 1)}+{g[2]}+{g[3]}"); self.bars.append(w)
        if ms: self.job = self.root.after(ms, self.hide)

    def hide(self):
        if self.job:
            try: self.root.after_cancel(self.job)
            except tk.TclError: pass
            self.job = None
        for w in self.bars:
            try: w.destroy()
            except tk.TclError: pass
        self.bars = []
