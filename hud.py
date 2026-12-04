"""Run bar: a small window shown while a run is active. It never takes keyboard focus from the window CPR is
typing into (WS_EX_NOACTIVATE: clicks work, focus stays put), and it stays behind other apps while CPR works
(unless "Keep the run bar on top" is on). When CPR needs you (a paste to confirm, an action to do in a window, a
stop with a problem) the bar comes forward, fully opaque, on top of everything until you answer. It shows the mode, the round and the
current action, with Pause and Stop (Stop is the largest target). With "Ask me before each paste" on it shows
exactly what would happen next (target window title + text preview) with Paste / Skip / Stop. When CPR waits for
you (a hand-off step, a timeout with "Wait for me" on, or a pause) it says what to do and offers Continue.
Before an auto-started Live run it shows a countdown with Cancel. High contrast colours only (theme.C)."""
import ctypes, sys
import tkinter as tk
import theme
from theme import C, F, px, lab, Button
import hotkeys

# mode -> (symbol, word). The badge is an outlined chip: the word and the symbol carry the meaning, not colour.
BADGE = {"live": ("\u25cf", "Live"), "dry-run": ("\u25cb", "Dry-run"), "ask": ("\u25cf", "Live \u00b7 Ask")}


class Badge(tk.Frame):
    """Mode badge: symbol + word. Live is filled (white on black inverted), Dry-run is an outline."""
    def __init__(self, parent, bg=None):
        self.pbg = bg or C["bg"]
        super().__init__(parent, bg=C["line"], bd=0)
        self.l = tk.Label(self, font=F["strong"], padx=px(10), pady=px(2), bd=0); self.l.pack(padx=1, pady=1)
        self.mode = "dry-run"; self.set_mode("dry-run")

    def set_mode(self, m):
        self.mode = m if m in BADGE else "dry-run"; sym, word = BADGE[self.mode]
        live = self.mode != "dry-run"
        self.configure(bg=C["text"] if live else C["line"])
        self.l.configure(text=f"{sym} {word}", bg=C["text"] if live else self.pbg, fg=C["bg"] if live else C["text"])
        self.a11y = f"Mode: {word}"

    def text(self): return BADGE[self.mode][1]


def elide(text, font, width):
    """Cut text with an ellipsis to fit width pixels."""
    if font.measure(text) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if font.measure(text[:mid] + "\u2026") <= width: lo = mid
        else: hi = mid - 1
    return text[:lo].rstrip() + "\u2026"


class RunHud(tk.Toplevel):
    def __init__(self, master, on_confirm, on_skip, on_stop, on_pause, on_show_main):
        super().__init__(master)
        self.withdraw(); self.overrideredirect(True); self.attributes("-topmost", False)
        self.on_top, self.opacity, self.urgent = False, 100, False        # setting, percent, a prompt needs you
        self.title("CPR run bar"); self.a11y = "CPR run bar"
        self._drag, self._placed, self._mode, self._key, self._full = None, False, "dry-run", None, ""
        self.cb = dict(confirm=on_confirm, skip=on_skip, stop=on_stop, pause=on_pause, show=on_show_main)
        self.edge = tk.Frame(self, bg=C["text"]); self.edge.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.edge, bg=C["bg"]); self.inner.pack(fill="both", expand=True, padx=px(2), pady=px(2))
        top = tk.Frame(self.inner, bg=C["bg"]); top.pack(fill="x", padx=px(12), pady=(px(8), px(8)))
        self.logo = tk.Label(top, image=theme.logo_image(self, px(24)), bg=C["bg"], cursor="hand2", bd=0)
        self.logo.pack(side="left", padx=(0, px(8))); self.logo.bind("<Button-1>", lambda e: on_show_main()); theme.tip(self.logo, "Show the CPR window")
        self.badge = Badge(top); self.badge.pack(side="left", padx=(0, px(8)))
        self.l_round = lab(top, "", "caption", "muted"); self.l_round.pack(side="left", padx=(0, px(8)))
        self.right = tk.Frame(top, bg=C["bg"]); self.right.pack(side="right")
        self.b_close = Button(self.right, "", self.hide, kind="subtle", name="Hide the run bar", tipt="Hide the run bar", takefocus=False, pad=(6, 6), icon="cross")
        self.b_show = Button(self.right, "", on_show_main, takefocus=False, pad=(6, 6), tipt="Show the CPR window", icon="home", name="Show the CPR window")
        self.b_stop = Button(self.right, "Stop", on_stop, kind="danger", takefocus=False, big=True, pad=(20, 8), name="Stop the run", icon="stop", tipt="Stop (F9)")
        self.b_pause = Button(self.right, "Pause", on_pause, takefocus=False, pad=(12, 6), icon="pause", tipt="Pause (F8)")
        self._layout(True)
        self.l_action = lab(top, "", "body"); self.l_action.pack(side="left", fill="x", expand=True)
        theme.tip(self.l_action, "")
        # the prompt: ask-before-paste, hand-off and pause
        self.prompt = tk.Frame(self.inner, bg=C["bg"])
        tk.Frame(self.prompt, bg=C["accent"], height=px(2)).pack(fill="x")              # the yellow rule: CPR is waiting for you
        pv = tk.Frame(self.prompt, bg=C["bg"]); pv.pack(fill="x", padx=px(12), pady=(px(8), px(8)))
        self.l_what = lab(pv, "", "h2", "caution", wrap=True); self.l_what.pack(fill="x")
        self.l_title = lab(pv, "", "mono", wrap=True); self.l_title.pack(fill="x", pady=(px(4), 0))
        self.l_why = lab(pv, "", "body", "muted", wrap=True); self.l_why.pack(fill="x", pady=(px(4), 0))
        self.pbox = tk.Frame(pv, bg=C["line"]); self.pbox.pack(fill="x", pady=(px(8), 0))
        self.l_preview = tk.Text(self.pbox, height=4, wrap="word", font=F["mono"], bg=C["bg"], fg=C["text"], bd=0, highlightthickness=0,
                                 padx=px(8), pady=px(6), takefocus=0, cursor="arrow")
        self.l_preview.pack(fill="x", padx=1, pady=1)
        pr = tk.Frame(pv, bg=C["bg"]); pr.pack(fill="x", pady=(px(8), 0))
        self.l_keys = lab(pr, "", "caption", "muted"); self.l_keys.pack(side="left")
        self.b_confirm = Button(pr, "\u2713  Paste", on_confirm, kind="primary", takefocus=False, pad=(16, 6))
        self.b_skip = Button(pr, "Skip", on_skip, takefocus=False, pad=(12, 6), tipt="Don't do this; go on without it")
        self.b_confirm.pack(side="right"); self.b_skip.pack(side="right", padx=(0, px(8)))
        for w in (self.inner, top, self.l_round, self.l_action):
            w.bind("<ButtonPress-1>", self._press, add="+"); w.bind("<B1-Motion>", self._move, add="+")
        self.width = px(int(720 * min(theme.STATE["scale"], 1.3)))
        self._styled = False

    # ---- window style: never activated, not in the taskbar (on top only when set or when it needs you)
    def _no_activate(self):
        if self._styled or sys.platform != "win32":
            return
        try:
            u = ctypes.windll.user32; h = theme.hwnd_of(self)
            GWL_EXSTYLE = -20; WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = 0x08000000, 0x80
            get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW); put = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
            get.restype = put.restype = ctypes.c_ssize_t; get.argtypes = [ctypes.c_void_p, ctypes.c_int]; put.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
            put(h, GWL_EXSTYLE, get(h, GWL_EXSTYLE) | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
            self._styled = True
        except Exception:
            pass

    def show(self):
        """Show without taking focus, fading in (167 ms) unless animations are off."""
        was = self.winfo_viewable()
        self.update_idletasks(); self._no_activate(); self._fit()
        if not was:
            fade = theme.motion_on(); end = self.target_alpha()
            if fade: self.attributes("-alpha", 0.0)
            self.deiconify(); self._no_activate()
            if fade:
                for i, f in enumerate((0.25, 0.5, 0.75, 0.9, 1.0)):
                    self.after(int(167 * (i + 1) / 5), lambda f=f: self.attributes("-alpha", end * f / 100.0) if not self.urgent else theme.set_alpha(self, 100))
            else:
                theme.set_alpha(self, end)
        self.restack()

    def target_alpha(self):
        return 100 if self.urgent else theme.clamp_opacity(self.opacity)

    def set_opacity(self, pct):
        self.opacity = theme.clamp_opacity(pct)
        if not self.urgent: theme.set_alpha(self, self.opacity)

    def set_on_top(self, on):
        self.on_top = bool(on); self.restack()

    def restack(self, behind=False):
        """On top of everything while a prompt needs you or when set; otherwise a normal window, sent behind the
        other apps when a run starts (behind=True) so it never covers the Source or Target window."""
        if self.urgent or self.on_top:
            theme.z_order(self, "topmost")
        else:
            theme.z_order(self, "notopmost")
            if behind: theme.z_order(self, "bottom")

    def need_you(self, on):
        """A prompt that needs you: full opacity and on top of everything (never activated, so typing focus stays
        where it is). Off again when it is answered: back to the chosen opacity and behind the other apps."""
        on = bool(on)
        if on == self.urgent: return
        self.urgent = on; theme.set_alpha(self, self.target_alpha())
        self.restack(behind=not on)

    def hide(self):
        self.urgent = False; self.withdraw()

    def _fit(self):
        self.update_idletasks()
        h = self.inner.winfo_reqheight() + px(4)
        self.geometry(f"{self.width}x{h}")
        self._set_action(self._full)

    def place(self):
        if self._placed:
            return
        sw = self.winfo_screenwidth(); self.update_idletasks()
        self.geometry(f"+{(sw - self.width) // 2}+{px(12)}"); self._placed = True

    # ---- state
    def _set_action(self, text):
        self._full = text; self.update_idletasks()
        room = max(px(80), self.l_action.winfo_width() or (self.width - px(480)))
        self.l_action.configure(text=elide(text, F["body"], room)); self.l_action.tip_text = text

    def set_run(self, mode, round_text, action, paused=False, running=True, ask=False):
        self._mode = mode; self.badge.set_mode("ask" if (mode == "live" and ask) else mode); self.l_round.configure(text=round_text)
        self._set_action(action)
        self.b_pause.set_text("Resume" if paused else "Pause", icon="play" if paused else "pause")
        self._layout(running)
        self.edge.configure(bg=C["accent"] if self.prompt.winfo_manager() else C["text"])

    def _layout(self, running):
        """Right side of the bar: Pause, Stop (largest), Details, and Hide only when no run is active."""
        for b in (self.b_pause, self.b_stop, self.b_show, self.b_close): b.pack_forget()
        for b in ((self.b_pause, self.b_stop) if running else ()) + (self.b_show,) + (() if running else (self.b_close,)):
            b.pack(side="left", padx=(px(8), 0))

    def _prompt(self, what, title, why, preview, confirm_text, skip, key_text, urgent=True):
        self.l_what.configure(text=what); self.l_title.configure(text=title)
        self.l_why.configure(text=why); self.l_why.pack_configure() if why else None
        if why and not self.l_why.winfo_manager(): self.l_why.pack(fill="x", pady=(px(4), 0), before=self.pbox)
        if not why and self.l_why.winfo_manager(): self.l_why.pack_forget()
        self.l_preview.configure(state="normal"); self.l_preview.delete("1.0", "end"); self.l_preview.insert("1.0", preview or ""); self.l_preview.configure(state="disabled")
        if preview and not self.pbox.winfo_manager(): self.pbox.pack(fill="x", pady=(px(8), 0), after=self.l_why if why else self.l_title)
        if not preview and self.pbox.winfo_manager(): self.pbox.pack_forget()
        self.b_confirm.set_text(confirm_text)
        if skip and not self.b_skip.winfo_manager(): self.b_skip.pack(side="right", padx=(0, px(8)))
        if not skip and self.b_skip.winfo_manager(): self.b_skip.pack_forget()
        self.l_keys.configure(text=key_text)
        if not self.prompt.winfo_manager(): self.prompt.pack(fill="x")
        self.edge.configure(bg=C["accent"]); self.place(); self.need_you(urgent); self.show()
        if not urgent: theme.z_order(self, "top")       # paused: in view once, but not kept above your windows

    def set_prompt(self, info, confirm_key="", paused=False, pause_key=""):
        """info = Relay.awaiting (ask-before-paste or hand-off), or None. paused=True shows the pause prompt."""
        ck = hotkeys.label(confirm_key) if confirm_key else ""
        if not info and paused:
            key = ("paused",)
            if key != self._key:
                self._key = key
                self._prompt("Paused \u2014 CPR does nothing until you continue",
                             "Use any window: click what you need, then press Continue" + (f" ({ck})" if ck else "") + (f" or {hotkeys.label(pause_key)}" if pause_key else "") + ".",
                             "", "", "\u25b6  Continue", False, (f"{ck} = Continue" if ck else "Use the buttons to continue"), urgent=False)
            return
        if not info:
            if self.prompt.winfo_manager():
                self.prompt.pack_forget(); self.edge.configure(bg=C["text"]); self._fit()
            self.need_you(False); self._key = None; return
        key = (info.get("action"), info.get("title"), info.get("chars"), info.get("why"))
        if key == self._key:
            return
        self._key = key; dest = info.get("dest", "the target")
        if info.get("action") == "handoff":
            self._prompt(f"Waiting for you: do the action in {dest}, then press Continue" + (f" ({ck})" if ck else ""),
                         "Window: \u201c%s\u201d" % (info.get("title") or "?"),
                         ("Why: " + info.get("why", "")) + (f"\nWhat to do: {info['note']}" if info.get("note") else "") +
                         "\nCPR never clicks for you. Continue checks the window again" + ("; Skip goes on without waiting." if info.get("skippable", True) else "."),
                         "", "\u25b6  Continue", info.get("skippable", True), (f"{ck} = Continue" if ck else "Use the buttons to continue"))
        else:
            paste = info.get("action") == "paste"
            self._prompt(("Paste %s characters into %s?" % (f"{info.get('chars', 0):,}", dest)) if paste else f"Press Enter (send) in {dest}?",
                         "Window: \u201c%s\u201d   \u00b7   message box: %s" % (info.get("title", "?"), info.get("composer") or "(found)"), "",
                         info.get("preview") or "", "\u2713  Paste" if paste else "\u2713  Send", paste,
                         (f"{ck} = confirm" if ck else "Use the buttons to confirm"))

    def countdown(self, secs):
        self.badge.set_mode("live"); self.l_round.configure(text="")
        self.b_stop.set_text("Cancel", icon="cross"); self.set_run("live", "", f"Live starts in {secs} s \u2014 nothing is sent before then", False, True)
        self.b_pause.pack_forget()
        if self.prompt.winfo_manager(): self.prompt.pack_forget()
        self.place(); self.show()

    def stopped(self, title, ok=False):
        if self.prompt.winfo_manager(): self.prompt.pack_forget()
        self._key = None
        self.set_run(self._mode, "", title, False, False); self.b_stop.set_text("Stop", icon="stop")
        theme.set_colour(self.l_action, "text" if ok else "critical"); self.edge.configure(bg=C["text"] if ok else C["critical"])
        self.need_you(not ok); self.show()
        if ok: theme.z_order(self, "top")                 # the run is over: back in view, not on top

    def running(self):
        theme.set_colour(self.l_action, "text"); self.b_stop.set_text("Stop", icon="stop"); self.edge.configure(bg=C["text"])
        self.urgent = False; self.place(); self.show(); self.restack(behind=True)

    # ---- drag to move
    def _press(self, e): self._drag = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())

    def _move(self, e):
        if self._drag: self.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")
