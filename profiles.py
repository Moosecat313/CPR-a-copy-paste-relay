"""Profiles: JSON descriptions of the two windows to relay between (A = source, B = target) and how to read
each one. profiles\\<id>.json is the source of truth. The shipped example is default_two_way.json (regenerated
from DEFAULT_PROFILE if the file is missing). A local profiles\\my_relay.json, if present, is preferred."""
import copy, hashlib, json, os, re, shutil, time
from guards import is_wildcard

EP_DEFAULTS = {
    "name": "App", "subtitle": "",
    "window": {"title_regex": [], "require_exe_contains": "", "exclude_exe_contains": ""},
    "composer": {"edit_name": ""},
    "copy": {"mode": "last_text", "label": "Writing", "button": "Copy", "user_msg_copy": "Copy message",
             "require_after_last_user_msg": True, "min_chars": 20, "block_gap_px": 0,
             # mode "ocr": read the reply as an image from this part of the window (fractions: left, top, right, bottom),
             # optionally only the lines after the last line matching ocr_start_regex
             "ocr_region": [0.0, 0.0, 1.0, 1.0], "ocr_start_regex": ""},
    "busy": {"method": "text_stable", "stop_button_regex": "", "text_stable_polls": 5},
    "pixel": {"enabled": False, "idle_ref": "", "busy_ref": ""},
    "stop_text": "", "ocr_banner": False, "message_item_regex": "",
    # a hand-off step: CPR pauses and asks you to do something in this window (it never clicks it for you)
    "hand_off": {"when": "never", "note": ""},
}
HAND_OFF_WHEN = ("never", "before_paste", "after_send")
SIDE = {"a": "Source window (A)", "b": "Target window (B)"}

STOP_RE = r"\bstop\b|cancel|interrupt"

DEFAULT_ID = "default_two_way"
LOCAL_ID = "my_relay"

DEFAULT_PROFILE = {
    "id": DEFAULT_ID, "name": "Two-way relay (example)", "tested": False, "direction": "two_way",
    "description": "Watches two app windows, copies the finished output from one and pastes it into the other, then back.",
    "a": {
        "name": "Source window", "subtitle": "Source window",
        "window": {"title_regex": ["^Source App$"], "require_exe_contains": "", "exclude_exe_contains": "TargetApp"},
        "composer": {"edit_name": "Message"},
        "copy": {"mode": "after_label", "label": "Writing", "button": "Copy", "user_msg_copy": "Copy message",
                 "require_after_last_user_msg": True},
        "busy": {"method": "pixel", "stop_button_regex": STOP_RE},
        "pixel": {"enabled": True, "idle_ref": "refs/source_idle_button.png", "busy_ref": ""},
    },
    "b": {
        "name": "Target window", "subtitle": "Target window",
        "window": {"title_regex": ["^Target App$"], "require_exe_contains": "TargetApp", "exclude_exe_contains": ""},
        "composer": {"edit_name": "Prompt"},
        "copy": {"mode": "last_button", "button": "Copy", "user_msg_copy": "Copy message"},
        "busy": {"method": "pixel", "stop_button_regex": STOP_RE},
        "pixel": {"enabled": True, "idle_ref": "refs/target_idle_button.png", "busy_ref": ""},
        "stop_text": r"usage\s+limit", "ocr_banner": True,
    },
    "a_to_b": {"must_match": ""},
    "b_to_a": {"must_match": ""},
}

def profiles_dir(home):
    return os.path.join(home, "profiles")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "profile"


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def normalize(p):
    """Fill defaults so every endpoint has every key."""
    p = copy.deepcopy(p)
    p.setdefault("name", p.get("id", "profile")); p.setdefault("id", slug(p["name"]))
    p.setdefault("direction", "two_way"); p.setdefault("tested", False); p.setdefault("description", "")
    p.setdefault("wait_for_me", True)   # a timeout pauses the run and waits for you instead of halting it
    for r in ("a", "b"):
        p[r] = merge(EP_DEFAULTS, p.get(r, {}))
        if isinstance(p[r]["window"]["title_regex"], str):
            p[r]["window"]["title_regex"] = [p[r]["window"]["title_regex"]]
    p.setdefault("a_to_b", {}); p.setdefault("b_to_a", {})
    p["a_to_b"].setdefault("must_match", ""); p["b_to_a"].setdefault("must_match", "")
    p["tested"] = is_tested(p)          # computed from tested_info; never a hand-set flag
    return p


def validate(p):
    errs = []
    if p.get("direction") not in ("two_way", "one_way"): errs.append("direction must be two_way or one_way")
    for r in ("a", "b"):
        ep = p[r]
        pats = [x for x in ep["window"]["title_regex"] if (x or "").strip()]
        if not pats:
            errs.append(f"{SIDE[r]}: no window chosen yet - use 'Pick window'")
        elif any(is_wildcard(x) for x in pats) and not ep["window"]["require_exe_contains"].strip():
            errs.append(f"{SIDE[r]}: the window pattern matches every window - pick the window again or add a program filter")
        for rx in list(ep["window"]["title_regex"]) + [ep["stop_text"], ep["busy"]["stop_button_regex"]]:
            try: re.compile(rx or "")
            except re.error as e: errs.append(f"{ep['name']}: bad regex {rx!r}: {e}")
        if ep["copy"]["mode"] not in ("after_label", "last_button", "last_text", "ocr"): errs.append(f"{ep['name']}: bad copy mode")
        reg = ep["copy"].get("ocr_region")
        if not (isinstance(reg, (list, tuple)) and len(reg) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in reg)
                and reg[0] < reg[2] and reg[1] < reg[3]):
            errs.append(f"{ep['name']}: ocr_region must be [left, top, right, bottom] fractions between 0 and 1")
        try: re.compile(ep["copy"].get("ocr_start_regex") or "")
        except re.error as e: errs.append(f"{ep['name']}: bad regex {ep['copy'].get('ocr_start_regex')!r}: {e}")
        if ep["busy"]["method"] not in ("pixel", "text_stable"): errs.append(f"{ep['name']}: bad busy method")
        if ep["hand_off"]["when"] not in HAND_OFF_WHEN: errs.append(f"{ep['name']}: bad hand-off step")
    for k in ("a_to_b", "b_to_a"):
        try: re.compile(p[k]["must_match"])
        except re.error as e: errs.append(f"{k}: bad regex: {e}")
    return errs


def list_profiles(home):
    d = profiles_dir(home); os.makedirs(d, exist_ok=True)
    default_path = os.path.join(d, DEFAULT_ID + ".json")
    if not os.path.exists(default_path):
        save(home, DEFAULT_PROFILE)
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json"))


def path_for(home, name):
    if name.lower().endswith(".json") or os.sep in name or "/" in name:
        return name if os.path.isabs(name) else os.path.join(home, name)
    return os.path.join(profiles_dir(home), name + ".json")


def preferred_id(home):
    """Local working profile if present, otherwise the shipped example."""
    if os.path.exists(path_for(home, LOCAL_ID)):
        return LOCAL_ID
    return DEFAULT_ID


def load(home, name=None):
    list_profiles(home)
    path = path_for(home, name or preferred_id(home))
    if not os.path.exists(path):
        raise FileNotFoundError(f"profile not found: {path}")
    p = normalize(json.load(open(path, encoding="utf-8")))
    p["id"] = os.path.splitext(os.path.basename(path))[0]
    return p


def save(home, p):
    p = normalize(unswapped(p)); d = profiles_dir(home); os.makedirs(d, exist_ok=True)
    path = os.path.join(d, (p.get("id") or slug(p["name"])) + ".json")
    json.dump(p, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return path


FLOWS = ("a_to_b", "b_to_a", "two_way")


def flow_of(p):
    """The user-facing direction: a_to_b, b_to_a or two_way (b_to_a = a one-way profile run from B to A)."""
    if p.get("direction") == "two_way": return "two_way"
    return "b_to_a" if p.get("flow") == "b_to_a" else "a_to_b"


def set_flow(p, flow):
    p["direction"] = "two_way" if flow == "two_way" else "one_way"
    if flow == "b_to_a": p["flow"] = "b_to_a"
    else: p.pop("flow", None)
    return p


def swapped(p):
    """The profile as the engine runs it: for B to A, the endpoints (and their checks) trade places, so the engine's
    usual source A -> target B path is used unchanged. Marked _swapped so it is never saved this way."""
    if p.get("_swapped") or flow_of(p) != "b_to_a": return p
    q = copy.deepcopy(p); q["a"], q["b"] = p["b"], p["a"]; q["a_to_b"], q["b_to_a"] = p["b_to_a"], p["a_to_b"]; q["_swapped"] = True
    return q


def unswapped(p):
    """Undo swapped(): the profile as saved and shown (App A, App B)."""
    if not p.get("_swapped"): return p
    q = copy.deepcopy(p); q["a"], q["b"] = p["b"], p["a"]; q["a_to_b"], q["b_to_a"] = p["b_to_a"], p["a_to_b"]; q.pop("_swapped", None)
    return q


def fingerprint(p):
    """Hash of the parts of a profile that decide WHERE text goes; a test run is only valid for this fingerprint."""
    p = unswapped(p)
    keep = {r: {k: p[r][k] for k in ("window", "composer", "copy", "busy")} for r in ("a", "b")}
    keep["direction"] = p.get("direction")
    if p.get("flow"): keep["flow"] = p["flow"]
    return hashlib.sha1(json.dumps(keep, sort_keys=True).encode(), usedforsecurity=False).hexdigest()[:16]


def is_tested(p):
    """Tested = a Live run with "Ask me before each paste" on finished at least one full round with these exact
    window/message-box settings."""
    t = p.get("tested_info") or {}
    return bool(t.get("fp") and t["fp"] == fingerprint(p))


def tested_text(p):
    t = p.get("tested_info") or {}
    if is_tested(p):
        return f"Tested: a run with Ask me before each paste on {t.get('at', '?')} ({t.get('rounds', 1)} round{'s' if t.get('rounds', 1) != 1 else ''})"
    if t.get("fp"):
        return "Not tested since the windows or message boxes were changed"
    return "Not tested yet - run a Dry-run, then a Live run with Ask me before each paste on"


def mark_tested(home, pid, rounds):
    p = load(home, pid)
    p["tested_info"] = dict(at=time.strftime("%Y-%m-%d %H:%M"), rounds=int(rounds), fp=fingerprint(p))
    p["tested"] = True
    save(home, p)
    return p


def mark_used(home, pid, mode):
    """Remember the last run that finished without a problem (shown in Saved connections; never an authorization)."""
    p = load(home, pid); p["last_ok"] = dict(at=time.strftime("%Y-%m-%d %H:%M"), mode=mode); save(home, p); return p


def delete(home, pid):
    """Move a profile to profiles/.deleted/ (recoverable). The shipped example can't be deleted."""
    if pid == DEFAULT_ID:
        raise ValueError("the example profile can't be deleted")
    src = path_for(home, pid); d = os.path.join(profiles_dir(home), ".deleted"); os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, f"{pid}_{time.strftime('%Y%m%d-%H%M%S')}.json")
    shutil.move(src, dst)
    return dst


def duplicate(home, pid, new_name):
    p = load(home, pid); p["name"] = new_name; p["id"] = unique_id(home, slug(new_name))
    p.pop("tested_info", None); p["tested"] = False
    save(home, p)
    return p["id"]


def unique_id(home, base):
    pid, n = base, 2
    while os.path.exists(path_for(home, pid)):
        pid, n = f"{base}_{n}", n + 1
    return pid


def compile_cfg(cfg, profile, strict=True):
    """Attach a normalised profile to a loaded config.json dict (strict: refuse an invalid profile)."""
    cfg = copy.deepcopy(cfg); p = swapped(normalize(profile)); errs = validate(p)
    if errs and strict: raise ValueError("; ".join(errs))
    cfg["profile"], cfg["ep"], cfg["two_way"] = p, {"a": p["a"], "b": p["b"]}, p["direction"] == "two_way"
    return cfg


