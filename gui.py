"""CPR GUI (tkinter / ttk, high contrast only - see theme.py). Main window: Relay, Settings and Log tabs, a pinned
control dock, and an always-on-top run bar (hud.py) while a run is active. Dialogs live in dialogs.py, the mouse
window picker in picker.py. Run modes: Dry-run (read-only preview) and Live (copies and pastes by itself); the
"Ask me before each paste" switch turns on the confirm-every-paste behaviour (0.6 Step mode)."""
import ctypes, json, logging, os, queue, re, shutil, sys, threading, time
import tkinter as tk
from tkinter import filedialog, ttk
import boxmark, connection, detect, guards, hotkeys, icons, messages, picker, profiles, theme
import relay as R
from dialogs import AboutDialog, ConnectionsDialog, FirstRunGuide, ProbeDialog, ProfileEditor, TargetCheck, WindowPicker, run_bg
from hud import Badge, RunHud
from theme import C, F, px, fr, lab, set_colour, Button, Card, Combo, Entry, Meter, NumberBox, ScrollFrame, Segmented, Slider, Toggle
from version import APP_NAME, APP_TITLE, __version__

STATUS_ICON = {"success": "check", "caution": "warn", "critical": "cross", "text": "idle", "muted": "idle"}


class LogBridge(logging.Handler):
    """Log lines from any thread -> a queue the GUI drains on its timer."""
    def __init__(self):
        super().__init__(); self.q = queue.Queue()

    def emit(self, rec):
        try: self.q.put((rec.levelname, self.format(rec)))
        except Exception: pass


def redact(text):
    """Hide quoted text (window titles, message previews) for sharing a log."""
    text = re.sub(r"'[^'\n]{0,400}'", "'\u2039hidden\u203a'", text)
    text = re.sub(r'"[^"\n]{0,400}"', '"\u2039hidden\u203a"', text)
    return re.sub("\u201c[^\u201d\n]{0,400}\u201d", "\u201c\u2039hidden\u203a\u201d", text)


PILL = {"done": ("\u2713", "Finished"), "busy": ("\u25cc", "Working"), "unknown": ("?", "Unknown"), "not_found": ("\u2717", "Not found"),
        "idle": ("\u25cb", "Not watching"), "error": ("\u2717", "Error")}


class Panel(Card):
    """One cable end, App A or App B: a gold letter tile, the name (yours, or "App A"), one line that says what this
    side does, the picked window, and two visible buttons (Pick window / Change, Look again). Technical discovery
    notes stay under More options."""
    def __init__(self, parent, role, win):
        super().__init__(parent, pad=(16, 12)); self.role, self.win = role, win; b = self.body
        top = fr(b); top.pack(fill="x")
        self.tile = tk.Label(top, text=role.upper(), font=F["status"], bg=C["accent"], fg=C["onAccent"], width=2, bd=0, pady=px(2))
        self.tile.pack(side="left", anchor="n", padx=(0, px(12)))
        tcol = fr(top); tcol.pack(side="left", fill="x", expand=True)
        trow = fr(tcol); trow.pack(fill="x")
        self.port = lab(trow, "App " + role.upper(), "h2"); self.port.pack(side="left"); self.port.a11y = f"App {role.upper()} name"
        self.l_next = lab(trow, "Start here", "strong", "accent")
        nm = f"App {role.upper()}"
        self.b_menu = Button(top, "", self.window_menu, kind="subtle", icon="more", name=f"More ways to pick {nm}",
                             tipt=f"{nm}: pick with the mouse or choose from a list", pad=(6, 4))
        self.b_menu.pack(side="right", anchor="n")
        self.role_l = lab(tcol, "", "caption", "muted", wrap=True); self.role_l.pack(fill="x")
        self.head = lab(b, "", "strong", wrap=True)
        self.title = lab(b, "", "body", wrap=True)
        sr = fr(b); sr.pack(fill="x", pady=(px(8), 0))
        self.ic = theme.icon_label(sr, "idle", "muted"); self.ic.pack(side="left", padx=(0, px(6)))
        self.pill = lab(sr, "", "strong"); self.pill.pack(side="left", fill="x", expand=True); self.pill.a11y = f"{nm} state"
        self.notes_box = fr(b)
        self.sub = lab(self.notes_box, "", "caption", "muted"); self.sub.pack(anchor="w")
        self.l1, self.l2, self.l3 = (lab(self.notes_box, "", "caption", "muted", wrap=True) for _ in range(3))
        for l in (self.l1, self.l2, self.l3): l.pack(fill="x")
        self.asof = lab(self.notes_box, "", "caption", "muted"); self.asof.pack(anchor="w")
        self.choice = fr(b)            # shown only when CPR needs you to choose
        self.tail = fr(b, height=1); self.tail.pack(fill="x")
        self.l_match = lab(self.tail, "", "caption", "muted", wrap=True)
        br = fr(b); br.pack(fill="x", pady=(px(10), 0))
        self.b_mouse = Button(br, "Pick window", lambda: win.pick_any(role), icon="pick", name=f"Pick the window for {nm}",
                              tipt=f"Click the window to use as {nm}", pad=(12, 8))
        self.b_mouse.pack(side="left", fill="x", expand=True)
        self.b_look = Button(br, "Look again", lambda: win.recheck(role), icon="refresh", name=f"Look again at {nm} (read-only)",
                             tipt="Look at this window again (read-only, nothing is clicked)", pad=(10, 8))
        self.notes = []; self.is_next = None
        self.set_side("none")

    def window_menu(self):
        w, r = self.win, self.role
        if w.running() or w.countdown_left: return
        b = self.b_menu; menu = tk.Menu(b, tearoff=0)
        menu.add_command(label="Pick with the mouse", command=lambda: w.pick_mouse(r))
        menu.add_command(label="Choose from a list", command=lambda: w.pick_list(r))
        try: menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally: menu.grab_release()

    def set_chosen(self, on):
        """Pick window (full width) before a window is picked; Change + Look again after."""
        label = "Change" if on else "Pick window"
        if self.b_mouse.text().strip() != label: self.b_mouse.set_text(label, icon="pick")
        self.b_mouse.a11y = f"{label} for App {self.role.upper()}"
        if on and not self.b_look.winfo_manager(): self.b_look.pack(side="left", padx=(px(8), 0))
        elif not on: self.b_look.pack_forget()

    def set_next(self, on):
        """The card whose pick comes next gets a gold border, "Start here" and the gold Pick button."""
        on = bool(on)
        if on == self.is_next: return
        self.is_next = on; self.set_edge(C["accent"] if on else C["hair"], px(2) if on else 1)
        self.b_mouse.set_kind("primary" if on else "secondary")
        if on: self.l_next.pack(side="left", padx=(px(10), 0))
        else: self.l_next.pack_forget()

    def show_notes_box(self, on):
        if on: self.notes_box.pack(fill="x", before=self.tail)
        else: self.notes_box.pack_forget()

    def set_names(self, name, sub, label=""):
        self.port.configure(text=label or f"App {self.role.upper()}")
        self.head.configure(text=name); self.sub.configure(text=sub)
        if name:
            if not self.head.winfo_manager(): self.head.pack(fill="x", pady=(px(8), 0), before=self.title if self.title.winfo_manager() else self.ic.master)
        else: self.head.pack_forget()

    def set_role(self, text):
        if self.role_l.cget("text") != text: self.role_l.configure(text=text)

    def set_side(self, st, words=None):
        icon, colour, text = connection.SIDE.get(st, ("question", "caution", st))
        theme.set_icon(self.ic, icon, colour); self.pill.configure(text=words or text); set_colour(self.pill, "text" if colour in ("success", "critical", "caution") else colour); self.side = st

    def set_pill(self, st):
        sym, word = PILL.get(st, ("?", st))
        icon = {"done": "check", "busy": "busy", "not_found": "cross", "error": "cross", "idle": "idle"}.get(st, "question")
        theme.set_icon(self.ic, icon, "critical" if st in ("not_found", "error") else "success" if st == "done" else "text"); self.pill.configure(text=word); set_colour(self.pill, "text")

    def set_title(self, text):
        t = text[:86] + "\u2026" if len(text) > 86 else text
        self.title.configure(text=f"\u201c{t}\u201d" if t else "")
        if text:
            if not self.title.winfo_manager(): self.title.pack(fill="x", pady=(px(2), 0), before=self.ic.master)
        else: self.title.pack_forget()

    def set_match(self, text, colour):
        self.l_match.configure(text=text); set_colour(self.l_match, colour)
        if text:
            if not self.l_match.winfo_manager(): self.l_match.pack(fill="x", pady=(px(4), 0))
        else: self.l_match.pack_forget()

    def show_notes(self, notes):
        """Discovery results while idle: [(icon, words)]; the icon is drawn as a symbol at the start of the line."""
        self.notes = notes or []
        sym = {"check": "\u2713", "cross": "\u2717", "warn": "\u26a0", "idle": "\u25cb"}
        lines = [f"{sym.get(i, '\u2022')} {t}" for i, t in self.notes]
        for l, t in zip((self.l1, self.l2, self.l3), [lines[0] if lines else "", lines[1] if len(lines) > 1 else "", "\n".join(lines[2:])]):
            l.configure(text=t); set_colour(l, "muted")
        for l, (i, _) in zip((self.l1, self.l2), self.notes[:2]):
            set_colour(l, "critical" if i == "cross" else "caution" if i == "warn" else "text")

    def show_choice(self, heading, options, choose, extra=None):
        """Ask exactly one thing: heading + one button per option (+ optional extra buttons). options: [(label, value)]."""
        for w in self.choice.winfo_children(): w.destroy()
        if not heading:
            self.choice.pack_forget(); return
        lab(self.choice, "? " + heading, "strong", "caution", wrap=True).pack(fill="x", pady=(px(6), px(4)))
        for label, val in options:
            Button(self.choice, label, lambda v=val: choose(v), pad=(10, 4), name=f"Use {label}").pack(anchor="w", pady=(0, px(4)))
        for label, fn, tipt in (extra or []):
            Button(self.choice, label, fn, kind="subtle", pad=(10, 4), tipt=tipt).pack(anchor="w")
        self.choice.pack(fill="x", before=self.tail)

    def show_look(self, d, has_stop_text=False, running=False):
        set_colour(self.l3, "muted")
        if not d:
            self.asof.configure(text="")
            return
        st = d["state"]; self.set_pill(st)
        t = d.get("title") or d.get("error") or "window not found"
        self.set_title(t)
        n = d.get("n", 1)
        self.l1.configure(text="" if st == "not_found" else (f"\u26a0 {n} windows match \u2014 you'll be asked which one" if n > 1 else "1 matching window"))
        set_colour(self.l1, "caution" if n > 1 else "muted")
        if st == "not_found":
            self.l2.configure(text="Open it and keep it on screen; CPR picks it up automatically.")
        elif not d.get("has_composer", True):
            self.l2.configure(text="\u2717 Chat box not found")
        else:
            self.l2.configure(text="Chat box: " + ("empty" if d.get("composer_empty") else "\u26a0 has text in it (CPR won't paste over it)"))
        set_colour(self.l2, "muted")
        if has_stop_text:
            if d.get("banner"):
                self.l3.configure(text="\u26a0 Stop message on screen: " + d["banner"][:50]); set_colour(self.l3, "critical")
            else:
                self.l3.configure(text="No stop message on screen")
        else:
            self.l3.configure(text="")
        tm = d.get("time")
        self.asof.configure(text=("Watching" if running else "Last looked") + (f" \u00b7 as of {time.strftime('%H:%M:%S', time.localtime(tm))}" if tm else ""))

    def set_enabled(self, on):
        self.b_mouse.set_enabled(on); self.b_menu.set_enabled(on); self.b_look.set_enabled(on)
        for w in self.choice.winfo_children():
            if isinstance(w, Button): w.set_enabled(on)


class HaltCard(Card):
    """Persistent report after a halt: \u2717 + plain words, what was and wasn't done, one fix button first (gold) and
    the rest. Errors sit on a red-tinted card with a red 2 px edge; a stop you asked for is a plain card with \u25a0."""
    LABELS = {"open_text": "Open the text", "open_log": "Open the log", "allow_once": "Allow this text once", "pick_window": "Pick the window",
              "edit_profile": "Edit details", "test_profile": "Test this connection", "copy_details": "Copy details", "details": "Details \u25b8"}

    def __init__(self, parent, action):
        super().__init__(parent, edge=C["critical"], fill=C["dangerTint"], thick=px(2), pad=(16, 12)); self.action = action; b = self.body
        top = fr(b); top.pack(fill="x")
        self.glyph = lab(top, "\u2717", "status", "critical"); self.glyph.pack(side="left", anchor="n", padx=(0, px(12)))
        self.title = lab(top, "", "h1", "text", wrap=True); self.title.pack(side="left", fill="x", expand=True)
        Button(top, "Dismiss", self.hide, kind="subtle", pad=(10, 4)).pack(side="right", anchor="n")
        self.when = lab(top, "", "caption", "muted"); self.when.pack(side="right", anchor="n", padx=px(8))
        self.text = lab(b, "", "body", wrap=True); self.text.pack(fill="x", pady=(px(4), 0))
        self.did = lab(b, "", "strong", wrap=True); self.did.pack(fill="x", pady=(px(6), 0))
        self.tech = lab(b, "", "mono", "muted", wrap=True)
        self.row = fr(b); self.row.pack(fill="x", pady=(px(10), 0)); self.shown = False

    def hide(self):
        self.pack_forget(); self.shown = False

    def show_halt(self, ex, ok=False, before=None):
        self.set_fill(C["surface"] if ok else C["dangerTint"]); self.set_edge(C["line"] if ok else C["critical"], px(2))
        self.glyph.configure(text="\u25a0" if ok else "\u2717"); set_colour(self.glyph, "text" if ok else "critical")
        self.title.configure(text=ex["title"]); set_colour(self.title, "text")
        self.text.configure(text=ex["body"]); self.did.configure(text="\n".join(ex["did"]))
        self.tech.configure(text="Details: " + ex["technical"]); self.tech.pack_forget(); self.when.configure(text=time.strftime("%H:%M:%S"))
        for w in self.row.winfo_children(): w.destroy()
        for i, a in enumerate(ex["actions"] + (["details"] if ex["technical"] else [])):
            Button(self.row, self.LABELS[a], lambda k=a: self._act(k), kind="primary" if (i == 0 and a != "details" and not ok) else "secondary",
                   pad=(12, 6)).pack(side="left", padx=(0, px(8)))
        theme.adopt(self, self.fill)
        if not self.shown:
            self.pack(fill="x", padx=(px(4), px(12)), pady=(0, px(8)), before=before) if before else self.pack(fill="x", pady=(0, px(8)))
        self.shown = True

    def _act(self, k):
        if k == "details":
            if self.tech.winfo_manager(): self.tech.pack_forget()
            else: self.tech.pack(fill="x", before=self.row)
        else:
            self.action(k)


class Rail(tk.Frame):
    """The four steps, Pick \u203a Check \u203a Preview \u203a Live: done ones get a green \u2713, the next one a gold border and the
    word "next", later ones are muted. Narrower than 700 px it collapses to "Step 3 of 4 \u00b7 Preview"."""
    NAMES = ("Pick", "Check", "Preview", "Live")

    def __init__(self, parent):
        super().__init__(parent); self.states, self.pills, self.narrow = None, [], None
        self.row = fr(self); self.short = lab(self, "", "strong")
        for i, n in enumerate(self.NAMES):
            if i: tk.Frame(self.row, bg=C["line"], height=px(2), width=px(16)).pack(side="left", padx=px(4))
            f = fr(self.row, highlightthickness=1, bd=0)
            g = tk.Label(f, font=F["strong"], bd=0, padx=px(8), pady=px(6)); g.pack(side="left")
            t = tk.Label(f, font=F["strong"], bd=0, padx=0, pady=px(6)); t.pack(side="left", padx=(0, px(14)))
            f.pack(side="left", fill="x", expand=True); self.pills.append((f, g, t, n))
        self.row.pack(fill="x"); self.a11y = "Steps"
        self.bind("<Configure>", self._layout)

    def _layout(self, e=None):
        narrow = (e.width if e else self.winfo_width()) < px(700)
        if narrow == self.narrow: return
        self.narrow = narrow
        if narrow: self.row.pack_forget(); self.short.pack(anchor="w")
        else: self.short.pack_forget(); self.row.pack(fill="x")

    def set(self, states):
        """states: four of done / next / current / later."""
        if states == self.states: return
        self.states = list(states); bg = self.master.cget("bg")
        for i, ((f, g, t, n), s) in enumerate(zip(self.pills, states)):
            fill = C["goldTint"] if s in ("next", "current") else C["surface"] if s == "done" else bg
            edge = C["accent"] if s in ("next", "current") else C["hair"]
            f.configure(bg=fill, highlightbackground=edge, highlightcolor=edge, highlightthickness=px(2) if s in ("next", "current") else 1)
            g.configure(text="\u2713" if s == "done" else str(i + 1), bg=fill, fg=C["success"] if s == "done" else C["accent"] if s in ("next", "current") else C["muted"])
            t.configure(text=n + ("  \u00b7 next" if s == "next" else "  \u00b7 running" if s == "current" else ""), bg=fill,
                        fg=C["muted"] if s == "later" else C["text"])
        k = next((i for i, s in enumerate(states) if s in ("next", "current")), 3)
        self.short.configure(text=f"Step {k + 1} of 4 \u00b7 {self.NAMES[k]}" + (" \u00b7 running" if states[k] == "current" else ""))


class Banner(Card):
    """The one big status line: a symbol, a short headline (\u2264 6 words) and one sub-line. The edge colour repeats the
    symbol: green \u2713 good, gold your move, red \u2717 stopped or failed, grey neutral. The headline is always white."""
    TONES = {"ok": "success", "move": "caution", "bad": "critical", "neutral": "line", "live": "text"}

    def __init__(self, parent):
        super().__init__(parent, thick=px(2), pad=(16, 12)); b = self.body; self.cur = None
        self.glyph = lab(b, "\u25cb", "status", "muted", width=2, anchor="center"); self.glyph.pack(side="left", anchor="n", padx=(0, px(10)))
        col = fr(b); col.pack(side="left", fill="x", expand=True)
        self.head = lab(col, "", "status", wrap=True); self.head.pack(fill="x"); self.head.a11y = "Status"
        self.sub = lab(col, "", "body", "muted", wrap=True); self.sub.pack(fill="x", pady=(px(2), 0))

    def set(self, tone, glyph, head, sub):
        if (tone, glyph, head, sub) == self.cur: return False
        self.cur = (tone, glyph, head, sub); c = self.TONES.get(tone, "line")
        self.set_edge(C[c], px(2)); self.glyph.configure(text=glyph); set_colour(self.glyph, "muted" if tone == "neutral" else c)
        self.head.configure(text=head); self.sub.configure(text=sub)
        return True


class DirChoice(tk.Frame):
    """Which way text goes: three always-visible choices, A \u2192 B, A \u2194 B, A \u2190 B. One Tab stop; the arrow keys
    move, a click chooses. The chosen one has a gold tint, a gold edge and a \u2713 (never colour alone)."""
    KEYS = (("a_to_b", "a_to_b", "A copies \u2192 B pastes"), ("two_way", "two_way", "both ways"), ("b_to_a", "b_to_a", "B copies \u2192 A pastes"))

    def __init__(self, parent, value, command, name="Which way"):
        self.pbg = parent.cget("bg")
        super().__init__(parent, bg=self.pbg, highlightthickness=px(2), highlightbackground=self.pbg, highlightcolor=C["focus"], takefocus=1, bd=0)
        self.value, self.command, self.enabled, self.a11y, self.segs, self.horizontal = value, command, True, name, {}, None
        self.box = tk.Frame(self, bg=self.pbg); self.box.pack()
        for key, icon, words in self.KEYS:
            edge = fr(self.box, bd=0, cursor="hand2"); inner = fr(edge, bd=0)
            inner.pack(fill="both", expand=True, padx=1, pady=1)
            la = tk.Label(inner, text="A", font=F["h2"], bd=0, width=2); ic = tk.Label(inner, bd=0); lb = tk.Label(inner, text="B", font=F["h2"], bd=0, width=2)
            ck = tk.Label(inner, text="", font=F["strong"], bd=0, width=2)
            for w in (la, ic, lb, ck): w.pack(side="left", pady=px(6)); w.bind("<Button-1>", lambda e, k=key: (self.focus_set(), self.choose(k)))
            edge.bind("<Button-1>", lambda e, k=key: (self.focus_set(), self.choose(k)))
            la.configure(padx=px(10)); ck.configure(padx=(px(4)))
            self.segs[key] = (edge, inner, la, ic, lb, ck, icon); theme.tip(edge, words)
        for k_, d in (("Left", -1), ("Up", -1), ("Right", 1), ("Down", 1)):
            self.bind(f"<KeyPress-{k_}>", lambda e, d=d: self.step(d))
        self.set_orient(False); self.paint()

    def set_orient(self, horizontal):
        if horizontal == self.horizontal: return
        self.horizontal = horizontal
        for i, (key, _, _) in enumerate(self.KEYS):
            e = self.segs[key][0]; e.grid_forget()
            if horizontal: e.grid(row=0, column=i, padx=(0 if i == 0 else px(8), 0))
            else: e.grid(row=i, column=0, pady=(0 if i == 0 else px(8), 0), sticky="ew")

    def step(self, d):
        keys = [k for k, _, _ in self.KEYS]; self.choose(keys[(keys.index(self.value) + d) % 3]); return "break"

    def choose(self, key):
        if not self.enabled or key == self.value: return
        self.value = key; self.paint()
        if self.command: self.command(key)

    def set(self, key):
        if key != self.value: self.value = key; self.paint()

    def get(self): return self.value

    def words(self): return dict((k, w) for k, _, w in self.KEYS)[self.value]

    def paint(self):
        for key, (edge, inner, la, ic, lb, ck, icon) in self.segs.items():
            sel = key == self.value; en = self.enabled
            fill = C["goldTint"] if sel and en else self.pbg
            ec = (C["accent"] if sel else C["line"]) if en else C["disabled"]
            fg = C["text"] if en else C["muted"]
            edge.configure(bg=ec); inner.pack_configure(padx=px(2) if sel else 1, pady=px(2) if sel else 1); inner.configure(bg=fill)
            for w in (la, lb): w.configure(bg=fill, fg=fg)
            ck.configure(bg=fill, fg=C["accent"] if en else C["muted"], text="\u2713" if sel else "")
            ic.configure(bg=fill, image=icons.image(ic, icon, theme.ipx(22), (C["accent"] if sel else C["text"]) if en else C["muted"]))
        self.configure(bg=self.pbg, highlightbackground=self.pbg)

    def set_enabled(self, on):
        on = bool(on)
        if on == self.enabled: return
        self.enabled = on; self.configure(takefocus=1 if on else 0); self.paint()


class Chip(tk.Frame):
    """A safety chip: a symbol and plain words, e.g. "\u2713 Ask before each paste: ON". A chip with a command is a
    button (Enter / Space); warn=True gives it a gold 2 px edge and \u26a0."""
    def __init__(self, parent, command=None, name=""):
        self.pbg = parent.cget("bg")
        super().__init__(parent, bg=self.pbg, highlightthickness=px(2), highlightbackground=self.pbg, highlightcolor=C["focus"], takefocus=1 if command else 0, bd=0)
        self.command, self.enabled, self.a11y, self._tf = command, True, name, bool(command)
        self.edge = fr(self, bd=0); self.edge.pack()
        self.inner = fr(self.edge, bd=0); self.inner.pack(padx=1, pady=1)
        self.g = tk.Label(self.inner, font=F["strong"], bd=0, padx=px(8), pady=px(4)); self.g.pack(side="left")
        self.t = tk.Label(self.inner, font=F["body"], bd=0, padx=0, pady=px(4)); self.t.pack(side="left", padx=(0, px(12)))
        self.cur = None
        for w in (self, self.edge, self.inner, self.g, self.t):
            w.bind("<Button-1>", lambda e: self.invoke())
            if command: w.configure(cursor="hand2")
        self.bind("<KeyPress-space>", lambda e: self.invoke()); self.bind("<Return>", lambda e: self.invoke())

    def invoke(self):
        if self.enabled and self.command: self.focus_set(); self.command()

    def set(self, text, warn=False):
        if (text, warn, self.enabled) == self.cur: return
        self.cur = (text, warn, self.enabled); en = self.enabled
        self.edge.configure(bg=(C["accent"] if warn else C["line"]) if en else C["disabled"])
        self.inner.pack_configure(padx=px(2) if warn else 1, pady=px(2) if warn else 1)
        for w in (self.inner, self.g, self.t): w.configure(bg=C["surface"])
        self.g.configure(text="\u26a0" if warn else "\u2713", fg=(C["accent"] if warn else C["success"]) if en else C["muted"])
        self.t.configure(text=text, fg=C["text"] if en else C["muted"], font=F["strong"] if warn else F["body"])
        self.a11y = ("Warning: " if warn else "") + text

    def text(self): return self.t.cget("text")

    def set_enabled(self, on):
        self.enabled = bool(on); self.configure(takefocus=1 if (on and self._tf) else 0)
        if self.cur: c = self.cur; self.cur = None; self.set(c[0], c[1])


class Steps(tk.Frame):
    """The loop as a row of steps: done ones get a check, the active one is filled (white) with an arrow."""
    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"]); self.labels, self.active = [], -1

    def set_names(self, names):
        for w in self.winfo_children(): w.destroy()
        self.labels = []
        for i, n in enumerate(names):
            l = tk.Label(self, text=n, font=F["caption"], bd=0, padx=px(8), pady=px(3), highlightthickness=1, highlightbackground=C["line"])
            l.grid(row=0, column=i * 2, sticky="w")
            if i < len(names) - 1: lab(self, "\u2192", "caption", "muted").grid(row=0, column=i * 2 + 1, padx=px(4))
            self.labels.append((l, n))
        self.set_active(self.active)

    def set_active(self, i):
        self.active = i
        for k, (l, n) in enumerate(self.labels):
            if k == i: l.configure(text="\u25b6 " + n, bg=C["text"], fg=C["bg"])
            elif 0 <= i and k < i: l.configure(text="\u2713 " + n, bg=C["bg"], fg=C["text"])
            else: l.configure(text=n, bg=C["bg"], fg=C["muted"])


class Window:
    def __init__(self, root, args, mode, home):
        self.root, self.args, self.home = root, args, home
        root.minsize(640, 480)
        theme.set_window_icon(root, default=True)
        self.cfg_path = args.config
        self.file_cfg = json.load(open(self.cfg_path, encoding="utf-8"))
        self.title_base = clean_title(self.file_cfg.get("ui", {}).get("title")); root.title(self.title_base)
        ui = self.file_cfg.get("ui", {})
        pid = args.profile if getattr(args, "profile_explicit", True) else (ui.get("last_profile") or args.profile)
        if not os.path.exists(profiles.path_for(home, pid)): pid = args.profile
        self.cfg = R.load_cfg(self.cfg_path, profile=pid, home=home, strict=False)
        self.profile = profiles.unswapped(self.cfg["profile"])
        self.pend, self.disc, self.hits, self.previewed, self.conn_state, self.primary_key = connection.Pending(), {"a": None, "b": None}, {"a": None, "b": None}, None, "none", "preview"
        self.ev_toggle, self.ev_stop, self.ev_confirm, self.ev_skip, self.ev_start = (threading.Event() for _ in range(5))
        self.relay, self.thread, self.started_at, self.phase_since, self.last_phase = None, None, 0, 0, "idle"
        self.result, self.start_role, self.allow_once, self.stopping, self.countdown_left = None, R.resolve_role(args.start_at, self.cfg), set(), False, 0
        self.done_q, self._alerted, self._count_job, self._dirty = queue.Queue(), False, None, False
        self.bridge = LogBridge(); self.raw_log = []
        self.log = R.setup_log(self.cfg["paths"]["log"], console=False, extra=self.bridge)
        self.hk = hotkeys.HotkeyManager(self.log)
        self.keys = hotkeys.keys_from_cfg(self.cfg)
        self.stop_status = self.hk.probe(self.keys["stop"])
        self.hud = RunHud(root, self.ev_confirm.set, self.ev_skip.set, self.stop, self.ev_toggle.set, self.bring_to_front)
        # gold outlines on the message boxes found while you set up a connection (until a run starts)
        self.marks = boxmark.Marks(root, px(3), C["accent"], on_gone=self._marks_gone); self.marks_armed = False
        ui0 = self.file_cfg.get("ui", {})
        self.opacity = theme.clamp_opacity(ui0.get("opacity", 100)); self.attn, self._op_job = False, None
        self.hud.set_opacity(self.opacity); self.hud.set_on_top(bool(ui0.get("run_bar_on_top", False)))
        run = self.file_cfg.get("run", {})
        self.ask = bool(getattr(args, "ask", False) or run.get("ask_before_paste", False))
        if mode == "step": mode, self.ask = "live", True
        self.mode = mode
        self._build()
        self.log.info("CPR %s  project dir: %s  (frozen=%s)  profile: %s", __version__, home, getattr(sys, "frozen", False), self.profile["name"])
        if not self.stop_status[0]:
            self.log.warning("stop key %s is not available: %s", hotkeys.label(self.keys["stop"]), self.stop_status[1])
        R.prune_rounds(self.cfg, self.log)
        self.apply_profile(); self.register_idle_keys(); self.set_mode(self.mode)
        g = ui.get("geometry")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        if g and len(g) == 4 and 0 <= g[0] < sw - 80 and 0 <= g[1] < sh - 80:
            root.geometry(f"{max(640, g[2])}x{max(480, g[3])}+{g[0]}+{g[1]}")
        else:
            w, h = min(px(960), sw - 40), min(px(720), sh - 80); root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(10, (sh - h) // 3)}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()
        if args.autostart:
            root.after(600, self.request_start)
        # first use: no guide pops up; the home screen's next step is "Select App A" (the guide is in More)

    def nA(self): return self.profile["a"]["name"]
    def nB(self): return self.profile["b"]["name"]

    # ---- layout
    def _build(self):
        r = self.root; outer = tk.Frame(r, bg=C["bg"]); outer.pack(fill="both", expand=True, padx=px(16), pady=(px(10), px(12)))
        head = tk.Frame(outer, bg=C["bg"]); head.pack(fill="x", pady=(0, px(10)))
        self.logo = tk.Label(head, image=theme.logo_image(r, px(40)), bg=C["bg"], bd=0); self.logo.pack(side="left", padx=(0, px(10)))
        self.logo.a11y = APP_NAME + " logo"
        self.b_more = Button(head, "", self.more_menu, icon="more", name="More options", tipt="More: log, folders, config file, setup guide, about", pad=(8, 6)); self.b_more.pack(side="right")
        self.b_help = Button(head, "", self.about, icon="help", name="Help", tipt="Help: guides, keyboard shortcuts, version (F1)", pad=(8, 6)); self.b_help.pack(side="right", padx=(px(6), 0))
        self.b_settings = Button(head, "", lambda: self.show_page(1), icon="settings", name="Settings", tipt="Settings (Ctrl+2)", pad=(8, 6)); self.b_settings.pack(side="right", padx=(px(6), 0))
        self.b_home = Button(head, "", self.return_from_page, icon="b_to_a", name="Back to the connection", tipt="Back to the connection (Esc or Ctrl+1)", pad=(8, 6))
        # window opacity, right on the main screen (also in Settings > Display); never below 30%
        op = self._op_box = tk.Frame(head, bg=C["bg"]); op.pack(side="right", padx=(px(12), px(6)))
        lab(op, "\u25d0", "strong", "muted").pack(side="left", padx=(0, px(2)))
        self.s_opacity_main = Slider(op, theme.OPACITY_MIN, theme.OPACITY_MAX, self.opacity, self.opacity_changed, "Window opacity (main screen)", width=56)
        self.s_opacity_main.pack(side="left"); theme.tip(self.s_opacity_main, "Window opacity (30-100%). Prompts that need you stay fully opaque.")
        self.badge = Badge(head); self.badge.pack(side="right", padx=(px(8), 0))
        # the name and subtitle are packed last, so in a narrow window they are cut first, never the badge or the icons
        lab(head, APP_NAME, "title").pack(side="left", padx=(0, px(12)))
        tcol = tk.Frame(head, bg=C["bg"]); tcol.pack(side="left", fill="x", expand=True)
        self.l_sub = lab(tcol, "Copy a reply from one app, paste it into another", "body", "muted"); self.l_sub.pack(anchor="w")
        sub_full = self.l_sub.cget("text")
        # a subtitle that doesn't fit is left out rather than cut mid-word
        tcol.bind("<Configure>", lambda e: self.l_sub.configure(text=sub_full if e.width >= F["body"].measure(sub_full) + px(4) else ""), add="+")
        self.keywarn = Card(outer, edge=C["caution"], thick=px(2)); self.keywarn_l = lab(self.keywarn.body, "", "body", "text", wrap=True); self.keywarn_l.pack(fill="x")
        # the dock is packed before the pages so Start / Stop always stay visible, even at 640 x 480. Stop is always
        # shown and never moves: idle it is greyed (its square stays red), running it is the red button.
        dock = self.dock = Card(outer, pad=(12, 10)); dock.pack(side="bottom", fill="x", pady=(px(8), 0)); d = dock.body
        mr = self._meters = fr(d); mr.columnconfigure(0, weight=1, uniform="m"); mr.columnconfigure(1, weight=1, uniform="m")
        for col, (name, attr) in enumerate((("Rounds", "round"), ("Current wait", "wait"))):
            c = fr(mr); c.grid(row=0, column=col, sticky="ew", padx=(0, px(8)) if col == 0 else (px(8), 0))
            t = fr(c); t.pack(fill="x"); lab(t, name, "caption", "muted").pack(side="left")
            l = lab(t, "-", "caption"); l.pack(side="right"); setattr(self, "l_" + attr, l)
            m = Meter(c, name); m.pack(fill="x", pady=(px(4), 0)); setattr(self, "m_" + attr, m)
        br = fr(d); br.pack(fill="x")
        self.b_start = Button(br, "Preview (Dry-run)", self.primary_action, kind="primary", tipt="The next step (Ctrl+Enter)", big=True, icon="preview", pad=(18, 9))
        self.b_stop = Button(br, "S&top", self.stop, tipt="Stop works while CPR is running (also the stop key, or Stop on the run bar)", big=True, icon="stop",
                             keep_icon="danger", pad=(16, 9))
        self.b_pause = Button(br, "&Pause", self.ev_toggle.set, tipt="Pause: CPR does nothing until you press Continue (F8)", icon="pause", pad=(12, 9))
        self.b_confirm = Button(br, "&Continue", self.ev_confirm.set, tipt="Confirm the action shown here or continue (F7)", icon="play", pad=(12, 9))
        self.l_time = lab(br, "", "caption", "muted"); br.grid_columnconfigure(4, weight=1); self._dock_br, self._dock_wide = br, None
        br.bind("<Configure>", lambda e: self.dock_layout())
        self.l_next_hint = lab(d, "", "body", "text", wrap=True); self.l_next_hint.a11y = "Why the next action is unavailable"
        sr = fr(d); sr.pack(fill="x", pady=(px(6), 0))
        self._dock_status = sr
        self.l_live_phase = lab(d, "", "strong", wrap=True); self.l_live_phase.a11y = "Current relay activity"
        self.ic_status = theme.icon_label(sr, "idle", "muted", size=theme.ipx(16)); self.ic_status.pack(side="left", padx=(0, px(6)))
        self.l_keys = lab(sr, "", "caption", "muted")
        self.l_status = lab(sr, "No relay running.", "body", "muted", wrap=True); self.l_status.pack(side="left", fill="x", expand=True); self.l_status.a11y = "Status"
        self.dock_layout()
        ttk.Style(r).layout("Plain.TNotebook.Tab", [])           # pages without tabs: the header icons switch them
        self.tabs = ttk.Notebook(outer, style="Plain.TNotebook"); self.tabs.pack(fill="both", expand=True)
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self.page_changed())
        self.update_keywarn()
        self.relay_scroll = ScrollFrame(self.tabs); self._relay_page(self.relay_scroll.inner); self.tabs.add(self.relay_scroll, text="Relay")
        st = tk.Frame(self.tabs, bg=C["bg"])
        sb = tk.Frame(st, bg=C["bg"]); sb.pack(side="bottom", fill="x", pady=(px(8), px(4)), padx=(px(4), px(12)))
        self.b_save = Button(sb, "&Save as defaults", self.save_settings, kind="primary", tipt="Keep these settings for next time"); self.b_save.pack(side="right")
        self.b_revert = Button(sb, "Revert\u2026", self.revert_settings, tipt="Discard unsaved changes"); self.b_revert.pack(side="right", padx=(0, px(8)))
        self.l_dirty = lab(sb, "", "caption", "caution", wrap=True); self.l_dirty.pack(side="left", fill="x", expand=True)
        self.settings_scroll = ScrollFrame(st); self.settings_scroll.pack(fill="both", expand=True); self._settings_page(self.settings_scroll.inner)
        self.tabs.add(st, text="Settings")
        lg = tk.Frame(self.tabs, bg=C["bg"]); self._log_page(lg); self.tabs.add(lg, text="Log")
        for sc in (self.relay_scroll, self.settings_scroll): theme.follow_focus(sc)
        r.bind("<Control-Return>", lambda e: self.primary_action()); r.bind("<F1>", lambda e: self.about())
        for i in range(3): r.bind(f"<Control-Key-{i + 1}>", lambda e, i=i: self.show_page(i))
        r.bind("<Escape>", lambda e: self.return_from_page())
        r.bind("<Control-o>", lambda e: self.open_saved()); r.bind("<Control-n>", lambda e: self.new_profile()); r.bind("<Control-s>", lambda e: self.save_connection())
        if not (self.chosen("a") or self.chosen("b")):
            # nothing connected yet: say what to do (not "Ready"), and a new connection asks before each paste (in memory; saved only if you change it)
            self.flash("No run yet. Nothing has been copied.", "muted")
            if not self.ask: self.ask = True; self.t_ask.set(True); self.update_state()
        self.show_dirty(); self.update_keys_hint(); self.b_start.focus_set()

    def dock_layout(self, force=False):
        """Primary (always first) and Stop (always second, never moves); Pause / Continue join while running and move to
        a second row when the dock is too narrow (small window, 150 % scaling, a long primary label)."""
        br = self._dock_br; bs = (self.b_start, self.b_stop, self.b_pause, self.b_confirm)
        busy = self.running() or bool(self.countdown_left)
        need = sum(b.winfo_reqwidth() for b in bs) + px(60)
        w = br.winfo_width(); wide = w <= 1 or w >= need
        layout = (wide, busy)
        if self._dock_wide == layout and not force: return
        self._dock_wide = layout
        for b in bs + (self.l_time,): b.grid_forget()
        self.b_start.grid(row=0, column=0, padx=(0, px(12)), sticky="w")
        self.b_stop.grid(row=0, column=1, padx=(0, px(12)), sticky="w")
        if not busy:
            self._meters.pack_forget(); self.l_keys.pack_forget(); self.l_live_phase.pack_forget()
            return
        self._meters.pack(fill="x", before=br, pady=(0, px(8)))
        self.l_live_phase.pack(fill="x", pady=(px(4), 0), before=self._dock_status)
        if wide:
            self.b_pause.grid(row=0, column=2, padx=(0, px(8)), sticky="w")
            self.b_confirm.grid(row=0, column=3, padx=(0, px(8)), sticky="w")
            self.l_keys.pack(side="right", before=self.l_status)
        else:
            self.b_pause.grid(row=1, column=0, padx=(0, px(8)), pady=(px(6), 0), sticky="w")
            self.b_confirm.grid(row=1, column=1, pady=(px(6), 0), sticky="w")
            self.l_keys.pack_forget()
        self.l_time.grid(row=0, column=4, sticky="e")

    def more_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        for txt, fn in (("Log  (Ctrl+3)", lambda: self.show_page(2)), (None, None),
                        ("Open logs folder", lambda: self.open_path(os.path.join(self.home, "logs"))), ("Open config.json", lambda: self.open_path(self.cfg_path)),
                        ("Open profiles folder", lambda: self.open_path(os.path.join(self.home, "profiles"))), (None, None),
                        ("Setup guide\u2026", self.first_run), ("About CPR\u2026", self.about)):
            if txt is None: m.add_separator()
            else: m.add_command(label=txt, command=fn)
        b = self.b_more; m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _relay_page(self, v):
        pad = dict(fill="x", padx=(px(4), px(12)))
        # the four steps and the one big status line
        self.rail = Rail(v); self.rail.pack(pady=(px(4), px(10)), **pad)
        self.banner = Banner(v); self.banner.pack(pady=(0, px(10)), **pad)
        # connection bar: saved connections + name; the actions on it live under More options
        pr = tk.Frame(v, bg=C["bg"]); pr.pack(pady=(0, px(6)), **pad)
        self.b_saved = Button(pr, "", self.open_saved, icon="folder", name="Saved connections", tipt="Saved connections (Ctrl+O)", pad=(6, 4))
        self.b_saved.pack(side="left", padx=(0, px(8)))
        self.l_conn = lab(pr, "-", "strong"); self.l_conn.pack(side="left", fill="x", expand=True); self.l_conn.a11y = "Connection name"
        adv = tk.Frame(v, bg=C["bg"])
        self.options_panel = adv
        tools = tk.Frame(adv, bg=C["bg"]); tools.pack(pady=(px(4), px(8)), **pad)
        self.b_manage = Button(tools, "Manage\u2026", self.manage_menu, name="Manage connections", tipt="Duplicate, rename, delete, import, export", pad=(10, 4))
        self.b_edit = Button(tools, "Edit details\u2026", self.edit_profile, name="Edit connection details (advanced)", tipt="Edit details (advanced: chat boxes, finished detection, hand-off)", pad=(10, 4))
        self.b_save_conn = Button(tools, "Save connection", self.save_connection, icon="save", name="Save this connection", tipt="Save this connection with a name (Ctrl+S)", pad=(10, 4))
        self.b_new = Button(tools, "New", self.new_profile, icon="plus", name="New connection", tipt="New connection (Ctrl+N)", pad=(10, 4))
        self.b_save_conn.pack(side="left")
        for b in (self.b_new, self.b_edit, self.b_manage): b.pack(side="left", padx=(px(6), 0))
        self.cb_profile = Combo(v, [], 0, "Connection", 30); self.cb_profile.ids = []        # kept for keyboard users / tests; not shown
        self.reload_profiles(self.profile["id"]); self.cb_profile.bind("<<ComboboxSelected>>", lambda e: self.profile_changed())
        self.tag = lab(v, "", "body", "text", wrap=True)
        self.l_desc = lab(adv, "", "caption", "muted", wrap=True)
        self.halt = HaltCard(v, self.halt_action)
        # the cable: App A, which way, App B
        self.panels = tk.Frame(v, bg=C["bg"]); self.panels.pack(pady=(0, px(8)), **pad)
        self.p_a, self.p_b = Panel(self.panels, "a", self), Panel(self.panels, "b", self)
        self.dirbox = tk.Frame(self.panels, bg=C["bg"])
        self.l_which = lab(self.dirbox, "Which way?", "caption", "muted", anchor="center")
        self.cable_in = tk.Frame(self.dirbox, bg=C["line"])
        self.cable_out = tk.Frame(self.dirbox, bg=C["line"])
        self.b_direction = DirChoice(self.dirbox, self.flow(), self.set_flow)
        self.l_dirwords = lab(self.dirbox, "", "caption", "muted", anchor="center")
        self._pwide = None; self.panels.bind("<Configure>", self._panels_layout); self._panels_layout()
        self.coach = tk.Frame(v, bg=C["bg"])
        for i, (icon, words) in enumerate((("app", "Open both chat windows."), ("pick", "Pick App A, then App B."), ("preview", "Press Preview."))):
            theme.icon_label(self.coach, icon, "accent", size=theme.ipx(22)).pack(side="left", padx=(0 if not i else px(16), px(6)))
            lab(self.coach, f"{i + 1}  {words}", "body").pack(side="left")
        self.l_flow = lab(v, "", "body", wrap=True); self.l_flow.pack(pady=(0, px(10)), **pad)
        # safety chips: what Live will do, readable before Live (each opens or toggles its one setting)
        self.chips = tk.Frame(v, bg=C["bg"])
        self.c_ask = Chip(self.chips, lambda: self.t_ask.toggle(), "Ask before each paste")
        self.c_rounds = Chip(self.chips, self.open_rounds, "Round limit")
        self.c_key = Chip(self.chips, self.open_hotkeys, "Stop key")
        self.c_local = Chip(self.chips, None, "Local only")
        for i, c in enumerate((self.c_ask, self.c_rounds, self.c_key, self.c_local)): c.grid(row=0, column=i, sticky="w", padx=(0, px(6)), pady=(0, px(4)))
        self.chips.bind("<Configure>", self._chips_layout); self._chips_n = None
        self.b_options = Button(v, "\u25b8 More options", self.toggle_options, kind="subtle",
                                name="Show more options", tipt="Run settings, saved connection actions and details", pad=(8, 4))
        self.b_options.pack(anchor="w", padx=px(4), pady=(px(4), 0))
        self.options_open = False
        # preview (the Dry-run's result): what would be copied and where it would go, shown open after a preview;
        # anything unresolved always shows
        self.reh_card = Card(v, pad=(16, 12)); self.reh_open = False
        rr = fr(self.reh_card.body); rr.pack(fill="x")
        self.l_reh = lab(rr, "", "h2", wrap=True); self.l_reh.pack(side="top", fill="x"); self.l_reh.a11y = "Preview result"
        self.l_reh_block = lab(self.reh_card.body, "", "strong", "text", wrap=True); self.l_reh_block.a11y = "Unresolved"
        self.reh_cols = fr(self.reh_card.body); self.reh_cols.pack(fill="x", pady=(px(8), 0))
        self.reh_cols.columnconfigure(0, weight=1, uniform="r"); self.reh_cols.columnconfigure(1, weight=1, uniform="r")
        self.reh_from, self.reh_into = Card(self.reh_cols, fill=C["bg"], pad=(12, 8)), Card(self.reh_cols, fill=C["bg"], pad=(12, 8))
        self.reh_from.grid(row=0, column=0, sticky="nsew", padx=(0, px(6))); self.reh_into.grid(row=0, column=1, sticky="nsew", padx=(px(6), 0))
        self.reh_from_h, self.reh_into_h = lab(self.reh_from.body, "", "strong"), lab(self.reh_into.body, "", "strong")
        self.reh_from_t, self.reh_into_t = lab(self.reh_from.body, "", "body", wrap=True), lab(self.reh_into.body, "", "body", wrap=True)
        for w_ in (self.reh_from_h, self.reh_from_t, self.reh_into_h, self.reh_into_t): w_.pack(fill="x", pady=(0, px(2)))
        self.b_reh = Button(self.reh_card.body, "Details", self.toggle_reh, kind="subtle", icon="expand", name="Preview details (collapsed)", pad=(8, 4), isize=theme.ipx(16),
                            tipt="Show or hide everything the preview found (Enter or Space)")
        self.b_reh.pack(side="top", anchor="w", pady=(px(6), 0))
        self.b_reh_save = Button(self.reh_card.body, "Save report\u2026", self.save_preview_report, kind="subtle", icon="save",
                                 name="Save the preview report as a text file", tipt="Save the preview report as a text file", pad=(8, 4), isize=theme.ipx(16))
        self.b_reh_save.pack(side="top", anchor="w", pady=(px(4), 0)); self._reh_report = ""
        self.reh_body = fr(self.reh_card.body)
        self.reh_lines = lab(self.reh_body, "", "caption", wrap=True); self.reh_lines.pack(fill="x")
        # Run settings retain their existing behavior but live inside a disclosure.
        v = adv
        self.run_hdr = theme.section_header(v, "Run"); self.run_hdr.pack(pady=(px(4), px(8)), **pad)
        mr = tk.Frame(v, bg=C["bg"]); mr.pack(**pad)
        lab(mr, "Mode", "body", "muted").pack(side="left", padx=(0, px(8)))
        self.seg_mode = Segmented(mr, [("dry-run", "Dry-run (preview)"), ("live", "Live")], self.mode, self.set_mode, "Mode"); self.seg_mode.pack(side="left")
        lab(mr, "Max rounds", "body", "muted").pack(side="left", padx=(px(16), px(8)))
        self.s_rounds = NumberBox(mr, 1, 500, self.args.max_rounds or self.cfg["safety"]["max_rounds"], 1, 0, "", "Max rounds"); self.s_rounds.pack(side="left")
        self.l_startlab = lab(mr, "Start with", "body", "muted"); self.l_startlab.pack(side="left", padx=(px(16), px(8)))
        self.seg_start = Segmented(mr, [("a", "A"), ("b", "B")], self.start_role, self.set_start, "Start with"); self.seg_start.pack(side="left")
        self.l_modehint = lab(v, "", "caption", "muted", wrap=True); self.l_modehint.pack(pady=(px(4), px(4)), **pad)
        opts = tk.Frame(v, bg=C["bg"]); opts.pack(pady=(px(2), px(4)), **pad)
        self.t_ask = Toggle(opts, "Ask me before each paste and each Enter", self.ask, self.ask_changed, "Ask me before each paste")
        self.t_ask.grid(row=0, column=0, sticky="w")
        self.t_wait = Toggle(opts, "Wait for me when I need to click something", self.profile.get("wait_for_me", True), self.wait_changed, "Wait for me when I need to click something")
        self.t_wait.grid(row=1, column=0, sticky="w", pady=(px(6), 0))
        theme.tip(self.t_ask, "On: you confirm every paste and every Enter on the run bar. New or changed connections start with this on.")
        theme.tip(self.t_wait, "If an app doesn't finish in time, CPR pauses and asks you to act, then goes on when you press Continue. Saved with the connection.")
        self.l_starthint = lab(v, "", "caption", "muted", wrap=True); self.l_starthint.pack(**pad)
        # details (progressive disclosure): the loop, checks and the last text
        dh = tk.Frame(v, bg=C["bg"]); dh.pack(pady=(px(10), px(4)), **pad)
        self.b_details = Button(dh, "Details", self.toggle_details, kind="subtle", icon="log", name="Show details", tipt="The steps of a round, the checks and the last text sent", pad=(6, 4))
        self.b_details.pack(side="left")
        self.l_phase = lab(dh, "Idle", "body", wrap=True); self.l_phase.pack(side="left", fill="x", expand=True, padx=(px(12), 0)); self.l_phase.a11y = "Current step"
        self.details = tk.Frame(v, bg=C["bg"])
        self.steps = Steps(self.details); self.steps.pack(fill="x", pady=(0, px(6)))
        self.l_guards = lab(self.details, "", "caption", "muted", wrap=True); self.l_guards.pack(fill="x")
        lr = tk.Frame(self.details, bg=C["bg"]); lr.pack(fill="x", pady=(px(8), px(12)))
        lab(lr, "Last text sent", "body", "muted").pack(side="left", padx=(0, px(8)))
        Button(lr, "", lambda: self.open_path(os.path.join(self.home, "logs", "rounds")), icon="folder", name="Open the folder with saved texts", tipt="Open the folder with saved texts", pad=(6, 4)).pack(side="right")
        self.b_open_last = Button(lr, "Open", lambda: self.relay and self.relay.last_saved and self.open_path(self.relay.last_saved), tipt="Open the saved text", pad=(10, 4))
        self.b_open_last.pack(side="right", padx=(0, px(8)))
        self.l_last = lab(lr, "-", "caption", wrap=True); self.l_last.pack(side="left", fill="x", expand=True)
        self.details_pad = pad

    def toggle_details(self):
        if self.details.winfo_manager(): self.details.pack_forget(); self.b_details.a11y = "Show details"
        else: self.details.pack(**self.details_pad); self.b_details.a11y = "Hide details"

    def _panels_layout(self, e=None):
        wide = (e.width if e else 900) >= px(560)
        if wide == self._pwide: return
        self._pwide = wide
        for p in (self.p_a, self.p_b, self.dirbox): p.grid_forget()
        for w in (self.l_which, self.cable_in, self.b_direction, self.cable_out, self.l_dirwords): w.grid_forget()
        self.b_direction.set_orient(not wide)
        if wide:
            self.cable_in.configure(width=px(10), height=px(3)); self.cable_out.configure(width=px(10), height=px(3))
            self.l_which.grid(row=0, column=1, pady=(0, px(4)))
            self.cable_in.grid(row=1, column=0, sticky="w"); self.b_direction.grid(row=1, column=1); self.cable_out.grid(row=1, column=2, sticky="e")
            self.l_dirwords.grid(row=2, column=1, pady=(px(4), 0))
            self.panels.columnconfigure(0, weight=1, uniform="p"); self.panels.columnconfigure(1, weight=0, uniform=""); self.panels.columnconfigure(2, weight=1, uniform="p")
            self.p_a.grid(row=0, column=0, sticky="nsew"); self.dirbox.grid(row=0, column=1, sticky="n", pady=(px(28), 0))
            self.p_b.grid(row=0, column=2, sticky="nsew")
        else:
            self.l_which.grid(row=0, column=0, sticky="w"); self.b_direction.grid(row=0, column=1, padx=px(8)); self.l_dirwords.grid(row=0, column=2, sticky="w")
            for c in (1, 2): self.panels.columnconfigure(c, weight=0, uniform="")
            self.panels.columnconfigure(0, weight=1, uniform="")
            self.p_a.grid(row=0, column=0, sticky="ew"); self.dirbox.grid(row=1, column=0, pady=px(8)); self.p_b.grid(row=2, column=0, sticky="ew")

    def _chips_layout(self, e=None):
        """Four chips in one row when they fit, else two rows of two."""
        w = e.width if e else self.chips.winfo_width()
        cs = (self.c_ask, self.c_rounds, self.c_key, self.c_local)
        n = 4 if w <= 1 or w >= sum(c.winfo_reqwidth() for c in cs) + px(8) else 2
        if n == self._chips_n: return
        self._chips_n = n
        for i, c in enumerate(cs): c.grid(row=i // n, column=i % n, sticky="w", padx=(0, px(6)), pady=(0, px(4)))

    def open_rounds(self):
        """The round-limit chip: open More options with the round limit focused."""
        if not self.options_open: self.toggle_options()
        self.root.after_idle(lambda: (self.relay_scroll.see(self.s_rounds), self.s_rounds.focus_set()))

    def open_hotkeys(self):
        self.show_page(1); self.root.after(150, lambda: self.settings_scroll.see(self.section_hdrs["hotkeys"]))

    def toggle_options(self):
        self.options_open = not self.options_open
        self.b_options.set_text(("\u25be" if self.options_open else "\u25b8") + " More options")
        self.b_options.a11y = ("Hide" if self.options_open else "Show") + " more options"
        if self.options_open: self.options_panel.pack(fill="x", pady=(px(8), 0), after=self.b_options)
        else: self.options_panel.pack_forget()
        for p in (self.p_a, self.p_b): p.show_notes_box(self.options_open)

    def manage_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        for txt, fn in (("Duplicate\u2026", self.dup_profile), ("Rename\u2026", self.rename_profile), ("Delete\u2026", self.delete_profile), (None, None),
                        ("Import\u2026", self.import_profile), ("Export\u2026", self.export_profile), ("Restore the example profile", self.restore_example)):
            if txt is None: m.add_separator()
            else: m.add_command(label=txt, command=fn)
        b = self.b_manage; m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    # defaults for "Reset to defaults" in each Settings section (the values shipped in config.json)
    DEFAULTS = {"timing": {"poll": 2.0, "a_to": 30, "b_to": 240, "busy_to": 90, "stable": 3},
                "safety": {"max_chars": 60000, "countdown": 5, "t_sensitive": True, "t_user": True},
                "hotkeys": {"key_stop": "F9", "key_pause": "F8", "key_confirm": "F7", "key_start": ""},
                "privacy": {"keep_days": 30, "t_save_text": True, "t_log_text": False, "t_restore": True, "t_history": True},
                "display": {"scale": 0},
                "advanced": {"t_pixel": True, "t_click": True, "t_value": True}}

    def _settings_page(self, v):
        """Settings as grouped cards: name, description, control on the right. Reset per section (with a confirm)."""
        c_, wt, keys = self.cfg, self.cfg["waits"], hotkeys.keys_from_cfg(self.cfg)
        pad = dict(fill="x", padx=(px(4), px(12)))
        lab(v, "Changes apply to the next Start. Save as defaults to keep them for next time. Display settings apply right away.", "caption", "muted", wrap=True).pack(pady=(px(8), px(4)), **pad)
        self.fields, self.toggles, self.section_hdrs = {}, {}, {}
        state = {"card": None, "n": 0}

        def section(title, key):
            hr = tk.Frame(v, bg=C["bg"]); hr.pack(pady=(px(12), px(4)), **pad)
            if key:
                Button(hr, "Reset to defaults\u2026", lambda k=key, t=title: self.reset_section(k, t), kind="subtle", name=f"Reset {title.lower()} settings to defaults", pad=(8, 2)).pack(side="right")
            theme.section_header(hr, title).pack(side="left", fill="x", expand=True); self.section_hdrs[title.lower()] = hr
            state["card"] = Card(v, pad=(12, 4)); state["card"].pack(**pad); state["card"].body.columnconfigure(0, weight=1); state["n"] = 0

        def card(key, title, desc, make, dirty=True):
            b = state["card"].body; n = state["n"]
            if n: tk.Frame(b, bg=C["hover"], height=1).grid(row=n * 2 - 1, column=0, columnspan=2, sticky="ew")
            t = tk.Frame(b, bg=C["bg"]); t.grid(row=n * 2, column=0, sticky="ew", pady=px(8))
            lab(t, title, "body").pack(anchor="w")
            if desc: lab(t, desc, "caption", "muted", wrap=True).pack(fill="x")
            w = make(b); w.grid(row=n * 2, column=1, sticky="e", padx=(px(12), 0), pady=px(8)); state["n"] += 1
            if key: self.fields[key] = w
            if dirty: self.watch(w)
            return w, t

        def toggle(attr, title, desc, on):
            w, _ = card(None, title, desc, lambda b: Toggle(b, "", on, None, title), dirty=False); setattr(self, attr, w); self.toggles[attr] = w; self.watch(w); return w

        section("Names", None)
        self.e_name_a, _ = card(None, "App A name", "Shown on the App A card instead of “App A”. Saved with this connection. Only the label changes: CPR finds the window the same way.",
                                lambda b: Entry(b, "", "App A name", width=22, placeholder="blank = App A"), dirty=False)
        self.e_name_b, _ = card(None, "App B name", "Shown on the App B card instead of “App B”. Saved with this connection.",
                                lambda b: Entry(b, "", "App B name", width=22, placeholder="blank = App B"), dirty=False)
        self.e_title, _ = card(None, "Title bar text", f"CPR's own title bar. The status is added after it, for example “My Relay — Ready to preview”. Blank = {APP_TITLE}.",
                               lambda b: Entry(b, self.file_cfg.get("ui", {}).get("title", ""), "Title bar text", width=22, placeholder=f"blank = {APP_TITLE}"), dirty=False)
        for e in (self.e_name_a, self.e_name_b, self.e_title):
            e.bind("<Return>", lambda _e: self.save_names()); e.bind("<FocusOut>", lambda _e: self.save_names())
        own = self.profile["id"] != profiles.DEFAULT_ID
        for r_ in ("a", "b"): getattr(self, "e_name_" + r_).set_text(self.profile[r_].get("label", "") if own else "")
        section("Timing", "timing")
        card("poll", "Check every (seconds)", "How often CPR looks at the windows.", lambda b: NumberBox(b, 0.5, 30, c_["poll_interval_s"], 0.5, 1, " s", "Check every"))
        card("a_to", "Source may take up to (minutes)", "Then CPR waits for you, or stops if Wait for me is off.", lambda b: NumberBox(b, 1, 1440, wt.get("a_timeout_s", 1800) / 60, 5, 0, " min", "Source timeout"))
        card("b_to", "Target may take up to (minutes)", "Then CPR waits for you, or stops if Wait for me is off.", lambda b: NumberBox(b, 1, 2880, wt.get("b_timeout_s", 14400) / 60, 15, 0, " min", "Target timeout"))
        card("busy_to", "Time for the app to start working (seconds)", "After sending, the app should start working within this time.",
             lambda b: NumberBox(b, 10, 600, wt["busy_start_timeout_s"], 10, 0, " s", "Start working timeout"))
        card("stable", "Quiet checks before \u201cfinished\u201d", "How many checks in a row must show finished.", lambda b: NumberBox(b, 1, 10, wt["stable_polls"], 1, 0, "", "Quiet checks"))
        section("Safety", "safety")
        self.e_regex, _ = card("ab", "Text sent A \u2192 B must match", "A pattern checked against the first 300 characters. Saved in the profile.",
                               lambda b: Entry(b, "", "Text sent A to B must match", mono=True, placeholder="blank = any text"))
        self.e_regex_ba, _ = card("ba", "Text sent B \u2192 A must match", "Two-way profiles only. Saved in the profile.",
                                  lambda b: Entry(b, "", "Text sent B to A must match", mono=True, placeholder="blank = any text"))
        card("max_chars", "Largest text to send (characters)", "Longer texts stop the run.", lambda b: NumberBox(b, 100, 1_000_000, c_["safety"]["max_chars"], 1000, 0, " characters", "Largest text"))
        card("countdown", "Countdown before an auto-started Live run (seconds)", "Time to cancel a Live run started by a shortcut.",
             lambda b: NumberBox(b, 0, 30, c_["safety"].get("autostart_countdown_s", 5), 1, 0, " s", "Countdown"))
        toggle("t_sensitive", "Secrets check", "Stop before sending text that looks like a password, key or card number.", c_["safety"].get("sensitive_guard", True))
        toggle("t_user", "Wait while I'm using the keyboard or mouse", "Live types only after you stop for 2 seconds.", c_["safety"].get("pause_on_user_activity", True))
        section("Hotkeys", "hotkeys")
        self.key_edits, self.key_status = {}, {}
        for k, text, tp in (("stop", "Stop", "Works in any app, only while a run is active."),
                            ("pause", "Pause / resume", "Works in any app while a run is active. While paused, use your windows freely."),
                            ("confirm", "Confirm / Continue", "Confirms a paste, or continues after you did something. Only while CPR waits for you. Pause never confirms."),
                            ("start", "Start (optional)", "Opens the Safety check from any app. Leave blank to keep it off.")):
            def mk(b, k=k, text=text):
                f = tk.Frame(b, bg=C["bg"]); e = Entry(f, keys[k], text, mono=True, width=14); e.pack(side="left")
                st = lab(f, "", "caption", "muted", width=24); st.pack(side="left", padx=(px(8), 0)); self.key_edits[k], self.key_status[k] = e, st
                e.var.trace_add("write", lambda *_: self.check_key_fields()); self.watch(e); return f
            card(None, text, tp, mk, dirty=False)
        self.b_testkey, t = card(None, "Test the stop key", "", lambda b: Button(b, "Test the stop key", self.test_stop_key, tipt="Press the stop key within 10 seconds to check that CPR receives it"), dirty=False)
        self.l_testkey = lab(t, "Press it within 10 seconds to check that CPR receives it.", "caption", "muted", wrap=True); self.l_testkey.pack(fill="x")
        section("Privacy", "privacy")
        pv = c_["privacy"]
        toggle("t_save_text", "Save each relayed text", "Kept in logs\\rounds so you can check what was sent.", pv["save_full_text"])
        card("keep_days", "Delete saved texts after (days)", "0 keeps them.", lambda b: NumberBox(b, 0, 3650, pv["keep_days"], 1, 0, " days", "Delete saved texts after"))
        toggle("t_log_text", "Write the first line of each text to relay.log", "Off by default.", pv["log_text_preview"])
        toggle("t_restore", "Put my clipboard back after each transfer", "Text only; other clipboard content is cleared.", pv["restore_clipboard"])
        toggle("t_history", "Keep relayed text out of clipboard history", "Also keeps it out of the cloud clipboard.", pv["hide_from_clipboard_history"])
        card(None, "Delete saved texts now", "Removes every file in logs\\rounds. Can't be undone.",
             lambda b: Button(b, "Delete\u2026", self.clear_rounds, name="Delete saved texts now", tipt="Delete all saved texts now (asks first)"), dirty=False)
        section("Display", "display")
        ui = self.file_cfg.get("ui", {})
        card(None, "Colours", "Dark, high contrast and the same everywhere: gold marks your next step, green means good, red means Stop or a problem, always with a symbol and words. When high contrast is on in the system settings, CPR uses those colours instead.",
             lambda b: lab(b, "\u25d1 " + ("System high contrast" if theme.STATE["hc"] else "CPR dark"), "strong"), dirty=False)
        self.t_motion, _ = card(None, "Reduce animations", "Animations are also off when animation effects are off in the system settings.",
                                lambda b: Toggle(b, "", bool(ui.get("reduce_motion", False)), self.motion_changed, "Reduce animations"), dirty=False)
        self.t_outline, _ = card(None, "Outline message boxes while setting up", "On: while you set up a connection, the message box CPR found in each app gets a gold outline (dashed while you choose between several) until you start a run. The outline is CPR's own see-through mark: it never clicks or focuses the app.",
                                 lambda b: Toggle(b, "", bool(ui.get("box_outline", True)), self.outline_changed, "Outline message boxes while setting up"), dirty=False)
        self.t_ontop, _ = card(None, "Keep the run bar on top", "Off: while CPR works, its window and the run bar stay behind your other apps and come forward only when CPR needs you. Window opacity is available below.",
                               lambda b: Toggle(b, "", bool(ui.get("run_bar_on_top", False)), self.ontop_changed, "Keep the run bar on top"), dirty=False)
        def opacity_controls(b):
            f = tk.Frame(b, bg=C["bg"])
            self.s_opacity = Slider(f, theme.OPACITY_MIN, theme.OPACITY_MAX, self.opacity, self.opacity_changed, "Window opacity", width=64)
            self.s_opacity.pack(side="top", anchor="e")
            theme.tip(self.s_opacity, "Window and run bar opacity (30-100%). Prompts that need you stay fully opaque.")
            self.b_reset_opacity = Button(f, "Reset to 100%", lambda: self.s_opacity.set(100, notify=True),
                                          name="Reset window opacity to 100%")
            self.b_reset_opacity.pack(side="top", anchor="e", pady=(px(4), 0))
            return f

        card(None, "Window opacity", "Text may be harder to read below 70%. Prompts that need your input remain fully opaque.",
             opacity_controls, dirty=False)
        cur = {1.0: 0, 1.15: 1, 1.3: 2, 1.5: 3}.get(round(float(c_.get("ui", {}).get("text_scale", 1.0)), 2), 0)
        self.cb_scale, _ = card("scale", "Text size", "Takes effect the next time CPR starts.", lambda b: Combo(b, ["100%", "115%", "130%", "150%"], cur, "Text size", 8))
        section("Advanced", "advanced")
        toggle("t_pixel", "Also check the app's round send/stop button", "Only for profiles that use pixel checks.", c_["pixel_check"])
        toggle("t_click", "Click the Copy button if Copy doesn't reach the clipboard", "Uses the mouse on the Copy button the profile names (never anything else).", c_["uia"]["copy_click_fallback"])
        toggle("t_value", "Fill the message box directly if pasting can't be confirmed", "A fallback for apps that ignore paste.", c_["uia"]["paste_value_fallback"])
        tk.Frame(v, bg=C["bg"], height=px(16)).pack()
        self._dirty = False; self.check_key_fields()

    def save_names(self):
        """Settings > Names: the card names (saved with the connection) and the title bar text (saved in config.json).
        Labels only: nothing about how CPR finds the windows changes."""
        want = {r: " ".join(getattr(self, "e_name_" + r).text().split())[:40] for r in ("a", "b")}
        if any(want[r] != (self.profile[r].get("label") or "") for r in ("a", "b")):
            if self.profile["id"] == profiles.DEFAULT_ID or self.running():
                for r in ("a", "b"): getattr(self, "e_name_" + r).set_text("")
                if any(want.values()): self.flash("Pick both windows first; names are saved with a connection.", "caution")
            else:
                try:
                    p = profiles.load(self.home, self.profile["id"])
                    for r in ("a", "b"): p[r]["label"] = want[r]
                    profiles.save(self.home, p); self.profile = profiles.load(self.home, p["id"]); self.cfg["profile"] = self.profile
                    self.apply_profile(revalidate=False); self.flash("Names saved with this connection.", "success")
                except Exception as e:
                    self.flash(f"Couldn't save the names: {e}", "critical")
        t = " ".join(self.e_title.text().split())[:60]
        if clean_title(t) != self.title_base:
            self.title_base = clean_title(t)
            self.write_cfg(lambda c: (c.setdefault("ui", {}).update(title=t) if t else c.setdefault("ui", {}).pop("title", None)))
            self.set_title_status(self.banner.cur[2] if self.banner.cur else "")

    def watch(self, w):
        """Mark Settings as changed when w changes."""
        if isinstance(w, Toggle):
            old = w.command; w.command = lambda val, old=old: (old and old(val), self.mark_dirty())
        elif isinstance(w, (NumberBox, Entry)):
            w.var.trace_add("write", lambda *_: self.mark_dirty())
        elif isinstance(w, Combo):
            w.bind("<<ComboboxSelected>>", lambda e: self.mark_dirty(), add="+")

    def reset_section(self, key, title):
        if self.running(): return
        if not theme.ask(self.root, "Reset to defaults", f"Reset the {title.lower()} settings to their defaults? Nothing is saved until you press Save as defaults.", "Reset"):
            return
        for k, val in self.DEFAULTS[key].items():
            if k.startswith("t_"): getattr(self, k).set(val)
            elif k.startswith("key_"): self.key_edits[k[4:]].set_text(val)
            elif k == "scale": self.cb_scale.current(val)
            else: self.fields[k].set_value(val)
        self.mark_dirty(); self.flash(f"{title} settings reset. Save as defaults to keep them.", "text")

    def motion_changed(self, on):
        theme.STATE["reduce_motion"] = bool(on); self.write_cfg(lambda c: c.setdefault("ui", {}).update(reduce_motion=bool(on)))

    def outline_changed(self, on):
        self.box_outline = bool(on); self.write_cfg(lambda c: c.setdefault("ui", {}).update(box_outline=bool(on))); self.update_marks()

    def ontop_changed(self, on):
        self.hud.set_on_top(on); self.write_cfg(lambda c: c.setdefault("ui", {}).update(run_bar_on_top=bool(on)))

    # ---- opacity and stacking: see through CPR, keep it behind your apps while it works, forward when it needs you
    def opacity_changed(self, pct):
        self.opacity = theme.clamp_opacity(pct)
        for sl in (getattr(self, "s_opacity", None), getattr(self, "s_opacity_main", None)):
            if sl is not None and sl.get() != self.opacity: sl.set(self.opacity)
        if not self.attn: theme.set_alpha(self.root, self.opacity)
        self.hud.set_opacity(self.opacity)
        if self._op_job: self.root.after_cancel(self._op_job)
        self._op_job = self.root.after(600, self._save_opacity)

    def _save_opacity(self):
        self._op_job = None; v = self.opacity
        if not self.args.screenshot: self.write_cfg(lambda c: c.setdefault("ui", {}).update(opacity=v))

    def attention(self, on):
        """The main window needs you (a stop with a problem): fully opaque until the report is closed."""
        self.attn = bool(on); theme.set_alpha(self.root, 100 if on else self.opacity)

    def stay_behind(self):
        """A run started: CPR's window goes behind every other window (no focus change), so it never covers the
        Source or Target window. The run bar does the same unless it is set to stay on top."""
        theme.z_order(self.root, "notopmost"); theme.z_order(self.root, "bottom"); self.behind = True
        self.log.info("CPR's window moved behind the other windows while the run is active")

    def come_back(self, urgent=False):
        """The run stopped: back in front of the other windows, without taking focus (and flashing if it needs you)."""
        if getattr(self, "behind", False) or urgent:
            theme.z_order(self.root, "top")
        self.behind = False
        if urgent: theme.flash_taskbar(self.root)

    def ask_changed(self, on):
        if self.running():
            self.t_ask.set(self.ask); return
        self.ask = bool(on); self.write_cfg(lambda c: c.setdefault("run", {}).update(ask_before_paste=self.ask)); self.set_mode(self.mode)

    def wait_changed(self, on):
        if self.running():
            self.t_wait.set(self.profile.get("wait_for_me", True)); return
        try:
            p = profiles.load(self.home, self.profile["id"]); p["wait_for_me"] = bool(on); profiles.save(self.home, p)
            self.profile["wait_for_me"] = bool(on); self.cfg["profile"]["wait_for_me"] = bool(on)
            self.flash("Wait for me is " + ("on" if on else "off") + " for this profile.", "text")
        except Exception as e:
            self.flash(f"Couldn't save the profile: {e}", "critical")

    def _log_page(self, w):
        h = tk.Frame(w, bg=C["bg"]); h.pack(fill="x", padx=(px(4), px(12)), pady=(px(8), px(8)))
        lab(h, "Saved to", "caption", "muted").pack(side="left", padx=(0, px(8)))
        Button(h, "Open folder", lambda: self.open_path(os.path.join(self.home, "logs")), pad=(10, 4)).pack(side="right")
        Button(h, "Copy log for sharing", self.copy_log, tipt="Copies the log with titles and message text hidden", pad=(10, 4)).pack(side="right", padx=(0, px(8)))
        self.t_showtext = Toggle(h, "Show window titles and text", False, lambda val: self.rerender_log(), "Show window titles and text"); self.t_showtext.pack(side="right", padx=(0, px(8)))
        p = os.path.join(self.home, "logs", "relay.log"); pl = lab(h, p if len(p) < 48 else "\u2026" + p[-46:], "mono", "muted"); pl.pack(side="left", fill="x", expand=True); theme.tip(pl, p)
        box = tk.Frame(w, bg=C["line"]); box.pack(fill="both", expand=True, padx=(px(4), px(12)), pady=(0, px(4)))
        self.log_view = tk.Text(box, font=F["mono"], bg=C["bg"], fg=C["text"], bd=0, highlightthickness=0, wrap="word", padx=px(8), pady=px(6),
                                insertbackground=C["text"], selectbackground=C["accent"], selectforeground=C["onAccent"])
        sb = ttk.Scrollbar(box, orient="vertical", command=self.log_view.yview); self.log_view.configure(yscrollcommand=sb.set)
        self.log_view.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1); sb.pack(side="right", fill="y", pady=1)
        self.log_view.a11y = "Log"
        for tag, col in (("ts", "muted"), ("text", "text"), ("caution", "caution"), ("critical", "critical")): self.log_view.tag_configure(tag, foreground=C[col])
        self.log_view.configure(state="disabled")

    # ---- window, keys, help
    def bring_to_front(self):
        r = self.root
        try:
            r.deiconify(); r.lift(); r.focus_force()
        except tk.TclError: pass

    def update_keywarn(self):
        ok, err = self.stop_status
        self.keywarn_l.configure(text=f"\u26a0 The stop key {hotkeys.label(self.keys['stop'])} isn't available" + (f" ({err})" if err else "")
                                 + ". Change it in Settings \u203a Hotkeys. Until then, stop a run with the Stop button on the run bar.")
        if ok: self.keywarn.pack_forget()
        elif not self.keywarn.winfo_manager(): self.keywarn.pack(fill="x", pady=(0, px(8)), before=self.tabs) if hasattr(self, "tabs") else self.keywarn.pack(fill="x", pady=(0, px(8)))

    def update_keys_hint(self):
        k = self.keys
        parts = [f"{hotkeys.label(k['stop'])} stop"] + ([f"{hotkeys.label(k['pause'])} pause"] if k["pause"] else []) + ([f"{hotkeys.label(k['confirm'])} continue"] if k["confirm"] else [])
        self.l_keys.configure(text="While running: " + " \u00b7 ".join(parts))

    def register_idle_keys(self):
        if self.keys.get("start"):
            self.hk.register("start", self.keys["start"], self.ev_start.set)

    def check_key_fields(self):
        for k, e in self.key_edits.items():
            try:
                pk = hotkeys.parse(e.text()); txt, col = ("off" if pk is None else "\u2713 valid"), ("muted" if pk is None else "success")
                if pk is None and k == "stop": txt, col = "\u2717 the stop key can't be off", "critical"
            except ValueError as ex:
                txt, col = "\u2717 " + str(ex), "critical"
            self.key_status[k].configure(text=txt); set_colour(self.key_status[k], col)
        sk = self.key_edits["stop"].text().strip()
        if sk and hotkeys.label(sk) == hotkeys.label(self.keys["stop"]) and not self.stop_status[0]:
            self.key_status["stop"].configure(text="\u2717 not available: " + self.stop_status[1]); set_colour(self.key_status["stop"], "critical")

    def test_stop_key(self):
        if self.running(): return
        spec = self.key_edits["stop"].text().strip(); got = threading.Event()
        if not self.hk.register("_test", spec, got.set):
            self.l_testkey.configure(text="\u2717 Can't use " + hotkeys.label(spec) + ": " + self.hk.status.get("_test", {}).get("error", "?")); self.hk.unregister("_test"); return
        self.l_testkey.configure(text=f"Press {hotkeys.label(spec)} now (in any app)\u2026"); self.b_testkey.set_enabled(False); t0 = time.time()

        def poll():
            if got.is_set() or time.time() - t0 > 10:
                self.hk.unregister("_test"); self.b_testkey.set_enabled(True); ok = got.is_set()
                self.l_testkey.configure(text=f"\u2713 Received {hotkeys.label(spec)}." if ok else "\u2717 Didn't receive it within 10 seconds.")
                set_colour(self.l_testkey, "success" if ok else "critical")
                if ok and hotkeys.label(spec) == hotkeys.label(self.keys["stop"]): self.stop_status = (True, ""); self.update_keywarn()
            else:
                self.root.after(150, poll)
        poll()

    def about(self):
        st = dict(self.hk.status)
        if "stop" not in st:
            st["stop"] = dict(spec=self.keys["stop"], ok=self.stop_status[0], error="" if self.stop_status[0] else self.stop_status[1])
        AboutDialog(self.root, self.home, st).exec()

    def first_run(self):
        if self.running(): return
        d = FirstRunGuide(self.root, self.home, self.stop_status, self.cfg_path); ok = d.exec()
        self.write_cfg(lambda c: c.setdefault("ui", {}).update(first_run_done=True))
        if ok and getattr(d, "made", None):
            self.reload_profiles(d.made); self.profile_changed(); self.set_mode("dry-run")
            self.flash("Profile saved. Running a Dry-run \u2014 nothing will be sent.", "success"); self.root.after(300, self.request_start)

    def write_cfg(self, fn):
        try:
            c = json.load(open(self.cfg_path, encoding="utf-8")); fn(c)
            with open(self.cfg_path, "w", encoding="utf-8") as f: json.dump(c, f, indent=2)
            return True
        except PermissionError:
            self.flash("Couldn't save: the CPR folder is read-only. Move CPR to a folder you can write to (for example Documents).", "critical")
        except Exception as e:
            self.flash(f"Couldn't save the settings: {e}", "critical")
        return False

    # ---- connection (see connection.py): pages, choosing, discovery, direction, the one next action
    def show_page(self, i):
        if self.running() and i == 1: pass
        self.tabs.select(i)

    def return_from_page(self):
        i = self.tabs.index("current")
        if not i: return None
        self.show_page(0)
        self.root.after_idle((self.b_settings if i == 1 else self.b_more).focus_set)
        return "break"

    def page_changed(self):
        i = self.tabs.index("current")
        if i: self.b_home.pack(side="right", padx=(px(6), 0), before=self._op_box)
        else: self.b_home.pack_forget()
        self.b_settings.set_kind("selected" if i == 1 else "secondary")

    def chosen(self, role):
        """A window is set for this side (the shipped example's made-up windows don't count)."""
        return self.profile["id"] != profiles.DEFAULT_ID and bool([x for x in self.profile[role]["window"]["title_regex"] if (x or "").strip()])

    def flow(self): return "a_to_b" if self.profile["id"] == profiles.DEFAULT_ID else profiles.flow_of(self.profile)

    def conn_changed(self, why):
        """Windows or direction changed: the preview no longer counts, and the next Live run asks before each paste."""
        self.previewed = None
        try: saved_ask = bool(json.load(open(self.cfg_path, encoding="utf-8")).get("run", {}).get("ask_before_paste", False))
        except Exception: saved_ask = False
        if not self.ask or not saved_ask:   # on, and remembered, so reopening this connection still asks until you turn it off
            was = self.ask; self.ask = True; self.t_ask.set(True); self.write_cfg(lambda c: c.setdefault("run", {}).update(ask_before_paste=True))
            if not was: self.log.info("%s: Ask me before each paste turned on for the next Live run", why)
        self.reh_card.pack_forget(); self.update_state()

    def side_state(self, role):
        return connection.side_status(self.chosen(role), self.disc.get(role), self.hits.get(role), self.flow(), role)

    def update_marks(self):
        """Outline the message boxes discovery found (solid = the one CPR will use, dashed = candidates while you choose)
        from the first discovery until a run starts. Never during a run (the Preview included), never when turned off."""
        want = {}
        if self.marks_armed and not self.running() and getattr(self, "box_outline", self.file_cfg.get("ui", {}).get("box_outline", True)):
            for role in ("a", "b"):
                d = self.disc.get(role)
                for i, (rect, dashed) in enumerate(connection.box_marks(d)):
                    want[(role, i)] = (d["hwnd"], tuple(rect), tuple(d["win_rect"]), dashed)
        try: self.marks.set(want)
        except Exception as e: self.log.warning("box outline: %s", e)

    def _marks_gone(self, roles):
        self.log.info("outline removed: the window for %s closed", ", ".join(r.upper() for r in roles))

    def disp(self, role):
        """The name shown for one side: yours (Settings > Names), else "App A" / "App B"."""
        return (self.profile[role].get("label") or "").strip() or f"App {role.upper()}"

    def banner_text(self, st, sa, sb, run):
        """state -> (tone, symbol, headline, sub-line) for the status banner (and the window title)."""
        A, B, r = self.disp("a"), self.disp("b"), self.relay
        if self.countdown_left:
            return "move", "\u26a0", f"Live starts in {self.countdown_left} s", "Press Stop to cancel. Nothing has been sent."
        if st == "none":
            if sa == "none": return "neutral", "\u25cb", f"Pick {A} to start", "Open your chat windows first, then press Pick window."
            return "neutral", "\u25cb", f"Now pick {B}", f"{A} is picked."
        if st == "discovering": return "neutral", "\u25cb", "Looking at both windows\u2026", "Read-only. Nothing is touched."
        if st == "unresolved":
            return "move", "?", "Pick which window", connection.action_hint("resolve", sa, sb).replace("App A", A).replace("App B", B) or "Make the choice on the card below."
        if st == "missing":
            side = A if sa == "missing" else B
            return "bad", "\u2717", f"{side} isn't open", "Open it, keep it on screen, then press Look again."
        if st == "ready": return "ok", "\u2713", "Ready. Press Preview to try it.", "Preview only looks. Nothing is copied, pasted or sent."
        if st == "stale": return "move", "\u26a0", "Changed since the last check", "Press Look again."
        if st == "previewed": return "ok", "\u2713", "Preview worked", "Nothing was sent. Live is next, and you will confirm first."
        if st == "preview_failed":
            return "bad", "\u2717", "Preview found a problem", ("; ".join(self.previewed[2]) if self.previewed else "")[:220]
        if st == "running":
            if self.mode == "dry-run": return "neutral", "\u25cf", "Preview running", "Nothing will be sent."
            n = r.cfg["safety"]["max_rounds"] if r else 1; k = max(1, r.round if r else 1)
            return "live", "\u25cf", f"LIVE \u00b7 round {min(k, n)} of {n}", self.phase_text(r.phase if r else "idle") + (". Asking before each paste." if self.ask else ".")
        if st == "waiting_user": return "move", "\u26a0", "Waiting for you", "Look at the run bar: confirm the paste, or do the step and press Continue."
        if st == "paused": return "move", "\u26a0", "Paused", "Use your windows freely, then press Continue."
        if st == "stopping": return "move", "\u26a0", "Stopping\u2026", "Finishing the current step."
        if st == "stopped": return "neutral", "\u25a0", "Stopped", "You pressed Stop. The report below says what was and wasn't done."
        if st == "failed": return "bad", "\u2717", "Stopped: " + self.halt.title.cget("text"), "The report below says what was and wasn't done."
        return "neutral", "\u25cb", st, ""

    def set_title_status(self, head):
        self.root.title(f"{self.title_base} \u2014 {head}" if head else self.title_base)

    def update_state(self):
        if hasattr(self, "_dock_br"): self.root.after_idle(self.dock_layout)
        if hasattr(self, "marks"): self.update_marks()
        if not hasattr(self, "banner"): return
        sa, sb = self.side_state("a"), self.side_state("b")
        fp = self.conn_key()
        prev = self.previewed and self.previewed[0] == fp
        st = connection.overall(sa, sb, previewed=bool(prev), preview_ok=bool(prev and self.previewed[1]))
        r = self.relay; run = self.running()
        if run:
            st = ("stopping" if self.stopping else "waiting_user" if (r and r.awaiting) else "paused" if (r and r.paused) else "running")
        elif self.result and self.halt.shown:
            st = "stopped" if (r and (r.halt or {}).get("code") == "user_stop") else "failed"
        self.conn_state = st
        tone, glyph, head, sub = self.banner_text(st, sa, sb, run)
        if self.banner.set(tone, glyph, head, sub): self.set_title_status(head)
        picked = sa != "none" and sb != "none"
        done = [picked, picked and sa == "ready" and sb == "ready", bool(prev and self.previewed[1]), False]
        live_run = (run or bool(self.countdown_left)) and self.mode == "live"
        if live_run: steps = ["done", "done", "done", "current"]
        elif run: steps = ["done", "done", "current", "later"]
        else:
            k = next((i for i, d_ in enumerate(done) if not d_), 3)
            steps = ["done" if i < k else "next" if i == k else "later" for i in range(4)]
        self.rail.set(steps)
        flow = self.flow()
        roles = {"a_to_b": ("copies the reply FROM here", "pastes the reply HERE"), "b_to_a": ("pastes the reply HERE", "copies the reply FROM here"),
                 "two_way": ("copies and pastes (both ways)", "copies and pastes (both ways)")}[flow]
        for role, p in (("a", self.p_a), ("b", self.p_b)):
            p.set_role(roles[0 if role == "a" else 1])
            if not run:
                s_ = sa if role == "a" else sb
                n = len(self.hits.get(role) or [])
                p.set_side(s_, f"{n} windows match \u2014 pick one" if s_ == "multi" else None)
        k, words, icon, en = connection.primary(st if not run else "running", sa, sb, self.mode, self.ask, run or bool(self.countdown_left))
        self.primary_key = k
        words = words.replace("App A", self.disp("a")).replace("App B", self.disp("b"))
        if run or self.countdown_left:
            words, icon = ("Running\u2026" if run else "Starting\u2026"), "play"
        if self.b_start.text().strip() != words or self.b_start.icon != icon:
            self.b_start.set_text(words, icon=icon)
        self.b_start.enabled_by_state = en
        self.p_a.set_next(k == "pick_a" and not run); self.p_b.set_next(k == "pick_b" and not run)
        hint = connection.action_hint(k, sa, sb)
        if k == "go_live": hint = "Live opens a Safety check first. You confirm before anything is sent."
        elif k == "preview": hint = "Live unlocks after a Preview that works."
        if hint and not run:
            if self.l_next_hint.cget("text") != hint: self.l_next_hint.configure(text=hint)
            if not self.l_next_hint.winfo_manager():
                self.l_next_hint.pack(fill="x", pady=(px(6), 0), before=self._dock_status)
        else:
            self.l_next_hint.pack_forget()
        A, B = self.disp("a"), self.disp("b")
        self.b_direction.set(flow)
        dw = {"a_to_b": f"{A} copies \u2192 {B} pastes", "b_to_a": f"{B} copies \u2192 {A} pastes", "two_way": "both ways"}[flow]
        if self.l_dirwords.cget("text") != dw: self.l_dirwords.configure(text=dw)
        if picked:
            if flow == "two_way": sentence = f"CPR will pass each finished reply back and forth between {A} and {B}."
            else:
                src, dst = (B, A) if flow == "b_to_a" else (A, B)
                sentence = f"CPR will copy each finished reply from {src} and paste it into {dst}."
            sentence += " It checks with you before each paste." if self.ask else " It pastes and presses Enter by itself."
            if self.l_flow.cget("text") != sentence: self.l_flow.configure(text=sentence)
            if not self.l_flow.winfo_manager(): self.l_flow.pack(fill="x", padx=(px(4), px(12)), pady=(0, px(8)), before=self.b_options)
            if not self.chips.winfo_manager(): self.chips.pack(fill="x", padx=(px(4), px(12)), pady=(0, px(4)), before=self.b_options)
            self.coach.pack_forget()
        else:
            self.l_flow.pack_forget(); self.chips.pack_forget()
            if not self.coach.winfo_manager(): self.coach.pack(fill="x", padx=(px(8), px(12)), pady=(px(2), px(10)), before=self.b_options)
        n = int(self.s_rounds.value()) if hasattr(self, "s_rounds") else 1
        self.c_ask.set("Ask before each paste: " + ("ON" if self.ask else "OFF"), warn=not self.ask)
        self.c_rounds.set(f"Stops after {n} round" + ("" if n == 1 else "s"))
        kl = hotkeys.label(self.keys["stop"])
        self.c_key.set(f"Stop key {kl} ready" if self.stop_status[0] else f"Stop key {kl} not available. Use the Stop button.", warn=not self.stop_status[0])
        self.c_local.set("Local only, stays on this PC")
        tag_text = self.tag.cget("text")
        if tag_text and tag_text.startswith("\u26a0"):
            if not self.tag.winfo_manager(): self.tag.pack(fill="x", padx=(px(4), px(12)), pady=(0, px(6)), before=self.panels)
        else: self.tag.pack_forget()
        self.refresh_buttons()

    def conn_key(self):
        """What a preview is valid for: the connection's where-text-goes settings and the windows found for it."""
        return (profiles.fingerprint(self.profile), tuple((self.hits.get(r) or [{}])[0].get("hwnd") for r in ("a", "b")))

    def primary_action(self):
        k = getattr(self, "primary_key", "preview")
        if self.running() or self.countdown_left: return
        if k == "pick_a": return self.pick_any("a")
        if k == "pick_b": return self.pick_any("b")
        if k == "recheck": return self.revalidate()
        if k in ("wait", "resolve", "running"): return
        if k == "preview":
            self.set_mode("dry-run"); self.preview_once = True; return self.request_start()
        if k == "go_live":
            self.set_mode("live"); return self.request_start()

    def pick_any(self, role):
        if picker.available(): self.pick_mouse(role)
        else: self.pick_list(role)

    def recheck(self, role):
        if self.running(): return
        self.revalidate(roles=(role,))

    def revalidate(self, roles=("a", "b")):
        """Look for each side's window again (read-only); exactly one match -> read it; none -> not open; several -> ask which."""
        for role in roles:
            if not self.chosen(role):
                self.hits[role] = None; self.disc[role] = None; continue
            spec = self.profile[role]["window"]; gen = self.pend.start(role, "find")
            self.disc[role] = "discovering"

            def work(spec=spec):
                return detect.find_windows(spec) if sys.platform == "win32" else []

            def done(hits, err, role=role, gen=gen):
                if not self.pend.current(role, gen, "find"): return
                self.hits[role] = hits or []; panel = self.p_a if role == "a" else self.p_b
                if err:
                    self.disc[role] = dict(error=err); self.update_state(); return
                if len(self.hits[role]) == 1:
                    h = self.hits[role][0]; panel.set_title(h["title"])
                    self.discover(role, h, same_app=True)
                else:
                    self.disc[role] = None
                    if len(self.hits[role]) > 1:
                        panel.show_choice(f"{len(self.hits[role])} open windows match {self.profile[role]['name']}. Which one should CPR use?",
                                          [(f"\u201c{x['title'][:60]}\u201d", x) for x in self.hits[role][:8]],
                                          lambda x, role=role: self.window_chosen(role, x, "list"))
                    else:
                        panel.show_choice("", [], None); panel.show_notes([("cross", "Not open \u2014 open it, then recheck, or select another window")])
                self.update_state(); self.show_match(role)
            run_bg(self.root, work, done)
        self.update_state()

    def discover(self, role, hit, same_app=False):
        """Read the chosen window (read-only) in the background; the result is used only if it is still the chosen window."""
        hwnd = hit.get("hwnd"); gen = self.pend.start(role, hwnd); self.disc[role] = "discovering"
        panel = self.p_a if role == "a" else self.p_b; panel.show_choice("", [], None); panel.show_notes([("idle", "Reading this window\u2026 nothing is clicked")])
        old = dict(self.profile[role]); t0 = time.time()
        self.update_state()
        if sys.platform != "win32" or not hwnd:
            self.disc[role] = dict(error="Reading windows isn't available on this PC"); self.update_state(); return

        def done(d, err):
            if not self.pend.current(role, gen, hwnd):
                self.log.info("discovery result for an earlier window choice was dropped (%s)", role.upper()); return
            if d is None:
                self.disc[role] = dict(error=err); panel.show_notes([("warn", f"Couldn't read this window: {err}")]); self.update_state(); return
            d["secs"] = round(time.time() - t0, 2); self.disc[role] = d; self.marks_armed = True
            self.log.info("discovery for %s took %.2f s (%d parts read)", role.upper(), d["secs"], d.get("n_items", 0))
            if not same_app:
                self.save_ep(role, d["ep"])
            panel.show_notes(d["notes"]); self.show_choice(role)
            self.update_state()
        reads = "read" in connection.needs(role, self.flow())
        run_bg(self.root, lambda: connection.discover(hwnd, old, same_app, reads=reads), done)

    def toggle_reh(self):
        self.set_reh_open(not self.reh_open)

    def set_reh_open(self, on):
        """Fold the full preview report out or in (mouse or keyboard: the button takes Enter / Space)."""
        self.reh_open = bool(on); b = self.b_reh
        b.icon = "collapse" if on else "expand"; b.a11y = "Preview details (" + ("expanded" if on else "collapsed") + ")"; b.paint()
        if on: self.reh_body.pack(fill="x", pady=(px(6), 0))
        else: self.reh_body.pack_forget()

    def show_choice(self, role):
        d = self.disc.get(role); panel = self.p_a if role == "a" else self.p_b
        ch = d.get("choice") if isinstance(d, dict) else None
        if not ch or "send" not in connection.needs(role, self.flow()):
            return panel.show_choice("", [], None)
        adv = [("Find parts\u2026 (advanced)", lambda: self.find_parts(role), "Look at every part of the window and choose by hand")]
        if ch["kind"] == "composer":
            panel.show_choice(f"We found {len(ch['options'])} possible chat boxes. Pick the one CPR should use.",
                              [(f"\u201c{n[:40]}\u201d" if n else "(unnamed box)", n) for n in ch["options"]],
                              lambda n: self.choose_box(role, n), adv)
        else:
            panel.show_choice(f"This window has {ch['count']} chat boxes that look the same. CPR can only use the last (bottom) one.",
                              [("Use the bottom chat box", "")], lambda n: self.choose_box(role, n, keep=True), adv)

    def choose_box(self, role, name, keep=False):
        d = self.disc.get(role)
        if not isinstance(d, dict): return
        ep = d.get("ep") or {"composer": dict(self.profile[role]["composer"])}; d["ep"] = ep
        if not keep: ep["composer"]["edit_name"] = name
        d["choice"] = None; d["has_box"] = True; self.save_ep(role, ep)
        self.log.info("message box for %s chosen by you", role.upper())
        (self.p_a if role == "a" else self.p_b).show_choice("", [], None); self.conn_changed("message box chosen")

    def find_parts(self, role):
        hs = self.hits.get(role) or []
        if not hs: return self.flash("Select the window first.", "caution")
        d = ProbeDialog(self.root, hs[0]["hwnd"], hs[0]["title"], self.profile[role],
                        chosen=lambda what, e: what == "composer" and self.choose_box(role, e.get("name", "")))
        d.exec()

    def save_ep(self, role, ep):
        try:
            p = profiles.load(self.home, self.profile["id"])
            for k in ("composer", "copy", "busy"):
                if k in ep: p[role][k] = profiles.merge(profiles.EP_DEFAULTS[k], ep[k])
            p[role]["pixel"] = dict(profiles.EP_DEFAULTS["pixel"]); p[role]["discovered"] = True; p.pop("tested_info", None)
            profiles.save(self.home, p); self.profile = profiles.load(self.home, self.profile["id"]); self.cfg["profile"] = self.profile
        except Exception as e:
            self.flash(f"Couldn't save what was found: {e}", "critical")

    def set_flow(self, flow):
        if self.running() or self.countdown_left or (flow == self.flow() and self.profile["id"] != profiles.DEFAULT_ID): return
        try:
            pid = self.ensure_own_profile()
            p = profiles.load(self.home, pid); profiles.set_flow(p, flow)
            for r in ("a", "b"):          # settings CPR found itself follow the direction; hand-made ones are left alone
                if p[r].get("discovered"): p[r]["busy"] = profiles.merge(p[r]["busy"], connection.busy_for("read" in connection.needs(r, flow)))
            profiles.save(self.home, p)
            self.reload_profiles(pid); self.profile_changed(revalidate=False)
            self.log.info("direction set: %s", connection.FLOW_TEXT[flow]); self.conn_changed("direction changed")
            for r in ("a", "b"): self.show_choice(r)
            self.update_state()
        except Exception as e:
            self.flash(f"Couldn't change the direction: {e}", "critical")

    def ensure_own_profile(self):
        """Choosing windows on the shipped example makes your own connection (the example stays as it ships)."""
        pid = self.profile["id"]
        if pid == profiles.DEFAULT_ID:
            if not os.path.exists(profiles.path_for(self.home, profiles.LOCAL_ID)):
                profiles.save(self.home, profiles.normalize({"id": profiles.LOCAL_ID, "name": "My connection", "direction": "one_way",
                                                             "description": "", "a": {"name": "App A"}, "b": {"name": "App B"}}))
            pid = profiles.LOCAL_ID
        return pid

    def open_saved(self):
        if self.running() or self.countdown_left: return
        d = ConnectionsDialog(self.root, self.home, self.profile["id"], self)
        if d.exec() and d.pick:
            self.reload_profiles(d.pick); self.profile_changed()
            self.flash("Connection opened. CPR is checking its windows (read-only); nothing starts by itself.", "text")

    def save_connection(self):
        if self.running(): return
        if self.profile["id"] == profiles.DEFAULT_ID or not (self.chosen("a") and self.chosen("b")):
            return self.flash("Select both windows first; then you can save the connection.", "caution")
        sug = connection.suggest_name(self.profile["a"]["name"], self.profile["b"]["name"], self.flow())
        cur = self.profile["name"]
        name = theme.ask_text(self.root, "Save connection", "Name this connection (saving never authorizes Live; every Live run still asks for your OK):",
                              cur if cur not in ("My connection", "New connection", "My relay") else sug)
        if not name or not name.strip(): return
        try:
            p = profiles.load(self.home, self.profile["id"]); p["name"] = name.strip(); p.pop("draft", None); profiles.save(self.home, p)
            self.reload_profiles(p["id"]); self.profile = profiles.load(self.home, p["id"]); self.cfg["profile"] = self.profile; self.apply_profile(revalidate=False)
            self.flash(f"Saved as \u201c{name.strip()}\u201d.", "success")
        except Exception as e:
            self.flash(f"Couldn't save: {e}", "critical")

    # ---- choosing windows (mouse picker or list)
    def pick_mouse(self, role):
        if self.running() or self.countdown_left: return
        if not picker.available():
            self.flash("Picking with the mouse isn't available on this PC. Use Choose from a list.", "caution"); return
        self.flash("Click the window to use (Esc cancels).", "text")
        own = os.getpid()
        picker.pick(self.root, [self.root, self.hud], lambda hit: self.window_chosen(role, hit, "mouse"),
                    hit_test=lambda x, y: detect.window_at(x, y, own_pid=own))

    def pick_list(self, role):
        if self.running() or self.countdown_left: return
        d = WindowPicker(self.root, f"Choose the {'source' if role == 'a' else 'target'} window ({self.profile[role]['name']})")
        if d.exec() and d.choice: self.window_chosen(role, d.choice, "list")

    def window_chosen(self, role, hit, how):
        """Save the exact window (title + program) for this side of the profile, then show how many windows match."""
        if not hit:
            self.flash("No window chosen. Nothing changed.", "muted"); return
        other = "b" if role == "a" else "a"
        ow = self.profile[other]["window"]
        if ow.get("title_regex") and any(h["hwnd"] == hit.get("hwnd") for h in (detect.find_windows(ow) if sys.platform == "win32" else [])):
            self.flash(f"That window is already the {'target' if other == 'b' else 'source'}. Choose a different one.", "critical"); return
        if any(h.get("hwnd") == hit.get("hwnd") for h in (self.hits.get(other) or [])):
            self.flash(f"That window is already App {other.upper()}. Choose a different one.", "critical"); return
        spec = picker.spec_for(hit)
        try:
            pid = self.ensure_own_profile()
            p = profiles.load(self.home, pid); old_exe = (p[role]["window"].get("require_exe_contains") or "").lower()
            same_app = bool(old_exe) and old_exe == (spec.get("require_exe_contains") or "").lower() and self.chosen(role) and pid == self.profile["id"]
            p[role]["window"].update(spec); p.pop("tested_info", None)
            if not same_app:
                p[role]["name"] = connection.app_name(hit.get("exe"), f"App {role.upper()}"); p[role]["subtitle"] = (hit.get("title") or "")[:50]
            profiles.save(self.home, p)
            self.log.info("window chosen with the %s for App %s", how, role.upper())
            self.reload_profiles(pid); self.profile_changed(revalidate=False)
        except Exception as e:
            self.flash(f"Couldn't save the window choice: {e}", "critical"); return
        self.hits[role] = [dict(hit)]
        panel = self.p_a if role == "a" else self.p_b; panel.set_title(hit.get("title") or "")
        self.conn_changed("window changed"); self.discover(role, hit, same_app=same_app)
        if self.chosen("a") and self.chosen("b"): self.revalidate(roles=(other,)) if not self.hits.get(other) else None
        self.show_match(role)
        txt, col = picker.match_text(spec, detect.find_windows(spec) if sys.platform == "win32" else [hit])
        self.flash(f"App {role.upper()}: {self.profile[role]['name']}. {txt}", "success" if col == "success" else col)
        try: picker.Outline(self.root).show_rect(hit.get("rect"), 1200) if theme.motion_on() else None
        except Exception: pass

    def show_match(self, role):
        spec = self.profile[role]["window"]; panel = self.p_a if role == "a" else self.p_b
        if sys.platform != "win32":
            return panel.set_match("", "muted")

        def work():
            return detect.find_windows(spec) if spec.get("title_regex") else []
        run_bg(self.root, work, lambda hits, err: panel.set_match(*picker.match_text(spec, hits or [])) if not err else panel.set_match("\u2717 " + err, "critical"))

    # ---- profiles
    def reload_profiles(self, select):
        ids, names = [], []
        for n in profiles.list_profiles(self.home):
            try: names.append(profiles.load(self.home, n)["name"])
            except Exception: names.append(n + " (can't be read)")
            ids.append(n)
        self.cb_profile.configure(values=names); self.cb_profile.ids = ids
        if ids: self.cb_profile.current(ids.index(select) if select in ids else 0)

    def profile_changed(self, revalidate=True):
        if self.running():
            self.reload_profiles(self.profile["id"]); return
        i = self.cb_profile.current(); pid = self.cb_profile.ids[i] if 0 <= i < len(self.cb_profile.ids) else profiles.DEFAULT_ID
        try:
            self.cfg = R.load_cfg(self.cfg_path, profile=pid, home=self.home, strict=False); self.profile = profiles.unswapped(self.cfg["profile"])
            if revalidate:
                self.pend.cancel("a"); self.pend.cancel("b"); self.disc, self.hits, self.previewed = {"a": None, "b": None}, {"a": None, "b": None}, None
            self.apply_profile(revalidate=revalidate)
            self.log.info("profile selected: %s", self.profile["name"]); self.halt.hide(); self.reh_card.pack_forget()
            self.write_cfg(lambda c: c.setdefault("ui", {}).update(last_profile=pid))
        except Exception as e:
            self.flash(f"This profile can't be read ({e}). Use Manage \u203a Restore the example profile, or fix the file in the profiles folder.", "critical")
            self.reload_profiles(self.profile["id"])

    def apply_profile(self, revalidate=True):
        p = self.profile; flow = self.flow(); two = flow == "two_way"; a, b = p["a"], p["b"]
        own = p["id"] != profiles.DEFAULT_ID
        for r, pn in (("a", self.p_a), ("b", self.p_b)):
            ch = self.chosen(r)
            pn.set_names(p[r]["name"] if own and ch else "", (p[r].get("subtitle") or "") if ch else "", self.disp(r) if own else "")
            if not ch:
                pn.set_title(""); pn.show_notes([]); pn.show_choice("", [], None)
            pn.set_chosen(ch)
        if hasattr(self, "e_name_a"):
            for r in ("a", "b"): getattr(self, "e_name_" + r).set_text(p[r].get("label", "") if own else "")
        self.l_conn.configure(text=p["name"] if own else "New connection")
        desc = p.get("description") or ""
        self.l_desc.configure(text=desc)
        if desc:
            if not self.l_desc.winfo_manager(): self.l_desc.pack(fill="x", padx=(px(4), px(12)), before=self.run_hdr)
        else: self.l_desc.pack_forget()
        errs = profiles.validate(p) if own else []; tested = profiles.is_tested(p)
        errs = [e for e in errs if "no window chosen yet" not in e]
        self.tag.configure(text=("\u26a0 Needs attention: " + "; ".join(errs)) if errs else (profiles.tested_text(p) if own and self.chosen("a") and self.chosen("b") else ""))
        set_colour(self.tag, "critical" if errs else "success" if tested else "muted")
        src, dst = (b, a) if flow == "b_to_a" else (a, b)
        self.steps.set_names([f"{a['name']} finishes", f"Copy to {b['name']}", f"{b['name']} works", f"Copy back to {a['name']}"] if two
                             else [f"{src['name']} ready", f"Copy to {dst['name']}", f"{dst['name']} received"])
        self.seg_start.show_key("b", two)
        for w in (self.seg_start, self.l_startlab):
            (w.pack(side="left", padx=(px(16), px(8)) if w is self.l_startlab else 0) if two else w.pack_forget())
        if not two: self.start_role = "a"
        self.e_regex.set_text(p["a_to_b"]["must_match"]); self.e_regex_ba.set_text(p["b_to_a"]["must_match"])
        self.e_regex_ba.state(["!disabled"] if two else ["disabled"])
        self.t_wait.set(p.get("wait_for_me", True))
        self._dirty = False; self.show_dirty()
        self.set_start(self.start_role); self.set_mode(self.mode); self.update_guards()
        if revalidate: self.revalidate()
        self.update_state()

    def update_guards(self):
        two = self.profile["direction"] == "two_way"
        ab, ba = self.e_regex.text() or "any text", self.e_regex_ba.text() or "any text"
        try: mc = int(self.fields["max_chars"].value())
        except Exception: mc = self.cfg["safety"]["max_chars"]
        self.l_guards.configure(text=f"Checks: A\u2192B must match \u201c{ab}\u201d" + (f" \u00b7 B\u2192A must match \u201c{ba}\u201d" if two else "")
                                + f" \u00b7 at most {mc:,} characters \u00b7 never the same text twice"
                                + (" \u00b7 secrets check on" if self.t_sensitive.get() else " \u00b7 secrets check off") + "  (change in Settings)")

    def _editor(self, p, is_new, test=False):
        d = ProfileEditor(self.root, self.home, p, is_new, self.cfg_path, saved=self.profile_saved)
        if test: self.root.after(200, d.test)
        d.exec()

    def new_profile(self):
        """A new, empty connection: select its two windows on the home screen (the profile editor stays under Edit)."""
        if self.running() or self.countdown_left: return
        pid = profiles.unique_id(self.home, "connection")
        profiles.save(self.home, profiles.normalize({"id": pid, "name": "New connection", "direction": "one_way", "description": "", "draft": True,
                                                     "a": {"name": "App A"}, "b": {"name": "App B"}}))
        self.reload_profiles(pid); self.profile_changed(); self.conn_changed("new connection")
        self.flash("New connection: select App A, then App B.", "text")

    def edit_profile(self):
        self._editor(self.profile, False)

    def profile_saved(self, pid):
        self.reload_profiles(pid); self.profile_changed(); self.flash(f"Profile '{pid}' saved.", "success"); self.log.info("profile saved: %s", pid)

    def dup_profile(self):
        name = theme.ask_text(self.root, "Duplicate profile", "Name for the copy:", self.profile["name"] + " (copy)")
        if name and name.strip(): self.profile_saved(profiles.duplicate(self.home, self.profile["id"], name.strip()))

    def rename_profile(self):
        name = theme.ask_text(self.root, "Rename profile", "New name:", self.profile["name"])
        if name and name.strip():
            p = profiles.load(self.home, self.profile["id"]); p["name"] = name.strip(); profiles.save(self.home, p); self.profile_saved(p["id"])

    def delete_profile(self):
        pid = self.profile["id"]
        if pid == profiles.DEFAULT_ID:
            self.flash("The example profile can't be deleted.", "caution"); return
        extra = " Shortcuts that start CPR with this profile will stop working." if pid == profiles.LOCAL_ID else ""
        if not theme.ask(self.root, "Delete profile", f"Delete \u201c{self.profile['name']}\u201d? It is moved to profiles\\.deleted and can be restored from there.{extra}", "Delete", danger=True):
            return
        profiles.delete(self.home, pid); self.reload_profiles(profiles.preferred_id(self.home)); self.profile_changed()
        self.flash("Profile deleted (kept in profiles\\.deleted).", "text")

    def import_profile(self):
        path = filedialog.askopenfilename(parent=self.root, title="Import a profile", initialdir=self.home, filetypes=[("Profiles", "*.json")])
        if not path: return
        try:
            p = profiles.normalize(json.load(open(path, encoding="utf-8"))); p.pop("tested_info", None)
            p["id"] = profiles.unique_id(self.home, profiles.slug(p.get("name") or os.path.splitext(os.path.basename(path))[0]))
            profiles.save(self.home, p); self.profile_saved(p["id"])
        except Exception as e:
            self.flash(f"Couldn't import that file: {e}", "critical")

    def save_preview_report(self):
        """Save the Preview report as a .txt file: the words on screen only (hidden text stays hidden)."""
        text, prev = getattr(self, "_reh_report", ""), getattr(self, "previewed", None)
        if not text or not prev or prev[0] != self.conn_key():     # never save a report from before the windows changed
            self.flash("Run a Preview first, then save its report.", "text"); return
        logs = os.path.join(self.home, "logs")
        path = filedialog.asksaveasfilename(parent=self.root, title="Save the preview report", initialdir=logs if os.path.isdir(logs) else self.home,
                                            initialfile="cpr-preview-" + time.strftime("%Y%m%d-%H%M") + ".txt", defaultextension=".txt",
                                            filetypes=[("Text file", "*.txt")])
        if not path: return
        try:
            with open(path, "w", encoding="utf-8", newline="\r\n") as f: f.write(text)
            self.flash("Preview report saved.", "success")
        except OSError as e: self.flash(f"Couldn't save the report: {e}", "critical")

    def export_profile(self):
        path = filedialog.asksaveasfilename(parent=self.root, title="Export the profile", initialdir=os.path.expanduser("~"),
                                            initialfile=self.profile["id"] + ".json", defaultextension=".json", filetypes=[("Profiles", "*.json")])
        if path:
            try: shutil.copyfile(profiles.path_for(self.home, self.profile["id"]), path); self.flash("Profile exported.", "success")
            except Exception as e: self.flash(f"Couldn't export: {e}", "critical")

    def restore_example(self):
        profiles.save(self.home, profiles.DEFAULT_PROFILE); self.profile_saved(profiles.DEFAULT_ID)

    def open_path(self, p):
        try:
            os.makedirs(p if os.path.splitext(p)[1] == "" else os.path.dirname(p), exist_ok=True); os.startfile(p)
        except Exception as e: self.log.warning("could not open %s: %s", p, e)

    # ---- modes
    def set_mode(self, m):
        if self.running() or self.countdown_left: m = self.mode
        if m == "step": m, self.ask = "live", True
        self.mode = m; self.seg_mode.set(m)
        key = "ask" if (m == "live" and self.ask) else m
        self.badge.set_mode(key)
        self.l_modehint.configure(text={"dry-run": "Dry-run: a safe preview. Nothing is clicked, copied, pasted or typed. Shows the text it would send.",
                                        "live": "Live: copies and pastes by itself until the round limit or Stop. CPR shows a Safety check first.",
                                        "ask": "Live with Ask me before each paste: real actions, but you confirm every paste and every Enter on the run bar."}[key])
        self.update_state(); self.refresh_buttons()

    def set_start(self, k):
        if self.running(): k = self.start_role
        self.start_role = k; self.seg_start.set(k)
        a, b = self.nA(), self.nB()
        if profiles.flow_of(self.profile) == "b_to_a": a, b = b, a
        self.l_starthint.configure(text=f"First: wait for {a} to finish, then send its text to {b}." if k == "a"
                                   else f"First: wait for {b} to finish, then send its text back to {a}.")

    def running(self):  # a run counts until the GUI has processed its result (no gap between thread end and on_done)
        return self.thread is not None and (self.thread.is_alive() or not self.done_q.empty())

    def refresh_buttons(self):
        if not hasattr(self, "b_open_last"): return
        run = self.running(); r = self.relay; cd = bool(self.countdown_left); busy = run or cd
        prompt = r.awaiting if r and run else None  # the worker can clear this between UI reads
        action = prompt.get("action") if prompt else None
        aw = bool(prompt)
        paused = bool(r and r.paused and run)
        self.b_start.set_enabled(not busy and getattr(self.b_start, "enabled_by_state", True)); self.b_stop.set_enabled(busy)
        if self.b_stop.kind != ("danger" if busy else "secondary"): self.b_stop.set_kind("danger" if busy else "secondary")   # red is for Stop only
        if self.b_start.kind != ("primary" if not busy else "secondary"): self.b_start.set_kind("primary" if not busy else "secondary")
        self.b_pause.set_enabled(run and not aw and not paused and self.mode != "dry-run")
        can_go = aw or paused
        self.b_confirm.set_enabled(can_go)
        cont = action == "handoff" or paused or not aw
        label = "Continue" if cont else {"paste": "Confirm paste", "send": "Confirm send"}.get(action, "Confirm")
        icon = "play" if cont else "check"
        if self.b_confirm.icon != icon or self.b_confirm.text().strip() != label:
            self.b_confirm.set_text("&" + label, icon=icon)
        self.b_confirm.set_kind("primary" if can_go else "secondary")
        for w in (self.b_new, self.b_edit, self.b_manage, self.b_testkey, self.p_a, self.p_b, self.seg_mode, self.seg_start, self.t_ask, self.t_wait,
                  self.b_saved, self.b_save_conn, self.b_direction, self.c_ask, self.c_rounds, self.c_key):
            w.set_enabled(not busy)
        for w in (self.s_rounds, self.cb_profile):
            w.state(["disabled"] if busy else ["!disabled"])
        if not busy: self.cb_profile.state(["readonly"])
        self.b_open_last.set_enabled(bool(r and r.last_saved))
        self.dock_layout()

    # ---- settings
    def mark_dirty(self, *_):
        if not hasattr(self, "l_dirty"): return
        self._dirty = True; self.show_dirty(); self.update_guards()

    def show_dirty(self):
        if not hasattr(self, "l_dirty"): return
        try: self.tabs.tab(1, text="Settings \u25cf" if self._dirty else "Settings")
        except tk.TclError: pass
        self.l_dirty.configure(text="\u26a0 Unsaved changes \u2014 they apply to the next Start. Save as defaults to keep them." if self._dirty else "")
        self.b_revert.set_enabled(self._dirty)

    def apply_settings(self, cfg):
        """Settings tab values -> a loaded cfg (used by Start and by Save as defaults)."""
        f = self.fields
        cfg["poll_interval_s"] = float(f["poll"].value()); w = cfg.setdefault("waits", {})
        w["a_timeout_s"] = int(f["a_to"].value() * 60); w["b_timeout_s"] = int(f["b_to"].value() * 60)
        w["busy_start_timeout_s"] = int(f["busy_to"].value()); w["stable_polls"] = int(f["stable"].value())
        s = cfg.setdefault("safety", {}); s["max_chars"] = int(f["max_chars"].value()); s["autostart_countdown_s"] = int(f["countdown"].value())
        s["sensitive_guard"] = self.t_sensitive.get(); s["pause_on_user_activity"] = self.t_user.get()
        cfg.setdefault("privacy", {}).update(save_full_text=self.t_save_text.get(), log_text_preview=self.t_log_text.get(),
                                             restore_clipboard=self.t_restore.get(), hide_from_clipboard_history=self.t_history.get(),
                                             keep_days=int(f["keep_days"].value()))
        cfg["pixel_check"] = self.t_pixel.get(); u = cfg.setdefault("uia", {})
        u["copy_click_fallback"] = self.t_click.get(); u["paste_value_fallback"] = self.t_value.get()
        hk = cfg.setdefault("hotkeys", {})
        for k, e in self.key_edits.items():
            try:
                hotkeys.parse(e.text()); hk[k] = e.text().strip()
            except ValueError:
                pass
        hk.pop("start_pause", None)
        if not hk.get("stop"): hk["stop"] = "F9"
        cfg.setdefault("ui", {})["text_scale"] = [1.0, 1.15, 1.3, 1.5][max(0, self.cb_scale.current())]
        cfg.setdefault("run", {})["ask_before_paste"] = bool(self.ask)
        return cfg

    def profile_guards(self, p):
        p = dict(p); p["a_to_b"] = {"must_match": self.e_regex.text()}; p["b_to_a"] = {"must_match": self.e_regex_ba.text()}
        p["wait_for_me"] = self.t_wait.get(); return p

    def save_settings(self):
        for e in (self.e_regex, self.e_regex_ba):
            try: re.compile(e.text())
            except re.error as ex:
                self.flash(f"That check pattern has an error ({ex}). Nothing was saved.", "critical"); return
        try:
            for k in ("poll", "a_to", "b_to", "busy_to", "stable", "max_chars", "countdown", "keep_days"): self.fields[k].value()
        except Exception:
            self.flash("A number in Settings isn't valid. Nothing was saved.", "critical"); return
        if not self.write_cfg(self.apply_settings):
            return
        try:
            p = json.load(open(profiles.path_for(self.home, self.profile["id"]), encoding="utf-8"))
            if (p.get("a_to_b", {}).get("must_match", ""), p.get("b_to_a", {}).get("must_match", "")) != (self.e_regex.text(), self.e_regex_ba.text()):
                profiles.save(self.home, self.profile_guards(p))
            self.profile = profiles.load(self.home, self.profile["id"]); self.cfg["profile"] = self.profile
        except PermissionError:
            self.flash("Couldn't save the profile: the folder is read-only.", "critical"); return
        except Exception as e:
            self.flash(f"Couldn't save the profile checks: {e}", "critical"); return
        self.keys = hotkeys.keys_from_cfg(json.load(open(self.cfg_path, encoding="utf-8")))
        self.hk.unregister("start"); self.register_idle_keys(); self.stop_status = self.hk.probe(self.keys["stop"]); self.update_keywarn(); self.update_keys_hint()
        self._dirty = False; self.show_dirty(); self.check_key_fields(); self.log.info("Settings saved to %s", self.cfg_path); self.flash("Settings saved.", "success")

    def revert_settings(self):
        if self.running(): return
        if theme.ask(self.root, "Revert settings", "Discard your unsaved changes?", "Discard"):
            self.cfg = R.load_cfg(self.cfg_path, profile=self.profile["id"], home=self.home, strict=False)
            for w in self.settings_scroll.inner.winfo_children(): w.destroy()
            self._settings_page(self.settings_scroll.inner); self.apply_profile(); self.show_dirty(); self.flash("Settings reverted.", "caution")

    def clear_rounds(self):
        d = os.path.join(self.home, "logs", "rounds")
        n = len(os.listdir(d)) if os.path.isdir(d) else 0
        if not n:
            self.flash("There are no saved texts.", "text"); return
        if theme.ask(self.root, "Delete saved texts", f"Delete {n} saved text file(s) in logs\\rounds? This can't be undone.", "Delete", danger=True):
            for f in os.listdir(d):
                try: os.remove(os.path.join(d, f))
                except OSError: pass
            self.flash("Saved texts deleted.", "success")

    def flash(self, text, colour):
        """Status line: a symbol + words + colour (the symbol carries the meaning, colour only repeats it)."""
        self.l_status.configure(text=text); set_colour(self.l_status, colour)
        theme.set_icon(self.ic_status, STATUS_ICON.get(colour, "idle"), colour)

    # ---- run control
    def build_run_cfg(self):
        cfg = R.load_cfg(self.cfg_path, int(self.s_rounds.value()), profile=self.profile_guards(self.profile), home=self.home)
        cfg = self.apply_settings(cfg); cfg["safety"]["max_rounds"] = int(self.s_rounds.value())
        return cfg

    def request_start(self):
        """Start button / Ctrl+Enter / start hotkey / --autostart. Live goes through the Safety check first."""
        if self.running() or self.countdown_left: return
        try:
            cfg = self.build_run_cfg()
        except Exception as e:
            self.flash(f"The profile needs attention before it can run: {e}", "critical"); self.tabs.select(0); return
        self.keys = hotkeys.keys_from_cfg(cfg); pins = {}
        if self.mode == "live":
            self.stop_status = self.hk.probe(self.keys["stop"]); self.update_keywarn()
            d = TargetCheck(self.root, self.cfg_path, self.home, cfg["profile"], self.mode, cfg["safety"]["max_rounds"], self.stop_status, cfg, ask=self.ask)
            if not d.exec():
                self.flash("Not started. Nothing was sent.", "muted"); return
            pins = d.pins
            if self.args.autostart and not self.ask and cfg["safety"].get("autostart_countdown_s", 5) > 0:
                return self.start_countdown(cfg, pins)
        self.begin(cfg, pins)

    def start_countdown(self, cfg, pins):
        self._pending = (cfg, pins); self.countdown_left = int(cfg["safety"].get("autostart_countdown_s", 5))
        self.ev_stop.clear(); R.start_hotkeys(self.hk, cfg, self.ev_toggle, self.ev_stop)
        self.hud.countdown(self.countdown_left)
        self.flash(f"Live starts in {self.countdown_left} s \u2014 press Stop or {hotkeys.label(self.keys['stop'])} to cancel.", "caution")
        self._count_job = self.root.after(1000, self.count_tick); self.refresh_buttons()

    def count_tick(self):
        self._count_job = None
        if self.ev_stop.is_set():
            return self.cancel_countdown()
        self.countdown_left -= 1
        if self.countdown_left <= 0:
            self.countdown_left = 0; cfg, pins = self._pending; self.begin(cfg, pins, keys_done=True)
        else:
            self.hud.countdown(self.countdown_left); self._count_job = self.root.after(1000, self.count_tick)

    def cancel_countdown(self):
        if self._count_job:
            self.root.after_cancel(self._count_job); self._count_job = None
        self.countdown_left = 0; self.ev_stop.clear()
        for k in ("stop", "pause"): self.hk.unregister(k)
        self.hud.stopped("Live start cancelled \u2014 nothing was sent.", ok=True); self.flash("Live start cancelled. Nothing was sent.", "text"); self.refresh_buttons()

    def begin(self, cfg, pins, keys_done=False):
        self.cfg = cfg; self.profile = profiles.unswapped(cfg["profile"])
        for e in (self.ev_stop, self.ev_toggle, self.ev_confirm, self.ev_skip): e.clear()
        self.result, self.stopping = None, False; self.halt.hide(); self.reh_card.pack_forget()
        if not getattr(self, "preview_once", False): self.marks_armed = False     # a real run started: the outlines are done
        self.marks.clear()
        if not keys_done:
            R.start_hotkeys(self.hk, cfg, self.ev_toggle, self.ev_stop)
        ask = self.ask and self.mode == "live"
        self.relay = R.Relay(cfg, self.mode, self.log, self.ev_toggle, self.ev_stop, paused=False, ev_confirm=self.ev_confirm, ev_skip=self.ev_skip,
                             pins=pins, hotkey_mgr=self.hk, allow_once=self.allow_once, ask=ask, wait_for_me=self.t_wait.get())
        self.log.info("MODE=%s%s profile=%s start_at=%s max_rounds=%d wait_for_me=%s stop key=%s", self.mode, " (ask before each paste)" if ask else "",
                      self.profile["name"], self.start_role, cfg["safety"]["max_rounds"], self.t_wait.get(), "ready" if self.hk.is_ready("stop") else "NOT available")
        secs = (self.args.seconds or (4 if getattr(self, "preview_once", False) else 0)) if self.mode == "dry-run" else 0
        self.preview_once, self._reh_shown = False, False
        self.started_at = self.phase_since = time.time(); self.last_phase = "idle"; relay, start = self.relay, self.start_role

        def work():
            try:
                import comtypes; comtypes.CoInitialize()   # this worker thread: single-threaded COM, as before
            except Exception: pass
            try: res = R.run_session(relay, start, secs)
            except Exception as e: res = f"internal error: {e}"
            self.done_q.put(res)
        self.thread = threading.Thread(target=work, daemon=True); self.thread.start()
        self.attention(False)
        if self.mode != "dry-run":
            self.hud.running()
        self.stay_behind()
        self.flash("Dry-run running \u2014 nothing will be sent." if self.mode == "dry-run" else
                   "Live run started \u2014 confirm each paste on the run bar." if ask else "Live run started.", "caution")
        self.refresh_buttons()

    def stop(self):
        if self.countdown_left:
            return self.cancel_countdown()
        if self.running():
            self.ev_stop.set(); self.stopping = True; self.flash("Stopping\u2026 (finishing the current check)", "caution")

    def on_done(self, reason):
        self.result = reason
        for k in ("stop", "pause", "confirm"): self.hk.unregister(k)
        r = self.relay; h = (r.halt if r else None) or {}; code = h.get("code")
        names = r.names() if r else {"a": self.nA(), "b": self.nB()}
        if self.mode == "dry-run" and r is not None and r.rehearsal and not self._reh_shown:
            self.show_rehearsal(r.rehearsal)
        if not reason and r is not None and os.path.exists(profiles.path_for(self.home, self.profile["id"])) and self.profile["id"] != profiles.DEFAULT_ID:
            try: profiles.mark_used(self.home, self.profile["id"], self.mode); self.profile = profiles.load(self.home, self.profile["id"])
            except Exception as e: self.log.warning("could not record the last use: %s", e)
        if self.mode == "live" and r is not None and r.ask and r.completed_rounds >= 1 and os.path.exists(profiles.path_for(self.home, self.profile["id"])):
            try:
                profiles.mark_tested(self.home, self.profile["id"], r.completed_rounds); self.profile = profiles.load(self.home, self.profile["id"])
                self.log.info("profile marked as tested (%d round(s) with Ask me before each paste)", r.completed_rounds); self.apply_profile()
            except Exception as e:
                self.log.warning("could not mark the profile as tested: %s", e)
        if reason:
            ex = messages.explain(code, reason, names, h.get("progress"), h.get("extra"))
            ok = code == "user_stop"; pr = h.get("progress") or {}
            if ok and pr:
                ex["body"] = "You pressed Stop. " + ("Enter was pressed, so the last text was sent." if pr.get("entered") is True else
                                                     "The last text was pasted but Enter was not pressed \u2014 it is still in the message box." if pr.get("pasted") else
                                                     "Nothing was pasted.")
            self.halt.show_halt(ex, ok, before=self.panels)
            self.flash("Stopped by you." if ok else "Stopped: " + ex["title"] + ". See the report on the Relay tab.", "text" if ok else "critical")
            if self.mode != "dry-run":
                self.hud.stopped(("\u25a0 Stopped by you" if ok else "\u26a0 Stopped: " + ex["title"]), ok)
                self.root.after(8000, lambda: (not self.running()) and self.hud.hide())
                if not ok: self.set_mode("dry-run")
            if not ok: self.attention(True)
            self.come_back(urgent=not ok)
            self.tabs.select(0); self.relay_scroll.see(self.halt)
        else:
            msg = "Finished: all rounds done." if self.mode != "dry-run" else "Dry-run finished. Nothing was sent."
            self.flash(msg, "success")
            if self.mode != "dry-run":
                self.hud.stopped("\u2713 " + msg, True); self.root.after(6000, lambda: (not self.running()) and self.hud.hide())
            self.come_back()
        self.stopping = False; self.register_idle_keys(); self.refresh_buttons()
        if self.args.seconds and not self.args.screenshot and self.mode == "dry-run": self.root.after(400, self.close)

    def show_rehearsal(self, reh):
        """The preview: what would be copied from the source and where it would be pasted (shown open), then the full
        report (checks, rounds, confirmation) behind Details. Marks the connection previewed only for these exact
        windows and settings; anything unresolved is listed with \u2717, never shown as a success."""
        r = self.relay; names = r.names() if r else {"a": self.nA(), "b": self.nB()}; flow = profiles.flow_of(self.profile)
        run_flow = "two_way" if flow == "two_way" else "a_to_b"          # the engine's roles (B to A runs swapped)
        ok, probs = connection.preview_ok(reh, run_flow)
        show_text = self.t_showtext.get() if hasattr(self, "t_showtext") else True
        src_r, dst_r = ("b", "a") if flow == "b_to_a" else ("a", "b")
        out = [f"{connection.FLOW_TEXT[flow]}:  {names['a']} \u2192 {names['b']}" + ("  (and back)" if flow == "two_way" else "")]
        for role in ("a", "b"):
            d = reh.get(role) or {}; nm = names[role]
            if not d.get("found"):
                out.append(f"{nm}: \u2717 {d.get('error', 'not found')}"); continue
            line = f"{nm} \u2014 \u201c{d['title'][:80]}\u201d" + (f"  \u26a0 {d['n']} windows match" if d.get("n", 1) > 1 else "")
            if connection.elevation_blocks(d): line += f"\n\u2717 {nm} {connection.ELEVATED_TEXT}"
            line += "\nChat box: " + (("found, " + ("empty" if d["composer_empty"] else "\u26a0 has text (CPR won't paste over it)")) if d["composer"] else "\u2717 not found")
            if d["text"] and (role == "a" or run_flow == "two_way"):
                line += f"\nWould take {len(d['text']):,} characters" + (f": {d['preview'][:300]}" if show_text else " (text hidden by your privacy setting)") + "\n"
                line += "Checks: " + " \u00b7 ".join(("\u2713 " if v["ok"] else "\u2717 ") + v["label"] for v in d["verdicts"])
            elif role == "a" or run_flow == "two_way":
                line += f"\nNothing to take right now ({d['how']})"
            out.append(line)
        rounds = int(self.s_rounds.value())
        out.append(f"Up to {rounds} round{'s' if rounds != 1 else ''} \u00b7 " + ("Live will ask before each paste and each Enter" if self.ask else "Live will paste and press Enter by itself (Ask is off)"))
        out.append(("\u2713 Nothing unresolved. Next: Start Live \u2014 the Safety check shows exactly where text goes before anything is sent." if ok
                    else "\u2717 Unresolved: " + "; ".join(probs)))
        self.reh_lines.configure(text="\n\n".join(out)); self._reh_shown = True
        # the two blocks: engine role "a" is the side text is taken from (B to A runs swapped)
        d_src, d_dst = reh.get("a") or {}, reh.get("b") or {}
        self.reh_from_h.configure(text=f"Would copy from {self.disp(src_r)}")
        if d_src.get("found") and d_src.get("text"):
            n = len(d_src["text"]); pv = d_src.get("preview") or ""
            body = (f"\u201c{pv[:160]}{'\u2026' if len(pv) > 160 else ''}\u201d\n" if show_text else "(text hidden by your privacy setting)\n") + f"{n:,} characters"
            bad = [v["label"] for v in d_src.get("verdicts", []) if not v["ok"]]
            body += ("\n\u2717 " + "; ".join(bad)) if bad else "\n\u2713 all checks passed"
        elif d_src.get("found"): body = f"Nothing finished to copy right now ({d_src.get('how', '')})."
        else: body = "\u2717 " + d_src.get("error", "not found")
        self.reh_from_t.configure(text=body)
        self.reh_into_h.configure(text=f"Would paste into {self.disp(dst_r)}")
        if d_dst.get("found"):
            body = f"\u201c{d_dst['title'][:60]}\u201d, chat box\n" + (("\u2713 empty, safe to paste" if d_dst["composer_empty"] else "\u2717 has text in it (CPR won't paste over it)")
                                                                if d_dst.get("composer") else "\u2717 chat box not found")
        else: body = "\u2717 " + d_dst.get("error", "not found")
        self.reh_into_t.configure(text=body)
        self.l_reh.configure(text=("\u2713 Preview worked. Nothing was sent." if ok else "\u2717 " + connection.preview_headline(ok, len(probs))))
        set_colour(self.l_reh, "text")
        self.reh_card.set_edge(C["success"] if ok else C["critical"], px(2))
        if ok: self.l_reh_block.pack_forget()
        else:                                   # a blocker is never hidden behind the fold
            self.l_reh_block.configure(text="Unresolved: " + "; ".join(probs)); self.l_reh_block.pack(fill="x", pady=(px(4), 0), before=self.reh_cols)
        self._reh_report = connection.preview_report(
            self.l_reh.cget("text"), None, self.reh_from_h.cget("text") + "\n" + self.reh_from_t.cget("text"),
            self.reh_into_h.cget("text") + "\n" + self.reh_into_t.cget("text"), "\n\n".join(out), __version__, time.strftime("%Y-%m-%d %H:%M"))
        self.set_reh_open(self.reh_open)
        self.previewed = (self.conn_key(), ok, probs)
        if not self.reh_card.winfo_manager(): self.reh_card.pack(fill="x", padx=(px(4), px(12)), pady=(0, px(8)), before=self.b_options)
        self.reh_card.adopt()
        self.update_state()

    def halt_action(self, k):
        r = self.relay; h = (r.halt if r else None) or {}
        if k == "open_log": self.open_path(os.path.join(self.home, "logs", "relay.log"))
        elif k == "open_text" and (h.get("progress") or {}).get("saved"): self.open_path(h["progress"]["saved"])
        elif k == "allow_once" and (h.get("extra") or {}).get("hash"):
            self.allow_once.add(h["extra"]["hash"]); self.flash("Allowed once. Press Start to send it.", "text"); self.halt.hide()
        elif k in ("pick_window", "edit_profile"): self.edit_profile()
        elif k == "test_profile": self._editor(self.profile, False, test=True)
        elif k == "copy_details":
            self.root.clipboard_clear()
            self.root.clipboard_append(f"{APP_TITLE} {__version__}\n{self.halt.title.cget('text')}\n{self.halt.text.cget('text')}\n{self.halt.did.cget('text')}\n{h.get('reason', '')}")
            self.flash("Details copied.", "success")

    # ---- log
    def on_log(self, level, text):
        self.raw_log.append((level, text)); self.raw_log = self.raw_log[-3000:]
        if hasattr(self, "log_view"): self._append_log(level, text)

    def _append_log(self, level, text):
        tag = {"WARNING": "caution", "ERROR": "critical", "CRITICAL": "critical"}.get(level, "text")
        mark = {"caution": "\u26a0 ", "critical": "\u2717 "}.get(tag, "")
        if not self.t_showtext.get(): text = redact(text)
        ts, rest = (text[:19], text[19:]) if len(text) > 20 else ("", text)
        v = self.log_view; end = v.yview()[1] > 0.98
        v.configure(state="normal"); v.insert("end", ts, "ts"); v.insert("end", " " + mark + rest.lstrip() + "\n", tag)
        n = int(v.index("end-1c").split(".")[0])
        if n > 3000: v.delete("1.0", f"{n - 3000}.0")
        v.configure(state="disabled")
        if end: v.see("end")

    def rerender_log(self):
        v = self.log_view; v.configure(state="normal"); v.delete("1.0", "end"); v.configure(state="disabled")
        for lv, t in self.raw_log: self._append_log(lv, t)

    def copy_log(self):
        self.root.clipboard_clear(); self.root.clipboard_append("\n".join(redact(t) for _, t in self.raw_log))
        self.flash("Log copied with titles and text hidden.", "success")

    # ---- periodic refresh
    def phase_text(self, ph):
        nm = self.relay.names() if self.relay else {"a": self.nA(), "b": self.nB()}; A, B = nm["a"], nm["b"]
        return {"idle": "Idle", "watching": "Watching both windows (Dry-run: nothing is sent)",
                "wait_a": f"Waiting for {A} to finish", "to_b": f"Taking {A}'s text and pasting it into {B}",
                "b_start": f"Waiting for {B} to start working", "wait_b": f"Waiting for {B} to finish",
                "to_a": f"Taking {B}'s text and pasting it into {A}", "a_start": f"Waiting for {A} to start replying",
                "a_change": f"Waiting for new text in {A}", "finished": "Finished all rounds"}.get(ph, ph)

    def tick(self):
        try:
            self._tick()
        finally:
            self.root.after(250, self.tick)

    def _tick(self):
        while True:
            try: lv, t = self.bridge.q.get_nowait()
            except queue.Empty: break
            self.on_log(lv, t)
        while True:
            try: res = self.done_q.get_nowait()
            except queue.Empty: break
            self.thread.join(timeout=1); self.on_done(res)
        if not self.running() and not self.countdown_left:
            if self.ev_start.is_set(): self.ev_start.clear(); self.bring_to_front(); self.request_start()
            if self.ev_stop.is_set(): self.ev_stop.clear()
        r = self.relay; look = r.last_look if r else {}; run = self.running()
        sw = bool(r and r.profile.get("_swapped"))
        if run:
            self.p_a.show_look(look.get("b" if sw else "a"), bool(self.profile["a"]["stop_text"]), run)
            self.p_b.show_look(look.get("a" if sw else "b"), bool(self.profile["b"]["stop_text"]), run)
        if run and self.mode == "dry-run" and r.rehearsal and not self._reh_shown: self.show_rehearsal(r.rehearsal)
        two = self.profile["direction"] == "two_way"
        ph = r.phase if (r and run) else "idle"
        if ph != self.last_phase: self.last_phase, self.phase_since = ph, time.time()
        txt = self.phase_text(ph); aw = r.awaiting if (r and run) else None
        ck = hotkeys.label(r.continue_key()) if (r and run and r.continue_key()) else ""
        if aw and aw.get("action") == "handoff":
            txt = f"Waiting for you: do the action in {aw.get('dest')}, then press Continue" + (f" ({ck})" if ck else "")
        elif aw:
            txt = "Waiting for you: confirm on the run bar (or the Confirm button)"
        elif r and r.paused and run:
            txt = "Paused \u2014 use your windows freely, then press Continue" + (f" ({ck})" if ck else "")
        elif r and run and r.waiting_for_user:
            txt = "Waiting \u2014 you're using the keyboard or mouse; CPR types when you stop"
        if self.stopping and run: txt = "Stopping\u2026"
        self.l_phase.configure(text=txt)
        self.l_live_phase.configure(text=txt if run else "")
        step = ({"wait_a": 0, "a_start": 0, "to_b": 1, "b_start": 2, "wait_b": 2, "to_a": 3} if two else {"wait_a": 0, "a_change": 0, "to_b": 1}).get(ph, -1)
        if step != self.steps.active: self.steps.set_active(step)
        frac = ({"wait_a": 0.0, "to_b": 0.25, "b_start": 0.4, "wait_b": 0.5, "to_a": 0.75, "a_start": 0.9, "finished": 1.0} if two
                else {"wait_a": 0.0, "to_b": 0.5, "a_change": 0.85, "finished": 1.0})
        rtxt = ""
        if r and run and ph in frac:
            n = max(1, r.cfg["safety"]["max_rounds"]); rtxt = f"Round {r.round} / {n}"
            self.m_round.set_value(r.completed_rounds / n * 100); self.l_round.configure(text=f"{rtxt} \u00b7 {r.completed_rounds} done")
        elif not run: self.l_round.configure(text="Dry-run: no rounds" if self.mode == "dry-run" else "-")
        lim = {"wait_a": "a_timeout_s", "wait_b": "b_timeout_s", "b_start": "busy_start_timeout_s", "a_start": "busy_start_timeout_s", "a_change": "a_timeout_s"}.get(ph)
        if r and run and lim and not aw:
            el, tot = time.time() - self.phase_since, r.w.get(lim, 1800)
            self.m_wait.set_value(el / max(1, tot) * 100); self.l_wait.configure(text=f"{R.fmt_dur(el)} / {R.fmt_dur(tot)}")
        else:
            self.m_wait.set_value(0); self.l_wait.configure(text="-")
        if r and r.last_saved:
            pv = (r.progress or {}).get("preview", "")
            self.l_last.configure(text=(pv[:160] if (pv and self.t_showtext.get()) else "Saved") + f"  ({os.path.basename(r.last_saved)})")
        self.l_time.configure(text=f"Running {R.fmt_dur(time.time() - self.started_at)}" if run else "")
        if run and self.mode != "dry-run":
            self.hud.set_run(self.mode, rtxt, txt, bool(r.paused), True, ask=r.ask)
            self.hud.set_prompt(aw, r.continue_key(), bool(r.paused), self.keys.get("pause", ""))
            want = bool(aw) or bool(r.paused)
            if want and not self._alerted: theme.flash_taskbar(self.root)
            self._alerted = want
        if self.attn and not self.halt.winfo_manager(): self.attention(False)
        self.update_state(); self.refresh_buttons()

    def close(self):
        if self.running():
            if not theme.ask(self.root, "Stop and quit?", "A run is active. Stop it and quit CPR?", "Stop and quit", danger=True):
                return
            self.ev_stop.set(); self.thread.join(timeout=3)
        if not self.args.screenshot:
            r = self.root
            if r.state() == "normal":
                g = [r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height()]
                self.write_cfg(lambda c: c.setdefault("ui", {}).update(geometry=g))
        self.hk.unregister_all(); self.marks.clear()
        try: self.hud.destroy()
        except tk.TclError: pass
        self.root.destroy()


# ------------------------------------------------------------------ start-up
_MUTEX = []


def clean_title(t):
    """Your own text for CPR's title bar (Settings > Names), one line, at most 60 characters; blank = the default."""
    t = " ".join(str(t or "").split())[:60]
    return t or APP_TITLE


def single_instance(home, title=APP_TITLE):
    """True if this is the only CPR window for this folder; otherwise bring the other one to the front."""
    if sys.platform != "win32":
        return True
    import hashlib
    name = "Local\\CPR-" + hashlib.sha1(os.path.abspath(home).lower().encode(), usedforsecurity=False).hexdigest()[:12]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    h = k32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        found, u = [], ctypes.windll.user32       # the title also shows the status: match the start of it
        buf = ctypes.create_unicode_buffer(256); cb_t = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def each(h, _l):
            u.GetWindowTextW(ctypes.c_void_p(h), buf, 256)
            if buf.value == title or buf.value.startswith(title + " \u2014 "): found.append(h); return False
            return True
        u.EnumWindows(cb_t(each), 0); hw = found[0] if found else 0
        if hw:
            ctypes.windll.user32.ShowWindow(hw, 9); ctypes.windll.user32.SetForegroundWindow(hw)
        return False
    _MUTEX.append(h); return True


def save_shot(top, path):
    """Save a PNG of a Tk toplevel (dev aid for docs screenshots): the screen area it covers (it is kept on top)."""
    top.update_idletasks(); top.update()
    x, y = top.winfo_rootx(), top.winfo_rooty(); r = (x, y, x + top.winfo_width(), y + top.winfo_height())
    if sys.platform == "win32" and os.environ.get("CPR_SHOT_PRINT") == "1" and not top.overrideredirect():
        detect.capture(theme.hwnd_of(top)).to_png(path); return   # PrintWindow: only CPR's own window, even if another app is on top
    if sys.platform == "win32":
        if not top.overrideredirect():
            try:                                            # the visible frame incl. title bar, without the invisible resize borders
                import ctypes.wintypes as wt
                rc = wt.RECT()
                if ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(theme.hwnd_of(top)), 9, ctypes.byref(rc), ctypes.sizeof(rc)) == 0 and rc.right > rc.left:
                    r = (rc.left, rc.top, rc.right, rc.bottom)
            except Exception: pass
        detect.capture_screen(r).to_png(path)
    else:
        import subprocess
        try: subprocess.run(["import", "-window", "root", "-crop", f"{r[2] - r[0]}x{r[3] - r[1]}+{r[0]}+{r[1]}", path], check=False)
        except OSError: pass


def make_root(args):
    try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CopyPasteRelay.App")
    except Exception: pass
    try: ui = json.load(open(args.config, encoding="utf-8")).get("ui", {})
    except Exception: ui = {}
    root = tk.Tk(className="CPR"); root.withdraw()
    theme.init(root, ui.get("text_scale", 1.0), ui.get("reduce_motion", False)); theme.keyboard_tips(root)
    return root


def run(args, mode, home):
    try: t0 = clean_title(json.load(open(args.config, encoding="utf-8")).get("ui", {}).get("title"))
    except Exception: t0 = APP_TITLE
    if not args.screenshot and not single_instance(home, t0):
        return 0
    root = make_root(args)
    win = Window(root, args, mode, home)
    if args.screenshot:     # dev aid: keep the window on top (and away from the screen edge) so a screen capture shows only CPR
        root.attributes("-topmost", True)
        root.geometry("+160+80")
    root.deiconify(); theme.set_alpha(root, win.opacity); root.update_idletasks(); theme.hide_title_icon(root)
    win.log.info("colours: %s, animations: %s", "system high contrast" if theme.STATE["hc"] else "CPR theme", "on" if theme.motion_on() else "off")
    dev_aids(win, args, home)
    root.mainloop()
    return 0


def dev_aids(win, args, home):
    """Environment switches used to make the docs screenshots and by the smoke tests. None of them writes a profile."""
    root, env = win.root, os.environ
    tab = int(env.get("CPR_TAB", "0") or 0)
    if tab: win.tabs.select(tab)
    size = env.get("CPR_SIZE", "")
    if "x" in size:
        w, h = [int(x) for x in size.split("x")]; root.geometry(f"{w}x{h}")
    scroll_to = env.get("CPR_SCROLL", "")
    if scroll_to:
        def do_scroll():
            h = win.section_hdrs.get(scroll_to)
            if h is not None: win.settings_scroll.see(h)
        root.after(600, do_scroll)
    demo = env.get("CPR_DEMO", "")
    if demo == "halt":
        win.halt.show_halt(messages.explain("composer_not_empty", "destination composer is not empty (would clobber a draft)", {"a": win.nA(), "b": win.nB()},
                                            {"src": "a", "dest": "b", "copied": True, "saved": "x"}), before=win.panels)
    delay = int((args.seconds or 6) * 1000)
    if demo == "pick" and args.screenshot:
        # lw_pick: point at a window (CPR_PICK_TITLE), show the picker over it, capture that area; then show the result in the main window
        title = env.get("CPR_PICK_TITLE", ""); role = env.get("CPR_ROLE", "b")
        hits = [w for w in detect.list_windows() if title and title in w["title"]] if sys.platform == "win32" else []

        def start():
            if not hits: win.log.warning("demo: no window titled %r", title); return
            r = detect.window_rect(hits[0]["hwnd"]); cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            ctypes.windll.user32.SetCursorPos(cx, cy)
            # a plain backdrop (CPR's own window, so the picker ignores it) right under the picked window, so nothing
            # else on the screen ends up in the shot
            m = px(24); bd = tk.Toplevel(root); bd.overrideredirect(True); bd.configure(bg=C["bg"])
            bd.geometry(f"{r[2] - r[0] + 2 * m}x{r[3] - r[1] + 2 * m}+{r[0] - m}+{r[1] - m}"); bd.update_idletasks()
            u32 = ctypes.windll.user32; u32.SetWindowPos(u32.GetAncestor(bd.winfo_id(), 2), hits[0]["hwnd"], 0, 0, 0, 0, 0x13)
            own = os.getpid()
            p = picker.pick(root, [root, win.hud], lambda hit: None, hit_test=lambda x, y: detect.window_at(x, y, own_pid=own))

            def grab():
                area = (max(r[0] - m, 0), max(r[1] - m, 0), r[2] + m, r[3] + m)
                detect.capture_screen(area).to_png(args.screenshot.replace(".png", "_hover.png"))
                hit = p.hit; p.finish(None); bd.destroy()
                if hit:
                    spec = picker.spec_for(hit); panel = win.p_a if role == "a" else win.p_b
                    panel.set_match(*picker.match_text(spec, detect.find_windows(spec)))
                    win.flash(f"{win.profile[role]['name']}: window saved to the profile. " + picker.match_text(spec, detect.find_windows(spec))[0], "success")
            root.after(1500, grab)
        root.after(800, start)
    if demo in ("opacity", "behind") and args.screenshot:
        # lw_opacity: the slider moved to CPR_OPACITY (default 60), live (not saved in screenshot mode)
        root.after(300, lambda: win.s_opacity.set(int(env.get("CPR_OPACITY", "60")), notify=True))
    if demo == "behind" and args.screenshot and sys.platform == "win32":
        # lw_behind: start a Dry-run; CPR goes behind the other windows (the real call). For the picture, CPR is then
        # put directly behind the example window (CPR_BEHIND_TITLE) so none of your other windows show up in it, and
        # the area around both is captured as <shot>_behind.png
        title = env.get("CPR_BEHIND_TITLE", "Example target app")

        def go():
            win.set_mode("dry-run"); win.request_start()

        def grab():
            hits = [w for w in detect.list_windows() if title in w["title"]]
            if not hits: win.log.warning("demo: no window titled %r", title); return
            theme.z_order(root, None, after=hits[0]["hwnd"]); root.update()

            def snap():
                a, b = detect.window_rect(hits[0]["hwnd"]), detect.window_rect(theme.hwnd_of(root))
                area = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                detect.capture_screen(area).to_png(args.screenshot.replace(".png", "_behind.png"))
                win.log.info("demo: behind screenshot saved, CPR topmost=%s", theme.is_topmost(root))
            root.after(700, snap)
        root.after(600, go); root.after(2600, grab)
    if demo == "conn" and args.screenshot and sys.platform == "win32":
        # home-screen pictures with example windows only: select CPR_A_TITLE and CPR_B_TITLE (read-only discovery runs as usual);
        # CPR_BOX picks the message box for B when CPR asks; CPR_STAGE=preview then runs the real preview (a Dry-run)
        def pick_ex():
            for role, key in (("a", "CPR_A_TITLE"), ("b", "CPR_B_TITLE")):
                t = env.get(key, "")
                hh = [w for w in detect.list_windows() if t and w["title"] == t]
                if not hh: win.log.warning("demo: no window titled %r", t); continue
                h = hh[0]["hwnd"]; win.window_chosen(role, dict(hwnd=h, title=t, exe=detect.exe_of(h) if hasattr(detect, "exe_of") else "", rect=detect.window_rect(h)), "list")

        def stage():
            box = env.get("CPR_BOX", "")
            if box and isinstance(win.disc.get("b"), dict) and win.disc["b"].get("choice"): win.choose_box("b", box)
            if env.get("CPR_STAGE") == "preview" and win.primary_key == "preview": win.args.seconds = 0; win.primary_action()  # the normal 4 s preview, not --seconds
        root.after(400, pick_ex); root.after(int(float(env.get("CPR_STAGE_AT", "4")) * 1000), stage)
    dlg = env.get("CPR_DIALOG", "")
    if dlg:
        def open_dlg():
            d, target = None, None
            hud = win.hud
            ex_prev = guards.preview("Here is the example text that would be pasted. It is shown so you can check it before anything is sent.")
            if dlg == "editor": d = ProfileEditor(root, home, win.profile, False, args.config)
            elif dlg == "picker": d = WindowPicker(root)
            elif dlg == "saved": d = ConnectionsDialog(root, home, win.profile["id"], win)
            elif dlg == "about": d = AboutDialog(root, home, win.hk.status)
            elif dlg == "guide": d = FirstRunGuide(root, home, win.stop_status, args.config)
            elif dlg == "target":
                cfg = win.build_run_cfg()
                d = TargetCheck(root, args.config, home, cfg["profile"], "live", cfg["safety"]["max_rounds"], win.stop_status, cfg, ask=env.get("CPR_ASK") == "1")
                if env.get("CPR_ACK") == "1":       # show the switches turned on (for the enabled-start screenshot)
                    for k, t in (("untested", d.ack_untested), ("stop", d.ack_stop)):
                        if d.ack_shown.get(k): t.set(True, notify=True)
            elif dlg in ("hud", "hud_prompt", "wait", "wait_timeout", "paused"):
                target = hud; hud.running()
                if dlg == "hud":
                    hud.set_run("live", "Round 1 / 3", f"Waiting for {win.nB()} to finish", False, True)
                elif dlg == "hud_prompt":
                    hud.set_run("live", "Round 1 / 3", f"Taking {win.nA()}'s text and pasting it into {win.nB()}", False, True, ask=True)
                    hud.set_prompt(dict(action="paste", dest=win.nB(), title="Example target window", chars=1234, composer="Message", preview=ex_prev), "F7")
                elif dlg == "wait":
                    note = env.get("CPR_NOTE", "Click Approve in the example window.")
                    hud.set_run("live", "Round 1 / 3", f"Waiting for you: do the action in {win.nB()}, then press Continue (F7)", False, True)
                    hud.set_prompt(dict(action="handoff", kind="step", dest=win.nB(), role="b", title="Example target window",
                                        why="This profile hands off to you before CPR pastes here.", note=note, skippable=True), "F7")
                elif dlg == "wait_timeout":
                    hud.set_run("live", "Round 2 / 3", f"Waiting for you: do the action in {win.nB()}, then press Continue (F7)", False, True)
                    hud.set_prompt(dict(action="handoff", kind="timeout", dest=win.nB(), role="b", title="Example target window",
                                        why=f"{win.nB()} didn't show it was finished within 4 min. It may need you to click something.", note="", skippable=True), "F7")
                else:
                    hud.set_run("live", "Round 1 / 3", "Paused \u2014 use your windows freely, then press Continue (F7)", True, True)
                    hud.set_prompt(None, "F7", True, "F8")
                hud.place(); hud.show()
            else:
                ro = env.get("CPR_ROLE", "b"); f = detect.find_window(win.profile[ro]["window"])
                d = ProbeDialog(root, f[0], f[1], win.profile[ro])
            target = target or d
            ds = env.get("CPR_DLG_SIZE", "")
            if "x" in ds and d is not None: d.minsize(1, 1); d.geometry(ds)
            if d is not None: d.attributes("-topmost", True)

            def shot():
                save_shot(target, args.screenshot.replace(".png", f"_{dlg}.png"))
                try: target.destroy() if d is not None else hud.hide()
                except tk.TclError: pass
            root.after(int(float(env.get("CPR_DIALOG_WAIT", "4")) * 1000), shot)
        root.after(300, open_dlg)
    if args.screenshot:
        def shot():
            if demo == "conn" and sys.platform == "win32" and not getattr(shot, "raised", False):
                # picture aid only: the window you are using may stay above CPR after a run (Windows keeps it in front), so for the shot put CPR on top briefly
                shot.raised = True; theme.z_order(root, "topmost"); root.update(); root.after(500, shot); return
            win.log.info("screenshot state: %s running=%s primary=%s behind=%s", getattr(win, "conn_state", "?"), win.running(), getattr(win, "primary_key", "?"), getattr(win, "behind", "?"))
            save_shot(root, args.screenshot); win.log.info("screenshot saved: %s", args.screenshot)
            win.hk.unregister_all(); root.destroy()
        root.after(delay + (2500 if demo == "pick" else 0), shot)
