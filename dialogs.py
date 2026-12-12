"""Dialogs: window list picker, probe ("find parts automatically"), profile editor, Safety check, setup guide, Help.
All read-only toward other apps: nothing here clicks, copies, pastes or types into another window."""
import json, logging, os, re, threading, webbrowser
import tkinter as tk
from tkinter import ttk
import detect, guards, hotkeys, picker, profiles, theme, uia
import relay as R
from theme import C, F, px, lab, set_colour, Button, Card, Combo, Dlg, Entry, NumberBox, ScrollFrame, Segmented, Toggle
from version import APP_LONG, APP_NAME, APP_TITLE, __version__

SIDE = {"a": "Source window (A)", "b": "Target window (B)"}
REPO = "https://github.com/Moosecat313/CPR-a-copy-paste-relay"
ONLINE = {"USER_GUIDE.md": REPO + "/blob/main/docs/USER_GUIDE.md", "TROUBLESHOOTING.md": REPO + "/blob/main/docs/TROUBLESHOOTING.md",
          "": REPO + "/tree/main/docs"}


def run_bg(widget, fn, done):
    """Run fn in a background thread (COM initialised) and call done(result, error) on the GUI thread."""
    box = {}

    def go():
        try:
            try:
                import comtypes; comtypes.CoInitialize()   # this worker thread: single-threaded COM, as before
            except Exception:
                pass
            box["r"] = (fn(), "")
        except Exception as e:
            box["r"] = (None, str(e) or repr(e))
    threading.Thread(target=go, daemon=True).start()

    def check():
        if "r" in box:
            try: done(*box["r"])
            except tk.TclError: pass
        else:
            try: widget.after(100, check)
            except tk.TclError: pass
    widget.after(100, check)


def read_only_check(cfg_path, home, profile):
    """Look at both windows without touching them: rehearsal (window, message box, text preview, checks) + all matches."""
    cfg = R.load_cfg(cfg_path, profile=profile, home=home, strict=False)
    relay = R.Relay(cfg, "dry-run", logging.getLogger("relay"), threading.Event(), threading.Event(), False)
    relay.rehearse()
    hits = {r: detect.find_windows(cfg["ep"][r]["window"]) if cfg["ep"][r]["window"]["title_regex"] else [] for r in ("a", "b")}
    return dict(rehearsal=relay.rehearsal, hits=hits, names=relay.names())


def help_target(home, name=""):
    """Where Help opens a guide: the local docs file when it exists, otherwise the online guide. -> (target, is_local)."""
    p = os.path.join(home, "docs", name) if name else os.path.join(home, "docs")
    if (os.path.isfile(p) if name else os.path.isdir(p)):
        return p, True
    return ONLINE[name], False


def open_help(home, name=""):
    target, local = help_target(home, name)
    try:
        os.startfile(target) if local else webbrowser.open(target)
    except Exception:
        webbrowser.open(ONLINE[name])
    return target


def row(parent, **kw):
    f = tk.Frame(parent, bg=C["bg"]); f.pack(fill="x", **kw); return f


def buttons_row(parent):
    """The bottom row of a dialog (packed first so it never falls off a small window)."""
    f = tk.Frame(parent, bg=C["bg"]); f.pack(side="bottom", fill="x", pady=(px(8), 0)); return f


# ------------------------------------------------------------------ window list picker
class WindowTable(tk.Frame):
    """Visible top-level windows (title, program, size). Enter or double-click chooses. Keyboard friendly."""
    def __init__(self, parent, chosen=None):
        super().__init__(parent, bg=C["bg"]); self.chosen = chosen
        f = row(self, pady=(0, px(8)))
        self.flt = Entry(f, "", "Filter windows", placeholder="Type to filter by title or program", width=40); self.flt.pack(side="left", fill="x", expand=True)
        Button(f, "&Refresh", self.refresh).pack(side="left", padx=(px(8), 0))
        box = tk.Frame(self, bg=C["line"]); box.pack(fill="both", expand=True)
        self.tbl = ttk.Treeview(box, columns=("title", "exe", "size"), show="headings", selectmode="browse", height=10)
        for c, t, w in (("title", "Window title", 430), ("exe", "Program", 170), ("size", "Size", 100)):
            self.tbl.heading(c, text=t, anchor="w"); self.tbl.column(c, width=px(w), anchor="w", stretch=(c == "title"))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tbl.yview); self.tbl.configure(yscrollcommand=sb.set)
        self.tbl.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1); sb.pack(side="right", fill="y", pady=1)
        self.tbl.a11y = "Open windows"
        self.tbl.bind("<Double-1>", lambda e: self.emit()); self.tbl.bind("<Return>", lambda e: self.emit())
        self.flt.var.trace_add("write", lambda *_: self.fill()); self.flt.bind("<Down>", lambda e: self.tbl.focus_set())
        self.wins, self.rows = [], []; self.refresh()

    def refresh(self):
        try: self.wins = detect.list_windows()
        except Exception: self.wins = []
        self.fill()

    def fill(self):
        q = self.flt.text().lower().strip()
        self.rows = [w for w in self.wins if not q or q in w["title"].lower() or q in os.path.basename(w["exe"]).lower()]
        self.tbl.delete(*self.tbl.get_children())
        for i, w in enumerate(self.rows):
            self.tbl.insert("", "end", iid=str(i), values=(w["title"], os.path.basename(w["exe"]), f"{w['size'][0]}\u00d7{w['size'][1]}"))
        if self.rows: self.tbl.selection_set("0"); self.tbl.focus("0")

    def current(self):
        sel = self.tbl.selection()
        return self.rows[int(sel[0])] if sel and int(sel[0]) < len(self.rows) else None

    def emit(self):
        if self.current() and self.chosen: self.chosen(self.current())


class WindowPicker(Dlg):
    """Choose a window from a list (the keyboard way; Pick with mouse is the optional other way)."""
    def __init__(self, parent, heading="Choose a window"):
        super().__init__(parent, "Choose a window", 820, 520); self.choice = None
        lab(self.body, heading, "h1").pack(anchor="w")
        lab(self.body, "Only visible windows are listed. CPR doesn't focus or click anything while you choose. Up / Down to move, Enter to choose.",
            "caption", "muted", wrap=True).pack(fill="x", pady=(px(4), px(8)))
        b = buttons_row(self.body)
        Button(b, "&Select", lambda: self.wt.emit(), kind="primary").pack(side="right")
        Button(b, "Cancel", self.reject).pack(side="right", padx=(0, px(8)))
        self.wt = WindowTable(self.body, self.pick); self.wt.pack(fill="both", expand=True)
        self.wt.tbl.focus_set()

    def pick(self, w):
        self.choice = w; self.accept(True)


def title_regex_for(title, exe):
    """A sensible title pattern for a window chosen from the list: exact title, or 'page part .* app part' for
    'Page - App' titles. (Pick with mouse always uses the exact title, see picker.spec_for.)"""
    if " - " in title:
        head, tail = title.rsplit(" - ", 1)
        return re.escape(head[:40]) + ".*" + re.escape(tail)
    return "^" + re.escape(title) + "$"


# ------------------------------------------------------------------ probe
class ProbeDialog(Dlg):
    """Read-only UI Automation probe of one window: candidate parts, outline on screen, and 'use as ...' buttons."""
    ROLES = [["message box"], ["copy button"], ["send/stop button"], ["message text"], None]

    def __init__(self, parent, hwnd, title, ep_cfg, chosen=None):
        super().__init__(parent, f"Find parts \u2014 {title[:50]}", 1000, 640); self.hwnd, self.cands, self.ep, self.chosen, self.rows = hwnd, [], ep_cfg, chosen, []
        self.outline = picker.Outline(self)
        lab(self.body, "Find the parts of this window", "h1").pack(anchor="w")
        lab(self.body, "These are the parts the app exposes for accessibility. Select a row to outline it on screen, then say what it is. Nothing is clicked.",
            "caption", "muted", wrap=True).pack(fill="x", pady=(px(4), px(8)))
        b = buttons_row(self.body)
        for txt, what in (("Use as chat box", "composer"), ("Use as Copy button", "copy"), ("Use as Stop button", "stop"),
                          ("Read the last message text", "text"), ("Finished = text stops changing", "stable")):
            Button(b, txt, lambda w=what: self.choose(w), pad=(10, 6)).pack(side="left", padx=(0, px(8)))
        Button(b, "Close", lambda: self.accept(True), kind="primary").pack(side="right")
        self.preview = lab(self.body, "", "caption", "muted", wrap=True); self.preview.pack(side="bottom", fill="x", pady=(px(8), 0))
        fr = row(self.body, pady=(0, px(8)))
        lab(fr, "Show", "body", "muted").pack(side="left", padx=(0, px(8)))
        self.flt = Combo(fr, ["Chat boxes", "Copy buttons", "Send / stop buttons", "Message text", "Everything"], 0, "Show", 22); self.flt.pack(side="left")
        self.flt.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.l_status = lab(fr, "Reading the window\u2026 (this can take a few seconds)", "caption", "muted"); self.l_status.pack(side="right")
        box = tk.Frame(self.body, bg=C["line"]); box.pack(fill="both", expand=True)
        self.tbl = ttk.Treeview(box, columns=("kind", "type", "name", "pos"), show="headings", selectmode="browse")
        for c, t, w in (("kind", "Kind", 130), ("type", "Type", 90), ("name", "Name / text", 520), ("pos", "Position", 160)):
            self.tbl.heading(c, text=t, anchor="w"); self.tbl.column(c, width=px(w), anchor="w", stretch=(c == "name"))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tbl.yview); self.tbl.configure(yscrollcommand=sb.set)
        self.tbl.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1); sb.pack(side="right", fill="y", pady=1)
        self.tbl.a11y = "Parts found"; self.tbl.bind("<<TreeviewSelect>>", lambda e: self.highlight())
        run_bg(self, self.work, self.loaded)

    def work(self):
        items = uia.snapshot(self.hwnd, 0)
        if len(items) < 20:
            import time; time.sleep(2.5); items = uia.snapshot(self.hwnd, 0)   # some apps build the tree after the first query
        edit = uia.find_edit(items, self.ep["composer"]["edit_name"])
        txt, why = uia.last_text(items, edit, self.ep["copy"])
        return dict(cands=uia.probe(items), n=len(items), preview=txt or "", why=why)

    def loaded(self, d, err):
        if d is None:
            self.l_status.configure(text="Couldn't read this window: " + err); return
        self.cands = d["cands"]
        if hasattr(self.parent, "last_cands"): self.parent.last_cands = self.cands
        self.l_status.configure(text=f"{d['n']} parts read, {len(self.cands)} useful"); self.fill()
        pv = guards.preview(d["preview"], 240)
        self.preview.configure(text="The last message text would be:  " + (pv if pv else f"(none: {d['why']})"))

    def fill(self):
        want = self.ROLES[self.flt.current()]
        self.rows = [c_ for c_ in self.cands if want is None or c_["role"] in want]
        if want and "message text" in want: self.rows = self.rows[-40:]
        self.tbl.delete(*self.tbl.get_children())
        for i, e in enumerate(self.rows):
            l, t_, r, b = e["rect"]
            self.tbl.insert("", "end", iid=str(i), values=(e["role"], e["ctype"], (e["name"][:90] + ("\u2026" if len(e["name"]) > 90 else "")) or "(no name)",
                                                            f"{l},{t_}  {r - l}\u00d7{b - t_}"))

    def current(self):
        sel = self.tbl.selection()
        return self.rows[int(sel[0])] if sel and int(sel[0]) < len(self.rows) else None

    def highlight(self):
        e = self.current()
        if e: self.outline.show_rect(e["rect"])
        else: self.outline.hide()

    def choose(self, what):
        e = self.current()
        if e is None and what not in ("text", "stable"):
            self.preview.configure(text="Select a row first."); return
        if self.chosen: self.chosen(what, e or {})
        self.preview.configure(text={"composer": "Chat box set.", "copy": "Copy button set.", "stop": "Stop button set.",
                                     "text": "The reply will be read directly from the window.", "stable": "Finished = the text stops changing."}[what])

    def on_close(self):
        self.outline.hide()


# ------------------------------------------------------------------ rehearsal / check view
class SideView(Card):
    """One side of a read-only check: window, matches, message box, state, text preview and checks."""
    def __init__(self, parent, role, name):
        super().__init__(parent); self.role = role; b = self.body
        self.head = lab(b, f"{SIDE[role]} \u2014 {name}", "h2"); self.head.pack(anchor="w")
        self.l_win = lab(b, "", "mono", wrap=True); self.l_win.pack(fill="x", pady=(px(4), 0))
        self.l_box = lab(b, "", "caption", "muted", wrap=True); self.l_box.pack(fill="x", pady=(px(4), 0))
        self.l_prev_h = lab(b, "Next text it would take", "caption", "muted"); self.l_prev_h.pack(anchor="w", pady=(px(8), 0))
        pb = tk.Frame(b, bg=C["line"]); pb.pack(fill="x", pady=(px(4), 0))
        self.l_prev = lab(pb, "", "mono", wrap=True); self.l_prev.configure(padx=px(8), pady=px(6)); self.l_prev.pack(fill="x", padx=1, pady=1)
        self.l_checks = lab(b, "", "caption", wrap=True); self.l_checks.pack(fill="x", pady=(px(4), 0))

    def show_data(self, d):
        if not d or not d.get("found"):
            self.l_win.configure(text="\u2717 " + ((d or {}).get("error") or "Not checked yet")); self.l_box.configure(text="")
            self.l_prev.configure(text="(nothing)"); self.l_checks.configure(text=""); return
        n = d.get("n", 1)
        self.l_win.configure(text=f"Window: \u201c{d['title']}\u201d  \u00b7  {os.path.basename(d.get('exe') or '') or 'program unknown'}"
                             + ("" if n <= 1 else f"\n\u26a0 {n} windows match \u2014 Live needs you to choose one"))
        set_colour(self.l_win, "caution" if n > 1 else "text")
        box = ("\u2713 Chat box found" + (f" (\u201c{d['composer']}\u201d)" if d["composer"] and d["composer"] != "(unnamed)" else "")
               + (" and empty" if d["composer_empty"] else " \u2014 \u26a0 it has text in it now")) if d["composer"] else "\u2717 Chat box not found"
        st = {"done": "finished", "busy": "working", "unknown": "unknown"}.get(d["state"], d["state"])
        self.l_box.configure(text=f"{box}  \u00b7  state: {st}" + (f"  \u00b7  \u26a0 stop message on screen: {d['banner'][:60]}" if d.get("banner") else ""))
        if d["text"]:
            self.l_prev.configure(text=d["preview"]); self.l_prev_h.configure(text=f"Next text it would take ({len(d['text']):,} characters; {d['how']})")
            self.l_checks.configure(text="   ".join(("\u2713 " if v["ok"] else "\u2717 ") + v["label"] for v in d["verdicts"]))
        else:
            self.l_prev.configure(text=f"(nothing to take right now: {d['how']})"); self.l_prev_h.configure(text="Next text it would take"); self.l_checks.configure(text="")


class RehearsalView(tk.Frame):
    """Both sides of a read-only check, side by side (one under the other in a narrow window)."""
    def __init__(self, parent, names):
        super().__init__(parent, bg=C["bg"])
        self.sides = {r: SideView(self, r, names.get(r, r)) for r in ("a", "b")}
        self._wide = None; self.bind("<Configure>", self._layout); self._layout()

    def _layout(self, e=None):
        wide = (e.width if e else 900) >= px(560)
        if wide == self._wide: return
        self._wide = wide
        for s in self.sides.values(): s.grid_forget()
        if wide:
            self.columnconfigure(0, weight=1, uniform="s"); self.columnconfigure(1, weight=1, uniform="s")
            self.sides["a"].grid(row=0, column=0, sticky="nsew", padx=(0, px(4))); self.sides["b"].grid(row=0, column=1, sticky="nsew", padx=(px(4), 0))
        else:
            self.columnconfigure(1, weight=0, uniform="")
            self.sides["a"].grid(row=0, column=0, sticky="ew", pady=(0, px(4))); self.sides["b"].grid(row=1, column=0, sticky="ew")

    def show_data(self, reh):
        for r in ("a", "b"): self.sides[r].show_data((reh or {}).get(r))

    def set_names(self, names):
        for r in ("a", "b"): self.sides[r].head.configure(text=f"{SIDE[r]} \u2014 {names.get(r, r)}")


# ------------------------------------------------------------------ profile editor
COPY_MODES = ["after_label", "last_button", "last_text", "ocr"]
COPY_LABELS = ["The Copy button next to a labelled box", "The last Copy button after your message", "Read the last message text directly",
               "Read the reply area as an image (OCR)"]
BUSY_MODES = ["pixel", "text_stable"]
BUSY_LABELS = ["The round send/stop button changes (pixel check)", "The text stops changing for a few checks"]
HAND_OFF = [("never", "Never"), ("before_paste", "Before CPR pastes here"), ("after_send", "After CPR sends here")]


class Grid:
    """Label / field rows on a 2-column grid (labels on the left, fields stretch)."""
    def __init__(self, parent):
        self.f = tk.Frame(parent, bg=C["bg"]); self.f.pack(fill="x"); self.f.columnconfigure(1, weight=1); self.r = 0

    def add(self, text, w, tipt="", sticky="ew"):
        l = lab(self.f, text, "body"); l.grid(row=self.r, column=0, sticky="nw", padx=(0, px(12)), pady=px(4))
        w.grid(row=self.r, column=1, sticky=sticky, pady=px(4))
        if tipt: theme.tip(l, tipt); theme.tip(w, tipt)
        self.r += 1; return (l, w)

    def note(self, w):
        w.grid(row=self.r, column=1, sticky="ew", pady=(0, px(4))); self.r += 1; return w


def show(pair, on):
    for w in pair:
        if on: w.grid()
        else: w.grid_remove()


def pick_window_with_mouse(widget, hide, done):
    """Hide CPR, let the user click a window, call done(hit or None). Not available: done(None) and say why."""
    if not picker.available():
        done(None); return
    picker.pick(widget.winfo_toplevel(), hide, done)


class EndpointForm(tk.Frame):
    """Editor page for one side of a profile (A = source or B = target). Basic fields first; Advanced ones hidden."""
    def __init__(self, parent, dlg, role, ep, home):
        super().__init__(parent, bg=C["bg"]); self.dlg, self.role, self.ep, self.home = dlg, role, ep, home
        self.adv, self._job = [], None
        g = Grid(self)
        self.name = Entry(g.f, ep["name"], "Display name", placeholder="e.g. Writer"); g.add("Display name", self.name)
        self.sub = Entry(g.f, ep["subtitle"], "Short description", placeholder="short description, e.g. 'desktop app'"); g.add("Description", self.sub)
        theme.section_header(self, "Which window").pack(fill="x", pady=(px(12), px(4)))
        wr = row(self, pady=(0, px(4)))
        Button(wr, "\u271b  Pick with &mouse", self.pick_mouse, kind="primary", name=f"Pick the {SIDE[role].lower()} with the mouse",
               tipt="Click the window you mean (optional; Choose from list does the same from the keyboard)").pack(side="left")
        Button(wr, "&Choose from list\u2026", self.pick, tipt="Choose from the open windows (keyboard friendly)").pack(side="left", padx=(px(8), 0))
        Button(wr, "&Find parts automatically\u2026", self.probe, tipt="Read the window's parts (read-only) and choose the chat box and Copy button").pack(side="left", padx=(px(8), 0))
        g = Grid(self)
        self.rx = tk.Text(g.f, height=2, font=F["mono"], bg=C["bg"], fg=C["text"], insertbackground=C["text"], bd=0, highlightthickness=1,
                          highlightbackground=C["line"], highlightcolor=C["focus"], wrap="none", padx=px(6), pady=px(4))
        self.rx.insert("1.0", "\n".join(ep["window"]["title_regex"])); self.rx.a11y = "Window title pattern"
        self.rx.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1]); self.rx.bind("<Shift-Tab>", lambda e: (e.widget.tk_focusPrev().focus_set(), "break")[1])
        g.add("Window title pattern", self.rx, "A regular expression per line; any line may match. Filled in when you pick a window.")
        self.exe = Entry(g.f, ep["window"]["require_exe_contains"], "Program filter", placeholder="program file, e.g. app.exe (recommended)"); g.add("Program", self.exe, "Only windows of a program whose path contains this text.")
        self.l_match = g.note(lab(g.f, "", "caption", "muted", wrap=True))
        self.exe_x = Entry(g.f, ep["window"]["exclude_exe_contains"], "Exclude program", placeholder="program must NOT contain")
        self.adv.append(g.add("Not this program", self.exe_x))
        theme.section_header(self, "Reading and pasting").pack(fill="x", pady=(px(12), px(4)))
        g = Grid(self)
        self.edit = Entry(g.f, ep["composer"]["edit_name"], "Chat box name", placeholder="leave blank to use the last one")
        g.add("Message box", self.edit, "The name the app gives its message box. Blank = the last text box in the window. Prefix re: for a pattern.")
        self._copy_keep = {k: ep["copy"][k] for k in ("ocr_region", "ocr_start_regex") if k in ep["copy"]}   # set in the profile file
        self.cmode = Combo(g.f, COPY_LABELS, COPY_MODES.index(ep["copy"]["mode"]), "Where to read the reply", 40); g.add("Where to read the reply", self.cmode, sticky="w")
        self.c_btn = Entry(g.f, ep["copy"]["button"], "Copy button name", placeholder="e.g. Copy"); self.p_cbtn = g.add("Copy button name", self.c_btn)
        self.c_label = Entry(g.f, ep["copy"]["label"], "Label text"); self.p_clabel = g.add("Label above the box", self.c_label)
        self.c_user = Entry(g.f, ep["copy"]["user_msg_copy"], "Copy button on your own messages")
        self.adv.append(g.add("Copy button on your own messages", self.c_user, "Used to tell your messages from replies."))
        self.c_min = NumberBox(g.f, 0, 500, ep["copy"]["min_chars"], 5, 0, " characters", "Minimum message length"); self.adv.append(g.add("Ignore texts shorter than (characters)", self.c_min, sticky="w"))
        self.c_gap = NumberBox(g.f, 0, 400, ep["copy"]["block_gap_px"], 10, 0, " px", "Join paragraphs within")
        self.adv.append(g.add("Join paragraphs closer than (px)", self.c_gap, "Joins text pieces of one reply that are this close together.", sticky="w"))
        self.bmode = Combo(g.f, BUSY_LABELS, BUSY_MODES.index(ep["busy"]["method"]), "How CPR knows the app has finished", 40)
        g.add("How CPR knows it has finished", self.bmode, sticky="w")
        self.stable = NumberBox(g.f, 1, 60, ep["busy"]["text_stable_polls"], 1, 0, " checks", "Quiet checks before finished"); self.p_stable = g.add("Quiet checks before \u201cfinished\u201d", self.stable, sticky="w")
        self.stop_rx = Entry(g.f, ep["busy"]["stop_button_regex"], "Stop button name pattern", mono=True, placeholder="optional")
        self.adv.append(g.add("Stop button name (pattern)", self.stop_rx, "While a button with this name is near the message box, the app counts as working."))
        self.pix_idle = Entry(g.f, ep["pixel"]["idle_ref"], "Idle button image", placeholder="optional image file")
        self.pix_busy = Entry(g.f, ep["pixel"]["busy_ref"], "Busy button image", placeholder="optional image file")
        self.adv.append(g.add("Idle button image", self.pix_idle, "Reference picture of the send button when idle (make one with capture_refs.py)."))
        self.adv.append(g.add("Busy button image", self.pix_busy))
        self.stop_text = Entry(g.f, ep["stop_text"], "Stop if this text appears", mono=True, placeholder="e.g. usage\\s+limit")
        g.add("Stop if this text appears", self.stop_text, "A pattern. If it shows as a current message near the message box, CPR stops.")
        self.items_rx = Entry(g.f, ep.get("message_item_regex", ""), "Other buttons that mark a message", mono=True, placeholder="optional pattern")
        self.adv.append(g.add("Other buttons that mark a message", self.items_rx, "Helps decide whether a stop message is current or old history."))
        self.ocr = Toggle(g.f, "Also read the strip above the message box as an image (OCR) for that text", ep["ocr_banner"], name="OCR the strip above the message box")
        self.adv.append(g.add("Read as image", self.ocr, sticky="w"))
        theme.section_header(self, "Hand off to me").pack(fill="x", pady=(px(12), px(4)))
        g = Grid(self); ho = ep.get("hand_off", {"when": "never", "note": ""})
        self.ho_when = Segmented(g.f, HAND_OFF, ho.get("when", "never"), lambda k: self.ho_changed(), "Hand-off step")
        g.add("Wait for me", self.ho_when, "CPR pauses here and asks you to do something in this window (for example click a button). It never clicks it for you.", sticky="w")
        self.ho_note = Entry(g.f, ho.get("note", ""), "What to do", placeholder="e.g. Click Accept in the dialog, then press Continue")
        self.p_note = g.add("What to do", self.ho_note, "Shown on the run bar while CPR waits for you.")
        self.cmode.bind("<<ComboboxSelected>>", lambda e: self.mode_changed()); self.bmode.bind("<<ComboboxSelected>>", lambda e: self.mode_changed())
        for v in (self.exe.var, self.exe_x.var): v.trace_add("write", lambda *_: self.later_match())
        self.rx.bind("<KeyRelease>", lambda e: self.later_match())
        self.mode_changed(); self.ho_changed(); self.after(200, self.update_match)

    def ho_changed(self):
        show(self.p_note, self.ho_when.get() != "never")

    def set_advanced(self, on):
        for pair in self.adv: show(pair, on)
        self.mode_changed()

    def mode_changed(self):
        m = COPY_MODES[self.cmode.current()]
        show(self.p_cbtn, m not in ("last_text", "ocr")); show(self.p_clabel, m == "after_label")
        show(self.p_stable, BUSY_MODES[self.bmode.current()] == "text_stable")

    def later_match(self):
        if self._job: self.after_cancel(self._job)
        self._job = self.after(600, self.update_match)

    def update_match(self):
        self._job = None
        spec = self.value()["window"]
        try:
            for p in spec["title_regex"]: re.compile(p)
            hits = detect.find_windows(spec) if [p for p in spec["title_regex"] if p.strip()] else []
        except re.error as e:
            self.l_match.configure(text=f"\u2717 Pattern error: {e}"); set_colour(self.l_match, "critical"); return
        except Exception:
            hits = []
        t, col = picker.match_text(spec, hits)
        self.l_match.configure(text=t); set_colour(self.l_match, col)

    def set_window(self, title_rx, exe, title):
        self.rx.delete("1.0", "end"); self.rx.insert("1.0", title_rx); self.exe.set_text(os.path.basename(exe))
        base = os.path.splitext(os.path.basename(exe))[0]
        if not self.name.text() or self.name.text() in ("App", "Source window", "Target window"): self.name.set_text(base[:1].upper() + base[1:])
        self.sub.set_text(self.sub.text() or title[:50]); self.update_match()

    def pick(self):
        d = WindowPicker(self.dlg, "Choose the window for " + SIDE[self.role])
        if d.exec() and d.choice:
            w = d.choice; self.set_window(title_regex_for(w["title"], w["exe"]), w["exe"], w["title"])

    def pick_mouse(self):
        def done(hit):
            if hit:
                sp = picker.spec_for(hit); self.set_window(sp["title_regex"][0], hit["exe"], hit["title"])
            self.dlg.focus_force()
        pick_window_with_mouse(self, [self.dlg, self.dlg.parent.winfo_toplevel() if self.dlg.parent else None], done)

    def probe(self):
        f = None
        try: f = detect.find_window(self.value()["window"]) if self.value()["window"]["title_regex"] else None
        except Exception: pass
        if not f:
            d = WindowPicker(self.dlg, "Choose the window to read")
            if not (d.exec() and d.choice): return
            f = (d.choice["hwnd"], d.choice["title"])
        ProbeDialog(self.dlg, f[0], f[1], self.value(), self.apply_choice).exec()

    def apply_choice(self, what, e):
        if what == "composer": self.edit.set_text(e["name"] if e["name"] else "")
        elif what == "copy":
            self.cmode.current(1); self.c_btn.set_text(e["name"])
            if not any(c_["name"] == self.c_user.text() for c_ in (self.dlg.last_cands or [])): self.c_user.set_text("")
        elif what == "stop":
            self.stop_rx.set_text("^" + re.escape(e["name"]) + "$")
        elif what == "text": self.cmode.current(2)
        elif what == "stable": self.bmode.current(1)
        self.mode_changed()

    def value(self):
        pixel = self.bmode.current() == 0
        return {"name": self.name.text().strip() or ("Source window" if self.role == "a" else "Target window"), "subtitle": self.sub.text().strip(),
                "window": {"title_regex": [x for x in self.rx.get("1.0", "end").splitlines() if x.strip()],
                           "require_exe_contains": self.exe.text().strip(), "exclude_exe_contains": self.exe_x.text().strip()},
                "composer": {"edit_name": self.edit.text().strip()},
                "copy": {"mode": COPY_MODES[self.cmode.current()], "label": self.c_label.text().strip(), "button": self.c_btn.text().strip(),
                         "user_msg_copy": self.c_user.text().strip(), "require_after_last_user_msg": True,
                         "min_chars": int(self.c_min.value()), "block_gap_px": int(self.c_gap.value()), **self._copy_keep},
                "busy": {"method": BUSY_MODES[self.bmode.current()], "stop_button_regex": self.stop_rx.text().strip(),
                         "text_stable_polls": int(self.stable.value())},
                "pixel": {"enabled": pixel and bool(self.pix_idle.text().strip() or self.pix_busy.text().strip()),
                          "idle_ref": self.pix_idle.text().strip(), "busy_ref": self.pix_busy.text().strip()},
                "stop_text": self.stop_text.text().strip(), "ocr_banner": self.ocr.get(), "message_item_regex": self.items_rx.text().strip(),
                "hand_off": {"when": self.ho_when.get(), "note": self.ho_note.text().strip()}}


class ProfileEditor(Dlg):
    """Create or edit a profile (profiles\\<id>.json). Source / Target / Checks tabs; Save and Cancel always visible."""
    def __init__(self, parent, home, profile, is_new, cfg_path=None, saved=None):
        super().__init__(parent, "New profile" if is_new else f"Edit profile \u2014 {profile['name']}", 940, 720, 640, 460)
        self.home, self.p, self.is_new, self.last_cands, self.cfg_path, self.saved = home, profiles.normalize(profile), is_new, [], cfg_path, saved
        b = buttons_row(self.body)
        self.b_test = Button(b, "&Test this profile", self.test, tipt="Look at both windows now (read-only) and show what would be sent"); self.b_test.pack(side="left")
        Button(b, "&Save profile", self.save, kind="primary").pack(side="right")
        Button(b, "Cancel", self.reject).pack(side="right", padx=(0, px(8)))
        self.msg = lab(self.body, "", "caption", "critical", wrap=True); self.msg.pack(side="bottom", fill="x", pady=(px(4), 0))
        top = row(self.body, pady=(0, px(8)))
        lab(top, "Profile name", "body", "muted").pack(side="left", padx=(0, px(8)))
        self.name = Entry(top, self.p["name"], "Profile name", width=24); self.name.pack(side="left", fill="x", expand=True)
        lab(top, "Direction", "body", "muted").pack(side="left", padx=(px(16), px(8)))
        self.dir = Segmented(top, [("two_way", "Two-way  A \u21c4 B"), ("one_way", "One-way  A \u2192 B")], self.p["direction"], name="Direction"); self.dir.pack(side="left")
        r2 = row(self.body, pady=(0, px(4)))
        self.desc = Entry(r2, self.p["description"], "Profile description", placeholder="what this relay is for"); self.desc.pack(side="left", fill="x", expand=True)
        self.t_adv = Toggle(r2, "Show advanced options", False, lambda on: self.set_advanced(on), "Show advanced options"); self.t_adv.pack(side="left", padx=(px(12), 0))
        r3 = row(self.body, pady=(0, px(4)))
        self.t_wait = Toggle(r3, "Wait for me when I need to click something", self.p.get("wait_for_me", True), None, "Wait for me when I need to click something")
        self.t_wait.pack(side="left"); theme.tip(self.t_wait, "If CPR can't see an app finish in time, it pauses and asks you to act instead of stopping the run.")
        self.l_tested = lab(self.body, ("\u2713 " if self.p["tested"] else "\u25cb ") + profiles.tested_text(self.p), "caption", "success" if self.p["tested"] else "caution")
        self.l_tested.pack(anchor="w", pady=(0, px(8)))
        self.result_view = RehearsalView(self.body, {"a": self.p["a"]["name"], "b": self.p["b"]["name"]})
        self.tabs = ttk.Notebook(self.body); self.tabs.pack(fill="both", expand=True)
        self.forms = {}
        for r, t in (("a", "Source window (A)"), ("b", "Target window (B)")):
            sc = ScrollFrame(self.tabs); f = EndpointForm(sc.inner, self, r, self.p[r], home); f.pack(fill="x", padx=(px(4), px(12)), pady=px(8))
            self.tabs.add(sc, text=t); self.forms[r] = f; theme.follow_focus(sc)
        self.fa, self.fb = self.forms["a"], self.forms["b"]
        chk = tk.Frame(self.tabs, bg=C["bg"]); inner = tk.Frame(chk, bg=C["bg"]); inner.pack(fill="both", expand=True, padx=(px(4), px(12)), pady=px(8))
        lab(inner, "Optional checks on the text, per direction. CPR checks the first 300 characters against a pattern and stops if it doesn't match. Leave blank to allow any text.",
            "caption", "muted", wrap=True).pack(fill="x")
        g = Grid(inner)
        self.g_ab = Entry(g.f, self.p["a_to_b"]["must_match"], "Text sent A to B must match", mono=True, placeholder="blank = any text")
        self.g_ba = Entry(g.f, self.p["b_to_a"]["must_match"], "Text sent B to A must match", mono=True, placeholder="blank = any text")
        g.add("Text sent A \u2192 B must match", self.g_ab); g.add("Text sent B \u2192 A must match", self.g_ba)
        lab(inner, "Always on, for every profile: no empty text, a size limit, never the same text twice in a row, the message box must be empty, "
                   "a check for things that look like secrets, and Stop on the run bar.", "caption", "muted", wrap=True).pack(fill="x", pady=(px(8), 0))
        self.tabs.add(chk, text="Checks")
        self.set_advanced(False); self.name.focus_set()

    def set_advanced(self, on):
        self.fa.set_advanced(on); self.fb.set_advanced(on)

    def build(self):
        p = dict(self.p); p["name"] = self.name.text().strip() or "Untitled"
        p["direction"] = self.dir.get(); p["description"] = self.desc.text().strip(); p["wait_for_me"] = self.t_wait.get()
        p["a"], p["b"] = self.fa.value(), self.fb.value()
        p["a_to_b"], p["b_to_a"] = {"must_match": self.g_ab.text()}, {"must_match": self.g_ba.text()}
        if self.is_new: p["id"] = profiles.unique_id(self.home, profiles.slug(p["name"]))
        return profiles.normalize(p)

    def test(self):
        if not self.cfg_path: return
        p = self.build(); set_colour(self.msg, "caution"); self.msg.configure(text="Looking at both windows (read-only)\u2026")
        self.b_test.set_enabled(False)
        run_bg(self, lambda: read_only_check(self.cfg_path, self.home, p), self.tested)

    def tested(self, d, err):
        self.b_test.set_enabled(True); set_colour(self.msg, "critical")
        if d is None:
            self.msg.configure(text="Couldn't check: " + err); return
        self.msg.configure(text=""); self.result_view.set_names(d["names"]); self.result_view.show_data(d["rehearsal"])
        if not self.result_view.winfo_manager(): self.result_view.pack(side="bottom", fill="x", pady=(px(8), 0), before=self.msg)

    def save(self):
        p = self.build(); errs = profiles.validate(p)
        if errs:
            set_colour(self.msg, "critical"); self.msg.configure(text="Can't save yet: " + "; ".join(errs)); return
        profiles.save(self.home, p)
        if self.saved: self.saved(p["id"])
        self.accept(True)


# ------------------------------------------------------------------ Safety check (before every Live start)
class TargetCheck(Dlg):
    """Shows exactly which windows will get text before a Live run: full titles, programs, other matching windows
    (you must choose when there are several), message boxes, the next text, the checks, and the stop key.
    The start button is enabled only when everything needed is confirmed. .pins holds the chosen windows."""
    def __init__(self, parent, cfg_path, home, profile, mode, max_rounds, stop_status, cfg, ask=False):
        verb = "Start Live (ask before each paste)" if ask else "Start Live"
        super().__init__(parent, f"Safety check \u2014 {verb}", 980, 700, 640, 460)
        self.cfg_path, self.home, self.profile, self.mode, self.pins, self.hits, self.ask = cfg_path, home, profile, mode, {}, {}, ask
        self.outline = picker.Outline(self)
        lab(self.body, "Check where the text will go", "h1").pack(anchor="w")
        nm = lambda r: (profile[r].get("label") or "").strip() or profile[r]["name"]
        sk = hotkeys.label(hotkeys.keys_from_cfg(cfg)["stop"])
        plain = [(f"Text will go back and forth between {nm('a')} and {nm('b')}." if profile.get("direction") == "two_way"
                  else f"Text will go from {nm('a')} into {nm('b')}."),
                 "CPR will ask before each paste and each Enter." if ask else "CPR pastes and presses Enter by itself until the round limit.",
                 f"Stop any time with {sk} or the red Stop button. Nothing has been sent yet."]
        for i, t in enumerate(plain):
            lab(self.body, t, "h2" if i == 0 else "body", wrap=True).pack(fill="x", pady=(px(6) if i == 0 else px(2), 0))
        tk.Frame(self.body, height=px(8), bg=C["bg"]).pack()
        b = buttons_row(self.body)
        Button(b, "Check &again", self.refresh).pack(side="left")
        self.ok = Button(b, verb, self.go, kind="primary"); self.ok.pack(side="right")
        self.cancel = Button(b, "Cancel", self.reject); self.cancel.pack(side="right", padx=(0, px(8)))
        # pinned above the buttons: the "To start: ..." line and the switches it asks for, so they're never below the fold
        s = cfg["safety"]; tested = profiles.is_tested(profile)
        self.ack_untested = Toggle(self.body, "This profile hasn't passed a test run with Ask me before each paste. I want to run it without asking anyway.", False,
                                   lambda v: self.validate(), "Run an untested profile without asking")
        self.ack_stop = Toggle(self.body, "I'll use the Stop button on the run bar to stop.", False, lambda v: self.validate(), "Use the run bar Stop button")
        self.ack_shown = {"untested": (not ask) and not tested, "stop": not stop_status[0]}
        if self.ack_shown["stop"]: self.ack_stop.pack(side="bottom", anchor="w")
        if self.ack_shown["untested"]: self.ack_untested.pack(side="bottom", anchor="w")
        self.msg = lab(self.body, "Looking at both windows (read-only)\u2026", "caption", "muted", wrap=True); self.msg.pack(side="bottom", fill="x", pady=(px(8), px(4)))
        sc = ScrollFrame(self.body); sc.pack(fill="both", expand=True); host = sc.inner
        theme.section_header(host, "Details").pack(fill="x", pady=(0, px(8)), padx=(0, px(8)))
        self.choosers = {}
        for r in ("a", "b"):
            rw = row(host, pady=(0, px(8)))
            letter = ({"a": "B", "b": "A"} if profile.get("_swapped") else {"a": "A", "b": "B"})[r]
            lab(rw, f"{profile[r]['name']} ({letter}, {'sends' if r == 'a' else 'receives'}):", "caption", "muted").pack(side="left", padx=(0, px(8)))
            Button(rw, "Show on screen", lambda rr=r: self.outline_side(rr), tipt="Outline this window on screen").pack(side="right", padx=(px(8), px(8)))
            cbx = Combo(rw, [], 0, f"{SIDE[r]} window", 40); cbx.pack(side="left", fill="x", expand=True)
            cbx.bind("<<ComboboxSelected>>", lambda e: self.validate()); self.choosers[r] = cbx; cbx.data = []
        self.view = RehearsalView(host, {"a": profile["a"]["name"], "b": profile["b"]["name"]}); self.view.pack(fill="x", padx=(0, px(8)))
        pv = cfg.get("privacy", {}); keys = hotkeys.keys_from_cfg(cfg)
        ab, ba = profile["a_to_b"]["must_match"] or "any text", profile["b_to_a"]["must_match"] or "any text"
        summary = [f"Mode: {'Live, asking before each paste and each Enter' if ask else 'Live (automatic)'}  \u00b7  up to {max_rounds} round{'s' if max_rounds != 1 else ''}",
                   f"Checks: A\u2192B must match {ab!s}" + (f"  \u00b7  B\u2192A must match {ba!s}" if profile["direction"] == "two_way" else "")
                   + f"  \u00b7  at most {s['max_chars']:,} characters  \u00b7  never the same text twice"
                   + ("  \u00b7  secrets check on" if s.get("sensitive_guard", True) else "  \u00b7  secrets check OFF"),
                   ("Each text is saved in logs\\rounds (kept %s days)" % pv.get("keep_days", 30)) if pv.get("save_full_text", True) else "Texts are not saved to disk",
                   "Your clipboard is put back afterwards" if pv.get("restore_clipboard", True) else "Your clipboard is not restored",
                   ("If an app doesn't finish in time, CPR waits for you (Continue on the run bar) instead of stopping" if profile.get("wait_for_me", True)
                    else "If an app doesn't finish in time, the run stops"),
                   f"Pause any time with {hotkeys.label(keys['pause']) or 'the run bar'}: use your windows, then press Continue ({hotkeys.label(keys['confirm']) or 'run bar'})",
                   (f"Stop key {hotkeys.label(keys['stop'])}: ready while running" if stop_status[0] else
                    f"\u26a0 Stop key {hotkeys.label(keys['stop'])} is NOT available ({stop_status[1]}). Use the Stop button on the run bar.")]
        if not ask and s.get("pause_on_user_activity", True):
            summary.append("CPR waits while you are typing or using the mouse, and types only when you stop for 2 seconds")
        lab(host, "\n".join("\u2022 " + x for x in summary), "caption", wrap=True).pack(fill="x", pady=(px(8), 0), padx=(0, px(8)))
        self.ok.set_enabled(False); self.cancel.focus_set(); theme.follow_focus(sc)
        self.bind("<Return>", lambda e: self.reject() if self.focus_get() is self.cancel else None)
        self.refresh()

    def refresh(self):
        self.ok.set_enabled(False); self.msg.configure(text="Looking at both windows (read-only)\u2026")
        run_bg(self, lambda: read_only_check(self.cfg_path, self.home, self.profile), self.loaded)

    def loaded(self, d, err):
        if d is None:
            self.msg.configure(text="Couldn't check the windows: " + err); return
        self.hits = d["hits"]; self.view.show_data(d["rehearsal"])
        for r, cbx in self.choosers.items():
            hs = self.hits.get(r, []); items, data = [], []
            if len(hs) > 1:
                items.append(f"\u2014 choose one of {len(hs)} matching windows \u2014"); data.append(None)
            for h in hs:
                items.append(f"\u201c{h['title']}\u201d  \u00b7  {os.path.basename(h['exe']) or '?'}"); data.append(h)
            if not hs: items.append("(no matching window is open)"); data.append(None)
            cbx.configure(values=items); cbx.current(0); cbx.data = data
        self.validate()

    def chosen(self, r):
        cbx = self.choosers[r]; i = cbx.current()
        return cbx.data[i] if 0 <= i < len(cbx.data) else None

    def problems(self):
        probs = []
        for r in self.choosers:
            if self.chosen(r) is None:
                probs.append(f"choose the {SIDE[r].lower()}" if len(self.hits.get(r, [])) > 1 else f"{SIDE[r]} isn't open")
        a, b = self.chosen("a"), self.chosen("b")
        if a and b and a["hwnd"] == b["hwnd"]:
            probs.append("source and target are the same window")
        if self.ack_shown["untested"] and not self.ack_untested.get(): probs.append("turn on the untested-profile switch")
        if self.ack_shown["stop"] and not self.ack_stop.get(): probs.append("turn on the Stop button switch")
        return probs

    def validate(self):
        probs = self.problems()
        self.ok.set_enabled(not probs); set_colour(self.msg, "caution" if probs else "success")
        self.msg.configure(text=("\u26a0 To start: " + "; ".join(probs) + ".") if probs else "\u2713 Ready. Nothing is sent until you press the start button.")

    def outline_side(self, r):
        h = self.chosen(r)
        rect = detect.window_rect(h["hwnd"]) if h else None
        if rect: self.outline.show_rect(rect, 2500)

    def go(self):
        if self.problems(): return
        self.pins = {r: dict(hwnd=self.chosen(r)["hwnd"], title=self.chosen(r)["title"], exe=self.chosen(r)["exe"]) for r in self.choosers}
        self.accept(True)

    def on_close(self):
        self.outline.hide()


# ------------------------------------------------------------------ setup guide
def suggest(hwnd):
    """Read one window (read-only) and suggest message box / copy mode / finished detection. -> (endpoint dict, plain notes)."""
    items = uia.snapshot(hwnd, 0)
    if len(items) < 20:
        import time; time.sleep(2.5); items = uia.snapshot(hwnd, 0)
    cands = uia.probe(items); notes, ep = [], {"composer": {"edit_name": ""}, "copy": {}, "busy": {"method": "text_stable", "stop_button_regex": profiles.STOP_RE}}
    boxes = [c_ for c_ in cands if c_["role"] == "message box"]
    if boxes:
        nm = boxes[-1]["name"]; ep["composer"]["edit_name"] = nm if nm and len(nm) < 60 else ""
        notes.append("\u2713 Found a message box" + (f" called \u201c{nm[:40]}\u201d" if ep["composer"]["edit_name"] else ""))
    else:
        notes.append("\u2717 No message box found yet \u2014 open a conversation in this window, then check again")
    copies = [c_["name"] for c_ in cands if c_["role"] == "copy button" and c_["name"]]
    if copies:
        name = max(set(copies), key=copies.count); ep["copy"] = {"mode": "last_button", "button": name}
        notes.append(f"\u2713 Replies have a \u201c{name[:30]}\u201d button \u2014 CPR will use the last one")
    else:
        ep["copy"] = {"mode": "last_text"}; notes.append("\u2713 No Copy buttons \u2014 CPR will read the last message text directly")
    notes.append("\u2713 Finished = the text stops changing for a few checks (works with most apps)")
    return ep, notes


class FirstRunGuide(Dlg):
    """Five short steps: what CPR does, pick the source, pick the target, look at both, save + Dry-run."""
    def __init__(self, parent, home, stop_status, cfg_path):
        super().__init__(parent, f"Welcome to {APP_NAME}", 900, 640, 640, 460); self.home, self.cfg_path, self.made, self.win = home, cfg_path, None, {}
        self.eps = {"a": {}, "b": {}}
        b = buttons_row(self.body)
        self.b_skip = Button(b, "Skip for now", self.reject); self.b_skip.pack(side="left")
        self.b_next = Button(b, "Next", self.next, kind="primary"); self.b_next.pack(side="right")
        self.b_back = Button(b, "Back", self.back); self.b_back.pack(side="right", padx=(0, px(8)))
        self.l_step = lab(self.body, "", "caption", "muted"); self.l_step.pack(anchor="w", pady=(0, px(8)))
        self.pages = []
        # 1 welcome
        w = tk.Frame(self.body, bg=C["bg"]); hd = row(w, pady=(0, px(8)))
        tk.Label(hd, image=theme.logo_image(self, px(64)), bg=C["bg"], bd=0).pack(side="left", padx=(0, px(16)))
        lab(hd, f"{APP_NAME} copies the finished text from one window and pastes it into another", "h1", wrap=True).pack(side="left", fill="x", expand=True)
        lab(w, "\u2022 You choose two windows: a Source (A) and a Target (B). Two-way profiles also send the reply back.\n"
               "\u2022 It waits until the app has finished, takes the text, pastes it into the other window's message box and presses Enter.\n"
               "\u2022 Dry-run never sends anything. Live runs by itself; turn on Ask me before each paste to confirm every paste and Enter.\n"
               "\u2022 When an app needs you to click something, CPR waits for you and goes on when you press Continue.\n"
               "\u2022 It refuses to paste over text you are typing, never sends the same text twice in a row, and stops when unsure.\n"
               "\u2022 It doesn't read your screen for anything except these two windows, and nothing leaves your PC.", "body", wrap=True).pack(fill="x")
        keys = hotkeys.keys_from_cfg(json.load(open(cfg_path, encoding="utf-8"))) if cfg_path and os.path.exists(cfg_path) else {"stop": "F9"}
        lab(w, (f"\u2713 Stop key {hotkeys.label(keys['stop'])} is available. It works only while a run is active, in any app."
                if stop_status[0] else f"\u26a0 Stop key {hotkeys.label(keys['stop'])} isn't available ({stop_status[1]}). "
                "You can change it in Settings; the floating run bar always has a Stop button."), "body", "success" if stop_status[0] else "caution", wrap=True).pack(fill="x", pady=(px(12), 0))
        self.pages.append(w)
        # 2/3 pick windows
        self.tables = {}
        for r in ("a", "b"):
            w = tk.Frame(self.body, bg=C["bg"])
            lab(w, ("Which window has the text you want to send? (Source, A)" if r == "a" else "Which window should receive it? (Target, B)"), "h1", wrap=True).pack(fill="x")
            lab(w, "Open the app and the conversation first, then choose it in the list, or use Pick with mouse (optional) and click it.", "caption", "muted", wrap=True).pack(fill="x", pady=(px(4), px(8)))
            pr = row(w, pady=(0, px(8)))
            Button(pr, "\u271b  Pick with &mouse", lambda rr=r: self.pick_mouse(rr), kind="primary", name=f"Pick the {SIDE[r].lower()} with the mouse").pack(side="left")
            t = WindowTable(w, lambda _w, rr=r: self.next()); t.pack(fill="both", expand=True); self.tables[r] = t
            self.pages.append(w)
        # 4 look
        w = tk.Frame(self.body, bg=C["bg"])
        lab(w, "Here's what CPR found (it only read the windows)", "h1", wrap=True).pack(fill="x")
        dr = row(w, pady=px(8)); lab(dr, "Direction", "body", "muted").pack(side="left", padx=(0, px(8)))
        self.dir = Segmented(dr, [("two_way", "Two-way  A \u21c4 B"), ("one_way", "One-way  A \u2192 B")], "two_way", name="Direction"); self.dir.pack(side="left")
        self.l_found = lab(w, "", "body", wrap=True); self.l_found.pack(fill="x")
        Button(w, "Check &again", self.look).pack(anchor="w", pady=(px(8), 0)); self.pages.append(w)
        # 5 save
        w = tk.Frame(self.body, bg=C["bg"])
        lab(w, "Name this relay and save it", "h1").pack(anchor="w")
        self.e_name = Entry(w, "My relay", "Profile name"); self.e_name.pack(fill="x", pady=px(8))
        lab(w, "Next, CPR runs a Dry-run: it watches both windows and shows the text it would send, without sending anything. "
               "When that looks right, choose Live with Ask me before each paste on and confirm one round. After a good round the profile is marked Tested; "
               "then you can turn Ask off and let it run by itself.", "body", wrap=True).pack(fill="x")
        self.l_err = lab(w, "", "caption", "critical", wrap=True); self.l_err.pack(fill="x"); self.pages.append(w)
        self.cur = -1; self.show_step(0); self.b_next.focus_set()

    def show_step(self, i):
        if 0 <= self.cur < len(self.pages): self.pages[self.cur].pack_forget()
        self.cur = i; self.pages[i].pack(fill="both", expand=True); n = len(self.pages)
        self.l_step.configure(text=f"Step {i + 1} of {n}"); self.b_back.set_enabled(i > 0)
        self.b_next.set_text({0: "Start", n - 1: "Save and run a Dry-run"}.get(i, "Next"))
        if i in (1, 2): self.tables["a" if i == 1 else "b"].tbl.focus_set()
        if i == 3: self.look()

    def back(self): self.show_step(max(0, self.cur - 1))

    def next(self):
        i = self.cur
        if i in (1, 2):
            r = "a" if i == 1 else "b"; w = self.tables[r].current()
            if not w: return
            if r == "b" and self.win.get("a") and self.win["a"]["hwnd"] == w["hwnd"]:
                self.l_step.configure(text="Choose a different window than the source."); return
            self.win[r] = w
        if i == len(self.pages) - 1:
            return self.save()
        self.show_step(i + 1)

    def pick_mouse(self, r):
        def done(hit):
            if hit:
                if r == "b" and self.win.get("a") and self.win["a"]["hwnd"] == hit["hwnd"]:
                    self.l_step.configure(text="Choose a different window than the source.")
                else:
                    self.win[r] = dict(hit, size=(0, 0), exact=True); self.show_step(self.cur + 1)
            self.focus_force()
        pick_window_with_mouse(self, [self, self.parent.winfo_toplevel() if self.parent else None], done)

    def look(self):
        self.l_found.configure(text="Reading both windows\u2026 (a few seconds; nothing is clicked)")
        wins = dict(self.win)
        run_bg(self, lambda: {r: suggest(wins[r]["hwnd"]) for r in ("a", "b") if r in wins}, self.looked)

    def looked(self, d, err):
        if d is None:
            self.l_found.configure(text="Couldn't read the windows: " + err); return
        out = []
        for r in ("a", "b"):
            if r not in d: continue
            ep, notes = d[r]; self.eps[r] = ep
            out.append(f"{SIDE[r]} \u2014 \u201c{self.win[r]['title'][:60]}\u201d\n" + "\n".join(notes))
        self.l_found.configure(text="\n\n".join(out))

    def save(self):
        name = self.e_name.text().strip() or "My relay"
        def ep_for(r):
            w = self.win[r]; base = os.path.splitext(os.path.basename(w["exe"]))[0] or ("Source" if r == "a" else "Target")
            win = picker.spec_for(w) if w.get("exact") else {"title_regex": [title_regex_for(w["title"], w["exe"])], "require_exe_contains": os.path.basename(w["exe"])}
            return profiles.merge({"name": base[:1].upper() + base[1:], "subtitle": w["title"][:50], "window": win}, self.eps.get(r, {}))
        pid = profiles.LOCAL_ID if not os.path.exists(profiles.path_for(self.home, profiles.LOCAL_ID)) else profiles.unique_id(self.home, profiles.slug(name))
        p = profiles.normalize({"id": pid, "name": name, "direction": self.dir.get(),
                                "description": "Made with the setup guide.", "a": ep_for("a"), "b": ep_for("b")})
        errs = profiles.validate(p)
        if errs:
            self.l_err.configure(text="; ".join(errs)); return
        profiles.save(self.home, p); self.made = pid; self.accept(True)


# ------------------------------------------------------------------ saved connections
class ConnectionsDialog(Dlg):
    """Saved connections: name, apps, direction, last use, tested status, and whether their windows are open now
    (checked read-only when the list opens). Open never starts anything; the home screen rechecks the windows."""
    FLOW = {"a_to_b": "A \u2192 B", "b_to_a": "B \u2192 A", "two_way": "A \u21c4 B"}

    def __init__(self, parent, home, current, win):
        super().__init__(parent, "Saved connections", 900, 520, 640, 400); self.home, self.pick, self.win = home, None, win
        lab(self.body, "Saved connections", "h1").pack(anchor="w")
        lab(self.body, "Opening a connection only selects it: CPR checks its windows again and nothing starts by itself. "
                       "Saving a connection never authorizes Live.", "caption", "muted", wrap=True).pack(fill="x", pady=(px(4), px(8)))
        b = buttons_row(self.body)
        self.b_open = Button(b, "Open", self.open_sel, kind="primary", icon="folder"); self.b_open.pack(side="right")
        Button(b, "Close", self.reject).pack(side="right", padx=(0, px(8)))
        for icon, txt, nm, fn in (("plus", "New", "New connection", self.new), ("copy", "Duplicate", "Duplicate", lambda: self.act(win.dup_profile)),
                                  (None, "Rename\u2026", "Rename", lambda: self.act(win.rename_profile)),
                                  (None, "Remove\u2026", "Remove (moved to profiles\\.deleted, recoverable)", lambda: self.act(win.delete_profile)),
                                  (None, "Import\u2026", "Import a connection file", lambda: self.act(win.import_profile, select=False)),
                                  (None, "Export\u2026", "Export the selected connection", lambda: self.act(win.export_profile, select=True))):
            Button(b, txt, fn, icon=icon, name=nm, tipt=nm, pad=(8, 4)).pack(side="left", padx=(0, px(6)))
        box = tk.Frame(self.body, bg=C["line"]); box.pack(fill="both", expand=True)
        cols = (("name", "Name", 190), ("apps", "Apps", 180), ("flow", "Direction", 80), ("last", "Last use", 130), ("tested", "Tested", 120), ("ready", "Now", 130))
        self.tbl = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for c, t, w in cols:
            self.tbl.heading(c, text=t, anchor="w"); self.tbl.column(c, width=px(w), anchor="w", stretch=(c == "name"))
        self.tbl.pack(fill="both", expand=True, padx=1, pady=1); self.tbl.a11y = "Saved connections"
        self.tbl.bind("<Double-1>", lambda e: self.open_sel()); self.tbl.bind("<Return>", lambda e: self.open_sel())
        self.fill(current); self.tbl.focus_set()

    def fill(self, select=None):
        self.tbl.delete(*self.tbl.get_children()); self.rows = connection_rows(self.home)
        for r in self.rows:
            self.tbl.insert("", "end", iid=r["id"], values=(r["name"], r["apps"], self.FLOW.get(r["flow"], "?"), r["last"], r["tested"], "checking\u2026"))
        if select in self.tbl.get_children(): self.tbl.selection_set(select); self.tbl.focus(select)
        rows = [r for r in self.rows if r.get("profile")]

        def work():
            import connection
            return {r["id"]: connection.readiness(r["profile"])[0] for r in rows}

        def done(res, err):
            for iid, words in (res or {}).items():
                if self.tbl.exists(iid): self.tbl.set(iid, "ready", words)
        run_bg(self, work, done)

    def selected(self):
        s = self.tbl.selection(); return s[0] if s else None

    def open_sel(self):
        if self.selected(): self.pick = self.selected(); self.accept(True)

    def new(self):
        self.win.new_profile(); self.pick = self.win.profile["id"]; self.accept(True)

    def act(self, fn, select=True):
        sid = self.selected()
        if select and sid and sid != self.win.profile["id"]:
            self.win.reload_profiles(sid); self.win.profile_changed()
        fn(); self.fill(self.win.profile["id"])


def connection_rows(home):
    import connection
    return connection.saved_list(home)


# ------------------------------------------------------------------ About / help
class AboutDialog(Dlg):
    def __init__(self, parent, home, key_status):
        super().__init__(parent, f"About {APP_NAME}", 720, 620, 560, 420); self.home = home
        b = buttons_row(self.body)
        cl = Button(b, "Close", lambda: self.accept(True), kind="primary"); cl.pack(side="right")
        Button(b, "Open guides &folder", lambda: open_help(home, ""), tipt="The docs folder next to CPR, or the online guides if it isn't there").pack(side="left")
        Button(b, "&User guide", lambda: open_help(home, "USER_GUIDE.md")).pack(side="left", padx=(px(8), 0))
        Button(b, "&Troubleshooting", lambda: open_help(home, "TROUBLESHOOTING.md")).pack(side="left", padx=(px(8), 0))
        sc = ScrollFrame(self.body); sc.pack(fill="both", expand=True); v = sc.inner
        hd = row(v, pady=(0, px(8)))
        tk.Label(hd, image=theme.logo_image(self, px(64)), bg=C["bg"], bd=0).pack(side="left", padx=(0, px(16)))
        tv = tk.Frame(hd, bg=C["bg"]); tv.pack(side="left", fill="x", expand=True)
        lab(tv, APP_TITLE, "h1").pack(anchor="w")
        lab(tv, f"Version {__version__}  \u00b7  Copyright \u00a9 2026 Chris Monoxide. Apache License 2.0.", "caption", "muted").pack(anchor="w", pady=(px(4), 0))
        lab(v, f"{APP_LONG} watches two windows and relays the finished text between them. Everything stays on this PC.", "body", wrap=True).pack(fill="x")
        theme.section_header(v, "Keyboard").pack(fill="x", pady=(px(12), px(4)))
        rows_ = [("F1", "this window"), ("Ctrl+Tab / Ctrl+1\u20133", "switch tabs"), ("Alt + underlined letter", "press that button"),
                 ("Tab / Shift+Tab", "move between controls (the yellow ring shows where you are)"), ("Space", "press a button, turn a switch On / Off"),
                 ("Left / Right", "change a segmented choice"), ("Ctrl+Enter", "Start (Live opens the Safety check first)"), ("Esc", "close a dialog / cancel a mouse pick")]
        rows_ += [(hotkeys.label(st.get("spec", "")) or "-", f"{name} key: " + ("ready" if st.get("ok") else st.get("error", "off")))
                  for name, st in key_status.items() if not name.startswith("_")]
        g = tk.Frame(v, bg=C["bg"]); g.pack(fill="x"); g.columnconfigure(1, weight=1)
        for i, (k, t) in enumerate(rows_):
            lab(g, k, "mono").grid(row=i, column=0, sticky="w", padx=(0, px(16)), pady=1); lab(g, t, "caption").grid(row=i, column=1, sticky="w", pady=1)
        theme.section_header(v, "Files").pack(fill="x", pady=(px(12), px(4)))
        lab(v, f"Data folder: {home}\nProfiles: {os.path.join(home, 'profiles')}\nLogs and saved texts: {os.path.join(home, 'logs')}", "mono", wrap=True).pack(fill="x")
        ug, local = help_target(home, "USER_GUIDE.md")
        lab(v, ("Guides: the docs folder next to CPR (USER_GUIDE.md, TROUBLESHOOTING.md)." if local else
                "Guides: the docs folder isn't next to CPR, so the buttons below open the online guides."), "caption", "muted", wrap=True).pack(fill="x", pady=(px(8), 0))
        cl.focus_set()
