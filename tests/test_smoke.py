"""Smoke tests that need no other app and no desktop interaction (they run in CI).

Run:  python tests/test_smoke.py
The live end-to-end test against fake windows is selftest.py (needs an interactive desktop)."""
import copy, json, os, sys, tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import profiles  # noqa: E402

failures = []


def check(label, cond):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


# ---- every module imports (catches syntax errors, missing dependencies and packaging mistakes)
for mod in ("detect", "uia", "profiles", "relay", "gui"):
    try:
        __import__(mod)
        check(f"import {mod}", True)
    except Exception as e:  # pragma: no cover
        check(f"import {mod}: {e!r}", False)

# ---- shipped profile
shipped = json.load(open(os.path.join(ROOT, "profiles", "default_two_way.json"), encoding="utf-8"))
check("shipped profile validates", profiles.validate(profiles.normalize(shipped)) == [])
check("shipped profile matches the built-in default", profiles.normalize(shipped) == profiles.normalize(profiles.DEFAULT_PROFILE))
check("shipped example uses placeholder titles", all("App" in rx for r in ("a", "b") for rx in shipped[r]["window"]["title_regex"]))

# ---- validation
base = profiles.normalize(profiles.DEFAULT_PROFILE)
def mutated(fn):
    p = copy.deepcopy(base); fn(p); return profiles.validate(p)
check("rejects an unknown direction", bool(mutated(lambda p: p.update(direction="sideways"))))
check("rejects an unknown copy mode", bool(mutated(lambda p: p["a"]["copy"].update(mode="nope"))))
check("rejects an unknown busy method", bool(mutated(lambda p: p["b"]["busy"].update(method="nope"))))
check("rejects a bad title regex", bool(mutated(lambda p: p["a"]["window"].update(title_regex=["("]))))
check("rejects a bad must_match regex", bool(mutated(lambda p: p["a_to_b"].update(must_match="["))))
check("accepts a one-way profile", mutated(lambda p: p.update(direction="one_way")) == [])

# ---- normalisation fills defaults and keeps a single regex string usable
minimal = profiles.normalize({"name": "Mini", "a": {"window": {"title_regex": "^X$"}}})
check("normalize fills defaults", minimal["b"]["copy"]["mode"] == "last_text" and minimal["id"] == "mini")
check("normalize wraps a string regex in a list", minimal["a"]["window"]["title_regex"] == ["^X$"])

# ---- load / save / preferred profile in a throw-away home
with tempfile.TemporaryDirectory() as home:
    names = profiles.list_profiles(home)
    check("the example profile is created when missing", names == [profiles.DEFAULT_ID])
    check("preferred profile is the example by default", profiles.preferred_id(home) == profiles.DEFAULT_ID)
    mine = profiles.normalize({"name": "Mine", "id": profiles.LOCAL_ID})
    profiles.save(home, mine)
    check("a local my_relay profile is preferred", profiles.preferred_id(home) == profiles.LOCAL_ID)
    check("saved profile loads back", profiles.load(home, profiles.LOCAL_ID)["name"] == "Mine")
    check("missing profile raises", raises(lambda: profiles.load(home, "does_not_exist"), FileNotFoundError))

# ---- the shipped config.json works with the shipped profile
import relay  # noqa: E402
cfg = relay.load_cfg(os.path.join(ROOT, "config.json"), profile=copy.deepcopy(shipped))
check("config.json + profile compile", cfg["two_way"] is True and set(cfg["ep"]) == {"a", "b"})
check("dry-run safety defaults", cfg["safety"]["max_rounds"] >= 1 and cfg["safety"]["max_chars"] > 0)
check("hotkeys are F8 / F9", cfg["hotkeys"] == {"start_pause": "F8", "stop": "F9"})

# ---- guards that need no windows
import uia  # noqa: E402
check("whitespace is normalised for paste verification", uia._norm("a \n  b\t c") == "a b c")

print("ALL PASS" if not failures else f"{len(failures)} FAILED")
sys.exit(1 if failures else 0)
