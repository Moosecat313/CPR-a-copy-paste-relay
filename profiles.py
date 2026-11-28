"""Profiles: JSON descriptions of the two windows to relay between (A = source, B = target) and how to read
each one. profiles\\<id>.json is the source of truth. The shipped example is default_two_way.json (regenerated
from DEFAULT_PROFILE if the file is missing). A local profiles\\my_relay.json, if present, is preferred."""
import copy, json, os, re

EP_DEFAULTS = {
    "name": "App", "subtitle": "",
    "window": {"title_regex": [".*"], "require_exe_contains": "", "exclude_exe_contains": ""},
    "composer": {"edit_name": ""},
    "copy": {"mode": "last_text", "label": "Writing", "button": "Copy", "user_msg_copy": "Copy message",
             "require_after_last_user_msg": True, "min_chars": 20, "block_gap_px": 0},
    "busy": {"method": "text_stable", "stop_button_regex": "", "text_stable_polls": 5},
    "pixel": {"enabled": False, "idle_ref": "", "busy_ref": ""},
    "stop_text": "", "ocr_banner": False,
}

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
        "pixel": {"enabled": True, "idle_ref": "refs/source_idle_button.png", "busy_ref": "refs/source_busy_button.png"},
    },
    "b": {
        "name": "Target window", "subtitle": "Target window",
        "window": {"title_regex": ["^Target App$"], "require_exe_contains": "TargetApp", "exclude_exe_contains": ""},
        "composer": {"edit_name": "Prompt"},
        "copy": {"mode": "last_button", "button": "Copy", "user_msg_copy": "Copy message"},
        "busy": {"method": "pixel", "stop_button_regex": STOP_RE},
        "pixel": {"enabled": True, "idle_ref": "refs/target_idle_button.png", "busy_ref": "refs/target_busy_button.png"},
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
    for r in ("a", "b"):
        p[r] = merge(EP_DEFAULTS, p.get(r, {}))
        if isinstance(p[r]["window"]["title_regex"], str):
            p[r]["window"]["title_regex"] = [p[r]["window"]["title_regex"]]
    p.setdefault("a_to_b", {}); p.setdefault("b_to_a", {})
    p["a_to_b"].setdefault("must_match", ""); p["b_to_a"].setdefault("must_match", "")
    return p


def validate(p):
    errs = []
    if p.get("direction") not in ("two_way", "one_way"): errs.append("direction must be two_way or one_way")
    for r in ("a", "b"):
        ep = p[r]
        for rx in list(ep["window"]["title_regex"]) + [ep["stop_text"], ep["busy"]["stop_button_regex"]]:
            try: re.compile(rx or "")
            except re.error as e: errs.append(f"{ep['name']}: bad regex {rx!r}: {e}")
        if ep["copy"]["mode"] not in ("after_label", "last_button", "last_text"): errs.append(f"{ep['name']}: bad copy mode")
        if ep["busy"]["method"] not in ("pixel", "text_stable"): errs.append(f"{ep['name']}: bad busy method")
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
    p = normalize(p); d = profiles_dir(home); os.makedirs(d, exist_ok=True)
    path = os.path.join(d, (p.get("id") or slug(p["name"])) + ".json")
    json.dump(p, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return path


def compile_cfg(cfg, profile):
    """Attach a normalised profile to a loaded config.json dict."""
    cfg = copy.deepcopy(cfg); p = normalize(profile); errs = validate(p)
    if errs: raise ValueError("; ".join(errs))
    cfg["profile"], cfg["ep"], cfg["two_way"] = p, {"a": p["a"], "b": p["b"]}, p["direction"] == "two_way"
    return cfg


