"""Connection controller: the thin layer between the home screen and the existing parts.

A connection is two windows (App A, App B) and a direction. Underneath it is an ordinary profile (profiles.py);
choosing windows writes the profile, discovery reuses UI Automation reads (uia.snapshot / uia.probe, the same reads
the setup guide and Find parts use), the preview is the engine's Dry-run, and Live still goes through the Target
check and the engine's guards. Nothing here clicks, types, pastes or sends, and nothing here starts a run.

The functions are plain Python (no Tk) so the smoke tests can drive them: discover() reads one window, needs() says
what each side must have for a direction, side_status() / overall() / primary() turn observations into the state
and the one next action shown on the home screen. A result is only applied to the window it was read from
(Pending tracks a generation number per side, so a slow read for a window you have since replaced is dropped)."""
import os
import profiles

FLOW_TEXT = {"a_to_b": "One-way: A to B", "b_to_a": "One-way: B to A", "two_way": "Two-way: A to B and back"}
FLOW_ICON = {"a_to_b": "a_to_b", "b_to_a": "b_to_a", "two_way": "two_way"}

# state -> (icon, colour role, words). Icons always sit next to the words; colour only repeats them.
STATES = {
    "none": ("idle", "muted", "No windows chosen yet"),
    "discovering": ("busy", "text", "Reading the windows (read-only)\u2026"),
    "unresolved": ("question", "caution", "Needs your choice"),
    "missing": ("cross", "critical", "A window isn't open"),
    "ready": ("preview", "text", "Ready for a preview (nothing checked by a run yet)"),
    "previewed": ("check", "success", "Preview done \u2014 nothing was sent"),
    "preview_failed": ("warn", "caution", "Preview couldn't confirm everything"),
    "awaiting_auth": ("warn", "caution", "Waiting for your OK in the Safety check"),
    "running": ("play", "text", "Running"),
    "waiting_user": ("question", "caution", "Waiting for you"),
    "paused": ("pause", "caution", "Paused"),
    "stopping": ("stop", "caution", "Stop requested \u2014 finishing the current check"),
    "stopped": ("stop", "text", "Stopped"),
    "failed": ("cross", "critical", "Stopped with a problem"),
    "stale": ("refresh", "caution", "Changed since the last check \u2014 check again"),
}

# one side -> (icon, colour, words)
SIDE = {
    "none": ("idle", "muted", "Not picked yet"),
    "discovering": ("busy", "text", "Looking\u2026 (read-only)"),
    "ready": ("check", "success", "Ready"),
    "unresolved": ("question", "caution", "Pick which chat box"),
    "missing": ("cross", "critical", "Not open"),
    "multi": ("question", "caution", "Several windows match"),
    "failed": ("cross", "critical", "Couldn't read this window"),
    "unchecked": ("idle", "muted", "Not checked yet"),
}


def app_name(exe, fallback="App"):
    b = os.path.splitext(os.path.basename(exe or ""))[0]
    return (b[:1].upper() + b[1:]) if b else fallback


def needs(role, flow):
    """What a side must have: 'send' = a message box (text goes in), 'read' = finished text to take."""
    if flow == "two_way": return {"send", "read"}
    src = "a" if flow == "a_to_b" else "b"
    return {"read"} if role == src else {"send"}


def suggest_name(a_app, b_app, flow):
    return {"a_to_b": f"{a_app} to {b_app}", "b_to_a": f"{b_app} to {a_app}"}.get(flow, f"{a_app} and {b_app} (two-way)")


def read_window(hwnd):
    """Read-only UI Automation snapshot (retries once: some apps build their tree after the first query)."""
    import time, uia
    items = uia.snapshot(hwnd, 0)
    if len(items) < 20:
        time.sleep(2.0); items = uia.snapshot(hwnd, 0)
    return items


def busy_for(reads):
    """How CPR tells this side is working. A side CPR reads from waits until its text stops changing; a side that only
    receives is checked for a visible Stop button (one look, no history needed) so a quiet window counts as idle."""
    return {"method": "text_stable" if reads else "pixel", "stop_button_regex": profiles.STOP_RE}


def discover(hwnd, old_ep=None, same_app=False, items=None, reads=True):
    """Read one window and work out the message box, how to take finished text and how to tell it's finished.
    Returns dict(ep, notes, boxes, choice, error): choice is None, or what the user must decide:
      {"kind": "composer", "options": [names...]}   several differently named message boxes
      {"kind": "composer_same", "count": n}          several message boxes that look the same (CPR would use the last)
    For the same app as before (same_app), the saved settings are kept and only checked."""
    import uia
    items = read_window(hwnd) if items is None else items
    cands = uia.probe(items)
    boxes = [c for c in cands if c["role"] == "message box"]
    names = []
    for b in boxes:
        if b["name"] not in names: names.append(b["name"])
    notes, choice = [], None
    if same_app and old_ep and old_ep.get("composer", {}).get("edit_name") is not None:
        ep = {k: old_ep[k] for k in ("composer", "copy", "busy") if k in old_ep}
        nm = ep["composer"].get("edit_name", "")
        found = uia.find_edit(items, nm) is not None
        notes.append(("check", "Saved chat box found") if found else ("warn", "The saved chat box isn't in this window right now"))
        boxes_ok = found
    else:
        ep = {"composer": {"edit_name": ""}, "copy": {}, "busy": busy_for(reads)}
        boxes_ok = bool(boxes)
        if len(names) > 1:
            choice = {"kind": "composer", "options": names}
        elif len(boxes) > 1:
            choice = {"kind": "composer_same", "count": len(boxes)}
            ep["composer"]["edit_name"] = names[0] if names and names[0] and len(names[0]) < 60 else ""
        elif boxes:
            nm = boxes[0]["name"]; ep["composer"]["edit_name"] = nm if nm and len(nm) < 60 else ""
        if boxes and not choice:
            notes.append(("check", "Chat box found" + (f": \u201c{ep['composer']['edit_name'][:30]}\u201d" if ep["composer"]["edit_name"] else "")))
        elif not boxes:
            notes.append(("cross", "No chat box found \u2014 open a conversation in this window, then recheck"))
        copies = [c["name"] for c in cands if c["role"] == "copy button" and c["name"]]
        if copies:
            name = max(set(copies), key=copies.count); ep["copy"] = {"mode": "last_button", "button": name}
            notes.append(("check", f"Finished text: the last \u201c{name[:24]}\u201d button"))
        else:
            ep["copy"] = {"mode": "last_text"}; notes.append(("check", "Finished text: read directly from the window"))
        notes.append(("check", "Finished = the text stops changing" if reads else "Busy = its Stop button is showing"))
    edit = uia.find_edit(items, ep["composer"].get("edit_name", "")) if boxes_ok else None
    txt, why = uia.last_text(items, edit, profiles.merge(profiles.EP_DEFAULTS["copy"], ep.get("copy", {})))
    notes.append(("check", f"Readable text now: {len(txt):,} characters") if txt else ("idle", f"No finished text to read right now ({why})"))
    import detect
    box = (edit.rect.left, edit.rect.top, edit.rect.right, edit.rect.bottom) if edit is not None else None
    return dict(ep=ep, notes=notes, boxes=len(boxes), has_box=boxes_ok, choice=choice, readable=bool(txt), n_items=len(items),
                hwnd=hwnd, win_rect=detect.window_rect(hwnd), box=box, cands=[(b["name"], tuple(b["rect"])) for b in boxes])


def box_marks(d):
    """Where to outline the message box(es) of one discovery result while a connection is set up:
    [(rect, dashed)] in screen pixels as read. A pending choice outlines every candidate dashed; otherwise the box CPR
    will use (the last one with the chosen name, as find_edit picks it) is outlined solid."""
    if not isinstance(d, dict) or not d.get("hwnd") or not d.get("win_rect"):
        return []
    cands = d.get("cands") or []
    if d.get("choice") and d["choice"].get("kind") == "composer":
        return [(r, True) for _, r in cands]
    name = ((d.get("ep") or {}).get("composer") or {}).get("edit_name", "")
    pick = [r for n, r in cands if not name or n.strip().lower() == name.strip().lower()]
    if pick:
        others = [(r, True) for _, r in cands if r != pick[-1]] if d.get("choice") else []   # "use the bottom one": the rest dashed
        return others + [(pick[-1], False)]
    return [(tuple(d["box"]), False)] if d.get("box") else []


def side_status(chosen, info, hits=None, flow="two_way", role="a"):
    """chosen: a window is set for this side; info: the last discovery dict for it (None = not read), or the string
    'discovering'; hits: matching windows found now (None = not looked)."""
    if not chosen: return "none"
    if hits is not None and len(hits) == 0: return "missing"
    if hits is not None and len(hits) > 1: return "multi"
    if info == "discovering": return "discovering"
    if not info: return "unchecked"
    if info.get("error"): return "failed"
    nd = needs(role, flow)
    if "send" in nd and (info.get("choice") or not info.get("has_box")): return "unresolved"
    return "ready"


def overall(sa, sb, previewed=False, preview_ok=True, stale=False):
    for s, k in (("none", "none"), ("discovering", "discovering"), ("missing", "missing"), ("multi", "unresolved"),
                 ("unresolved", "unresolved"), ("failed", "unresolved")):
        if s in (sa, sb): return k
    if stale: return "stale"
    if previewed: return "previewed" if preview_ok else "preview_failed"
    return "ready"


def primary(state, sa, sb, mode, ask, running=False):
    """The one next action: (key, words, icon, enabled). Live words always say Live; Preview words always say Dry-run."""
    live = "Start Live (ask before each paste)\u2026" if ask else "Start Live\u2026"
    if running: return ("running", "Running\u2026", "play", False)
    if sa == "none": return ("pick_a", "Pick App A", "pick", True)
    if sb == "none": return ("pick_b", "Pick App B", "pick", True)
    if state == "discovering": return ("wait", "Looking\u2026", "refresh", False)
    if state == "missing": return ("recheck", "Look again", "refresh", True)
    if state in ("unresolved",): return ("resolve", "Pick which window above", "pick", False)
    if state in ("previewed",): return ("go_live", live, "play", True)
    return ("preview", "Preview (Dry-run)", "preview", True)


def action_hint(key, sa, sb):
    """Explain a disabled next action using the same observed side states."""
    if key == "wait":
        return "Wait a moment: CPR is looking at the windows (read-only)."
    if key != "resolve":
        return ""
    for state, pattern in (
        ("multi", "Several windows match {side}. Pick one on its card."),
        ("unresolved", "Pick the chat box for {side} on its card."),
        ("failed", "Make sure {side} is open, then press Look again."),
    ):
        for side, observed in (("App A", sa), ("App B", sb)):
            if observed == state:
                return pattern.format(side=side)
    return "Review the connection before continuing."


def preview_headline(ok, count):
    """Put the outcome first and always distinguish a Dry-run from sending."""
    outcome = "Connection checks passed" if ok else f"{count} item{'s' if count != 1 else ''} to resolve"
    return outcome + " (Dry-run: nothing sent)"


ELEVATED_TEXT = ("runs as administrator, so CPR can't read or control it. Run CPR as administrator too, "
                 "or run that app normally.")


def elevation_blocks(d):
    """True when the window runs elevated (admin) but CPR does not: Windows would block CPR's reads and input."""
    return bool(d.get("elevated")) and not d.get("self_elevated")


def preview_report(headline, unresolved, from_block, into_block, body, version, when):
    """The text saved by 'Save report': the same words the Preview shows, with a short header. Hidden text stays hidden
    because the caller passes only what the screen shows."""
    parts = [f"Copy-Paste Relay {version} preview report", when, "", headline]
    if unresolved:
        parts.append("Unresolved: " + unresolved)
    parts += [from_block, into_block, body]
    return "\n".join(p for p in parts if p is not None).rstrip() + "\n"


def preview_ok(reh, flow):
    """Did the Dry-run rehearsal establish what Live needs? -> (ok, [unresolved items])."""
    probs = []
    for role in ("a", "b"):
        d = (reh or {}).get(role) or {}
        if not d.get("found"): probs.append(f"{role.upper()}: window not found"); continue
        if d.get("n", 1) > 1: probs.append(f"{role.upper()}: {d['n']} windows match")
        if elevation_blocks(d): probs.append(f"{role.upper()}: {ELEVATED_TEXT}")
        if "send" in needs(role, flow) and not d.get("composer"): probs.append(f"{role.upper()}: no chat box")
    return (not probs), probs


def saved_list(home):
    """Saved connections for the Saved connections window (no reads of other windows here)."""
    out = []
    for pid in profiles.list_profiles(home):
        try: p = profiles.load(home, pid)
        except Exception as e:
            out.append(dict(id=pid, name=pid, apps="(can't be read)", flow="", last="", tested=str(e)[:60], ok=False)); continue
        a, b = p["a"], p["b"]
        apps = f"{a.get('name') or 'A'} / {b.get('name') or 'B'}"
        lo = p.get("last_ok") or {}
        out.append(dict(id=pid, name=p["name"], apps=apps, flow=profiles.flow_of(p), last=(f"{lo.get('at')} ({lo.get('mode')})" if lo else "-"),
                        tested=("Tested (ask before each paste)" if profiles.is_tested(p) else "Not tested"), ok=not profiles.validate(p), profile=p))
    return out


def readiness(p):
    """Revalidate a saved connection now: how many windows match each side (read-only). -> (words, {role: n})."""
    import detect
    n = {}
    for r in ("a", "b"):
        w = p[r]["window"]
        n[r] = len(detect.find_windows(w)) if w.get("title_regex") else -1
    if any(v < 0 for v in n.values()): words = "No windows picked"
    elif all(v == 1 for v in n.values()): words = "Both windows open"
    else:
        parts = [f"{r.upper()} not open" if v == 0 else f"{r.upper()}: {v} windows match" for r, v in n.items() if v != 1]
        words = ", ".join(parts)
    return words, n


class Pending:
    """Generation counter per side: a discovery result is applied only if it belongs to the current choice."""
    def __init__(self):
        self.gen = {"a": 0, "b": 0}; self.hwnd = {"a": None, "b": None}

    def start(self, role, hwnd):
        self.gen[role] += 1; self.hwnd[role] = hwnd; return self.gen[role]

    def cancel(self, role):
        self.gen[role] += 1; self.hwnd[role] = None

    def current(self, role, gen, hwnd):
        return self.gen[role] == gen and self.hwnd[role] == hwnd


