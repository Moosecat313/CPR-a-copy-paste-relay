"""Plain-language halt explanations. The engine raises Halt(technical_reason, code=...); this module turns that
into what happened, what CPR did and did not do, and the next step. The technical reason stays available as
'Details'. No Qt here, so it is unit-tested in tests/test_smoke.py."""

# code -> (title, body). {src}/{dest} are the display names of the windows involved.
TEXT = {
    "user_stop": ("Stopped by you", "You pressed Stop. Nothing else will be sent."),
    "not_found": ("Window not found", "{who} isn't open or is minimised. Open it and keep it on screen, then press Start."),
    "ambiguous": ("More than one window matches", "{n} windows match {who}, so I didn't guess. Choose the right one in the Target check, or make the window pattern more specific."),
    "target_changed": ("The window changed", "{who} is no longer the window you confirmed ({detail}). I stopped so nothing goes to the wrong place. Check the window, then press Start."),
    "target_closed": ("The window was closed", "{who} was closed while the relay was running. Open it again, then press Start."),
    "foreground": ("Couldn't bring the window to the front", "Windows didn't let me bring {who} to the front. Click it once, then press Start."),
    "copy_failed": ("Copy didn't work", "Copy didn't put any text on the clipboard in {src}. Keep it in front and try again."),
    "clipboard": ("Clipboard busy", "Another program is holding the clipboard, so I couldn't use it. Close clipboard tools that lock it, then press Start."),
    "no_composer": ("Message box not found", "I couldn't find the message box in {dest}. Open the conversation, or run 'Test this profile' in the profile editor."),
    "composer_not_empty": ("Message box isn't empty", "{dest} already has text in its message box, so I didn't paste over it. Clear the box, then press Start."),
    "no_focus": ("Couldn't place the cursor", "I couldn't put the cursor in {dest}'s message box. Nothing was pasted. Click the box once, then press Start."),
    "lost_focus": ("Another window came to the front", "Another window came to the front just before I would have typed into {dest}. I stopped instead of typing into the wrong place."),
    "paste_unverified": ("Paste not confirmed", "I pasted but couldn't see the text arrive in {dest}'s message box. Check the box before you press Start."),
    "send_unverified": ("Not sure it was sent", "I pasted the text and pressed Enter, but the message box in {dest} still has text. Check it before you press Start."),
    "stop_text": ("Stop message on screen", "{who} shows a message you asked me to stop for: \u201c{detail}\u201d. I stopped so the relay doesn't keep going."),
    "timeout": ("Waited too long", "{who} didn't reach the expected state in time ({detail}). I stopped waiting. Press Start to try again."),
    "empty": ("Nothing to send", "The text from {src} was empty, so I didn't send anything."),
    "too_long": ("Text too long", "The text from {src} is longer than the limit ({detail}). Raise the limit in Settings if this is expected."),
    "guard": ("Text didn't pass your check", "The text for {dest} doesn't match the check you set for this direction, so I didn't send it. Adjust the check or wait for the right message."),
    "same_text": ("Same text as last time", "That's the same text I sent to {dest} last time, so I stopped to avoid sending it twice. Wait for a new reply, or allow it once."),
    "sensitive": ("Looks like a secret", "The text from {src} looks like it contains {detail}. I didn't send it. Check the text, then allow it once if it's fine."),
    "no_text": ("No reply to take", "I couldn't find a finished reply in {src} ({detail})."),
    "dest_busy": ("Window still working", "{dest} is still working, so I didn't paste into it. Wait until it finishes, then press Start."),
    "invalid_profile": ("Profile needs attention", "{detail}"),
    "internal": ("Something went wrong inside CPR", "Nothing more was sent. Copy the details and check the log."),
}

ACTIONS = {
    "user_stop": [], "not_found": ["pick_window"], "ambiguous": ["pick_window"], "target_changed": ["pick_window"],
    "target_closed": [], "copy_failed": ["test_profile"], "no_composer": ["test_profile"], "same_text": ["allow_once"],
    "sensitive": ["allow_once"], "guard": ["edit_profile"], "too_long": [], "internal": ["copy_details"],
    "invalid_profile": ["edit_profile"],
}


def explain(code, technical, names=None, progress=None, extra=None):
    """-> dict(title, body, did (list of str), actions (list of keys), technical)."""
    names, progress, extra = names or {}, progress or {}, extra or {}
    src = names.get(progress.get("src") or "a", "the source window")
    dest = names.get(progress.get("dest") or "b", "the target window")
    who = {"src": src, "dest": dest}.get(extra.get("who"), extra.get("who") or dest)
    title, body = TEXT.get(code or "internal", TEXT["internal"])
    if code is None and technical:
        title, body = "Stopped", technical[:1].upper() + technical[1:] + "."
    body = body.format(src=src, dest=dest, who=who, n=extra.get("n", "Several"), detail=extra.get("detail", ""))
    did = []
    if progress.get("src"):
        did.append(("\u2713 Took the text from " if progress.get("copied") else "\u2717 Didn't take any text from ") + src)
        pasted = progress.get("pasted")
        did.append(("? Pasted into {d}, but couldn't confirm it arrived" if pasted == "maybe" else
                    "\u2713 Pasted it into {d}" if pasted else "\u2717 Didn't paste into {d}").format(d=dest))
        ent = progress.get("entered")
        did.append("? Pressed Enter, but the text is still in the message box" if ent == "maybe" else
                   "\u2713 Pressed Enter (sent)" if ent else "\u2717 Didn't press Enter (nothing sent)")
    acts = list(ACTIONS.get(code, []))
    if progress.get("saved"):
        acts.append("open_text")
    acts += ["open_log", "copy_details"] if "copy_details" not in acts else ["open_log"]
    return dict(title=title, body=body, did=did, actions=acts, technical=technical or "")
