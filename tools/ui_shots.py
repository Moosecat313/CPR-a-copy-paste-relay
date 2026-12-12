"""Dev aid: pictures of each main state of the home screen for the docs (docs/screenshots). Uses a temporary
folder, made-up window titles and fake read results only: nothing is read from or sent to another app, and no
profile or setting of yours is touched. Windows only (it captures CPR's own window with PrintWindow).
    python tools/ui_shots.py OUTDIR [WIDTHxHEIGHT] [--scale 1.5]"""
import argparse, json, os, shutil, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["CPR_SHOT_PRINT"] = "1"
import gui, messages, profiles, theme  # noqa: E402


class FakeRelay:
    """Stands in for a Live run in the pictures (round 1 of 3, waiting for App A); it does nothing."""
    def __init__(self, cfg):
        self.cfg, self.round, self.completed_rounds, self.phase, self.paused, self.awaiting = cfg, 1, 0, "wait_a", False, None
        self.ask, self.last_saved, self.last_look, self.rehearsal, self.halt, self.progress = True, None, {}, None, None, None
        self.profile, self.waiting_for_user, self.w = {}, False, {"a_timeout_s": 1800}

    def names(self): return {"a": "App A", "b": "App B"}
    def continue_key(self): return "F7"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("size", nargs="?", default="960x720"); ap.add_argument("--scale", type=float, default=1.0)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    home = tempfile.mkdtemp(prefix="cpr_shots_")
    shutil.copy(os.path.join(ROOT, "config.json"), home)
    shutil.copytree(os.path.join(ROOT, "profiles"), os.path.join(home, "profiles"), ignore=shutil.ignore_patterns("my_*.json"))
    cj = json.load(open(os.path.join(home, "config.json"))); cj["paths"] = {k: os.path.join(home, v) for k, v in cj["paths"].items() if k != "_note"}
    ui = cj.setdefault("ui", {}); ui["first_run_done"] = True; ui.pop("title", None); ui.pop("geometry", None); ui["opacity"] = 100; ui["text_scale"] = a.scale
    json.dump(cj, open(os.path.join(home, "config.json"), "w"))
    args = argparse.Namespace(config=os.path.join(home, "config.json"), profile=profiles.DEFAULT_ID, profile_explicit=True, start_at="a",
                              max_rounds=None, autostart=False, seconds=0, screenshot=None, ask=False)
    root = gui.make_root(args); w = gui.Window(root, args, "dry-run", home)
    root.geometry(a.size + "+60+40"); root.deiconify(); root.update(); theme.hide_title_icon(root)

    def shot(name, settle=0.4):
        t = time.time() + settle
        while time.time() < t: root.update(); time.sleep(0.03)
        w.relay_scroll.cv.yview_moveto(0); root.update()
        gui.save_shot(root, os.path.join(a.out, name + ".png")); print("saved", name)

    shot("1_not_set_up")
    fx = profiles.normalize({"id": "fx_conn", "name": "Project chat to Notes draft", "direction": "one_way",
                             "a": {"name": "Chat app", "subtitle": "Project chat", "window": {"title_regex": ["^Project chat$"]}},
                             "b": {"name": "Text editor", "subtitle": "Notes draft", "window": {"title_regex": ["^Notes draft$"]}}})
    fx_b = json.loads(json.dumps(fx)); fx_b["b"]["window"]["title_regex"] = [""]
    profiles.save(home, fx_b); w.reload_profiles("fx_conn"); w.profile_changed(revalidate=False)
    w.hits = {"a": [{"hwnd": 1}], "b": None}; w.disc = {"a": {"has_box": True, "choice": None}, "b": None}
    w.p_a.set_title("Project chat"); w.p_a.show_notes([("check", "Chat window found"), ("check", "Finished reply can be read")]); w.update_state()
    shot("2_app_a_picked")
    profiles.save(home, fx); w.reload_profiles("fx_conn"); w.profile_changed(revalidate=False)
    w.hits = {"a": [{"hwnd": 1}], "b": [{"hwnd": 2}]}; w.disc = {"a": {"has_box": True, "choice": None}, "b": "discovering"}
    w.p_a.set_title("Project chat"); w.p_b.set_title("Notes draft"); w.update_state()
    shot("3_looking")
    w.disc["b"] = {"has_box": True, "choice": None}; w.update_state()
    shot("4_ready_to_preview")
    reh = {"a": {"found": True, "n": 1, "title": "Project chat", "composer": True, "composer_empty": True, "how": "last reply",
                 "text": "x" * 1204, "preview": "Sure, here is the summary you asked for: the relay waits for each reply to finish, then copies it across.",
                 "verdicts": [{"ok": True, "label": "not sent before"}, {"ok": True, "label": "no secrets"}]},
           "b": {"found": True, "n": 1, "title": "Notes draft", "composer": True, "composer_empty": True, "how": "", "text": "", "preview": "", "verdicts": []}}
    w.show_rehearsal(reh)
    shot("5_preview_worked")
    w.reh_card.pack_forget(); w.set_mode("live")
    cfg = w.build_run_cfg(); cfg["safety"]["max_rounds"] = 3
    w.relay = FakeRelay(cfg); w.running = lambda: True; w.started_at = time.time() - 83; w.ask = True; w.badge.set_mode("ask")
    w.refresh_buttons(); w.update_state(); w.dock_layout(force=True)
    w.l_live_phase.configure(text="Waiting for App A to finish"); w.l_status.configure(text="Live run started \u2014 confirm each paste on the run bar.")
    shot("6_live_running")
    w.running = lambda: False; w.relay = None; w.set_mode("dry-run"); w.result = "x"
    w.halt.show_halt(messages.explain("composer_not_empty", "destination chat box is not empty", {"a": "App A", "b": "App B"},
                                      {"src": "a", "dest": "b", "copied": True, "saved": "x"}), before=w.panels)
    w.refresh_buttons(); w.update_state()
    shot("7_stopped_with_a_problem")
    w.halt.hide(); w.result = None; w.update_state()
    w.show_page(1); root.update(); shot("8_settings_names")
    w.show_page(0); w.hk.unregister_all(); w.hud.destroy(); root.destroy()
    shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    main()
