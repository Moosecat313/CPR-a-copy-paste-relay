# Profile schema

A **profile** is a JSON file in `profiles/`. The file name (without `.json`) is the profile id you pass to `--profile`, unless the file itself sets `"id"`. Missing keys are filled from the defaults below. The GUI New / Edit dialog writes a complete file.

The shipped example is `default_two_way.json` (**Two-way relay (example)**). It uses placeholder window titles (`Source App`, `Target App`). A private `my_relay.json` in the same folder is gitignored; without `--profile`, CPR opens the profile you used last, else `my_relay`, else the example.

Related code: `profiles.py` (`normalize`, `validate`, `load`, `save`, `duplicate`, `delete`, `fingerprint`, `mark_tested`, `compile_cfg`).

## Top-level fields

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `id` | string | slug of `name` | File stem, e.g. `default_two_way`. Must be unique. |
| `name` | string | required | Label in the GUI dropdown, e.g. `Two-way relay (example)`. |
| `description` | string | `""` | Short explanation shown under the dropdown. |
| `tested` | bool | computed | **Set by CPR, not by hand.** True only when `tested_info.fp` equals the profile's current fingerprint (see below). If false, the GUI shows an **untested** tag, and a Live run needs an extra acknowledgement in the Safety check. |
| `wait_for_me` | bool | `true` | **Wait for me when I need to click something.** When a window doesn't show it has finished in time, CPR waits for you (run bar: *Waiting for you … then press Continue*) instead of stopping. `false` stops on a time-out as before. |
| `tested_info` | object | absent | Written after a Live run with *Ask me before each paste* completes at least one full round: `{"at": "YYYY-MM-DD HH:MM", "rounds": N, "fp": "<fingerprint>"}`. The fingerprint is a hash of both sides' `window`, `composer`, `copy` and `busy` settings and the `direction`, so changing where or how text goes makes the profile untested again. |
| `direction` | `"two_way"` or `"one_way"` | `"two_way"` | Two-way: A → B, then B → A, then the next round. One-way: A → B, then wait for new text in A. |
| `flow` | `"a_to_b"`, `"b_to_a"` or `"two_way"` | from `direction` | The direction chosen on the home screen. `b_to_a` is a one-way profile whose text goes from B to A; CPR swaps the ends when it compiles the profile, so the engine and the Safety check work as usual. Optional; older profiles without it behave as before. |
| `last_ok` | object | absent | **Set by CPR.** `{"at": "YYYY-MM-DD HH:MM", "mode": "dry-run" \| "live"}` of the last run that ended without a problem. Shown in Saved connections; it is not a Live permission. |
| `a` | object | see endpoint | Source window. |
| `b` | object | see endpoint | Target window. |
| `a_to_b` | object | `{"must_match": ""}` | Safety regex; the text sent A → B must match if the pattern is not blank. |
| `b_to_a` | object | `{"must_match": ""}` | Same, for B → A (ignored in a one-way profile). |

## Endpoint object (`a` or `b`)

### Identity

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | `"App"` | Display name (panels, steps, buttons). The GUI falls back to "Source window" / "Target window" if this is blank or `App`. |
| `subtitle` | string | `""` | Optional line under the name. The detected window title is shown separately at runtime. |

### `window`

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `title_regex` | string[] | `[]` | The window title must match **any** of these regexes. Empty = no window chosen yet (the profile can't run). A pattern that matches every title (for example `.*` or `^`) is refused unless `require_exe_contains` is set. |
| `require_exe_contains` | string | `""` | If set, the process path must contain this (useful when two apps share a title). |
| `exclude_exe_contains` | string | `""` | If set, windows whose process path contains this are ignored. |

In Dry-run the relay watches the largest visible, non-minimised match. In **Live it never guesses**: if more than one window matches, the run stops (or the Safety check asks you to choose). The confirmed windows are pinned by handle for the whole run; if a pinned window closes or no longer matches, the run stops. CPR's own windows are never matched. Program matching is case-insensitive. Some browser windows use only the **active tab** as the title, so a pattern may not match unless that tab is in front. The picker fills a sensible regex for you (for titles of the form `page - app`, the page part plus the app name).

### `composer`

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `edit_name` | string | `""` | UIA name of the message box. Exact match (case-insensitive), or `re:<regex>`. Blank = the last `Edit` (a `Document` is allowed as a fallback). |

Examples: `Message`, `Prompt`.

### `copy` — how to read the reply

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `mode` | string | `"last_text"` | `after_label`, `last_button`, `last_text`, or `ocr`. |
| `label` | string | `"Writing"` | For `after_label`: the header label on the box to copy. |
| `button` | string | `"Copy"` | Copy button name for `after_label` and `last_button`. |
| `user_msg_copy` | string | `"Copy message"` | For `last_button`: the copy button on **your** message, so the relay takes a Copy **after** that (the reply). |
| `require_after_last_user_msg` | bool | `true` | Enforce the "after the last user-message copy" rule when `mode` is `last_button`. |
| `min_chars` | int | `20` | For `last_text`: ignore shorter Text elements. |
| `block_gap_px` | int | `0` | For `last_text`: also join Text elements within this many pixels of the last one (0 = do not join). |
| `ocr_region` | list | `[0, 0, 1, 1]` | For `ocr`: the reply area as fractions of the window: left, top, right, bottom. The part from the chat box down is always left out. |
| `ocr_start_regex` | string | `""` | For `ocr`: take only the lines after the last line matching this pattern (for example a label above each reply). Empty = the whole area. |

**Modes:**

- `after_label` — find the last element named `label` and take the `button` on that header row.
- `last_button` — the last `button` (Copy) that appears after the last `user_msg_copy`.
- `last_text` — read the last sufficiently long `Text` element above the composer, through UI Automation. No Copy button required.
- `ocr` — for apps that don't expose their reply text: read the reply area as an image with the OCR engine chosen in `config.json` (`ocr.engine`). Only the parts of the area that changed are read again. OCR can misread a character, so check the Preview first.

### `busy` — when is the window done?

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `method` | string | `"text_stable"` | `pixel` or `text_stable`. |
| `stop_button_regex` | string | `""` | If a button near the composer matches, the window is **busy**. Example: `^Stop$`. |
| `text_stable_polls` | int | `5` | For `text_stable`: how many unchanged polls in a row count as done. The first look is already treated as stable, so a quiet window is "done" immediately. |

`pixel` uses the round blue send/stop button (HSV + a stop-square glyph, with optional reference images) and the Stop button.

`text_stable` hashes the text above the composer and waits until it is unchanged for `text_stable_polls` × `poll_interval_s`. Use this when there is no reliable send/stop button.

### `pixel`

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `enabled` | bool | `false` | Cross-check the blue button. The editor turns this on when done-detection is "blue send/stop button" and a reference path is set. |
| `idle_ref` | string | `""` | Path (relative to the project folder) of an idle-button crop, e.g. `refs/source_idle_button.png`. |
| `busy_ref` | string | `""` | Optional busy-button crop. Capture both with `python capture_refs.py idle` / `busy` while the window is in that state. |

### Stop text and OCR

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `stop_text` | string | `""` | Regex. If this is the current banner (near the composer, or the last Text when there are no message buttons), the relay **halts**. Example: `usage\s+limit`. |
| `ocr_banner` | bool | `false` | Also OCR the strip above the composer and apply the same regex. |
| `message_item_regex` | string | `""` | Optional regex for extra button names that mark a conversation item (besides the Copy buttons). It helps decide whether a stop-text match is the **current** banner or old history. Editor: *Other buttons that mark a message* (advanced). |

### `hand_off` — Hand off to me
| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `when` | `"never"`, `"before_paste"` or `"after_send"` | `"never"` | `before_paste`: before CPR pastes into this window it waits for you (for example to approve or open something), then re-checks the window and pastes. `after_send`: after CPR presses Enter here it waits for you before going on. CPR never clicks for you. |
| `note` | string | `""` | What to do, shown on the run bar while CPR waits. |

## Defaults (applied to any missing key)

```json
{
  "name": "App",
  "subtitle": "",
  "window": {
    "title_regex": [],
    "require_exe_contains": "",
    "exclude_exe_contains": ""
  },
  "composer": { "edit_name": "" },
  "copy": {
    "mode": "last_text",
    "label": "Writing",
    "button": "Copy",
    "user_msg_copy": "Copy message",
    "require_after_last_user_msg": true,
    "min_chars": 20,
    "block_gap_px": 0
  },
  "busy": {
    "method": "text_stable",
    "stop_button_regex": "",
    "text_stable_polls": 5
  },
  "pixel": { "enabled": false, "idle_ref": "", "busy_ref": "" },
  "stop_text": "",
  "ocr_banner": false,
  "message_item_regex": ""
}
```

## Example: shipped two-way profile (`default_two_way.json`)

```json
{
  "id": "default_two_way",
  "name": "Two-way relay (example)",
  "tested": false,
  "direction": "two_way",
  "description": "Watches two app windows, copies the finished output from one and pastes it into the other, then back.",
  "a": {
    "name": "Source window",
    "subtitle": "Source window",
    "window": {
      "title_regex": [
        "^Source App$"
      ],
      "require_exe_contains": "",
      "exclude_exe_contains": "TargetApp"
    },
    "composer": {
      "edit_name": "Message"
    },
    "copy": {
      "mode": "after_label",
      "label": "Writing",
      "button": "Copy",
      "user_msg_copy": "Copy message",
      "require_after_last_user_msg": true,
      "min_chars": 20,
      "block_gap_px": 0
    },
    "busy": {
      "method": "pixel",
      "stop_button_regex": "\\bstop\\b|cancel|interrupt",
      "text_stable_polls": 5
    },
    "pixel": {
      "enabled": true,
      "idle_ref": "refs/source_idle_button.png",
      "busy_ref": ""
    },
    "stop_text": "",
    "ocr_banner": false,
    "message_item_regex": ""
  },
  "b": {
    "name": "Target window",
    "subtitle": "Target window",
    "window": {
      "title_regex": [
        "^Target App$"
      ],
      "require_exe_contains": "TargetApp",
      "exclude_exe_contains": ""
    },
    "composer": {
      "edit_name": "Prompt"
    },
    "copy": {
      "mode": "last_button",
      "label": "Writing",
      "button": "Copy",
      "user_msg_copy": "Copy message",
      "require_after_last_user_msg": true,
      "min_chars": 20,
      "block_gap_px": 0
    },
    "busy": {
      "method": "pixel",
      "stop_button_regex": "\\bstop\\b|cancel|interrupt",
      "text_stable_polls": 5
    },
    "pixel": {
      "enabled": true,
      "idle_ref": "refs/target_idle_button.png",
      "busy_ref": ""
    },
    "stop_text": "usage\\s+limit",
    "ocr_banner": true,
    "message_item_regex": ""
  },
  "a_to_b": {
    "must_match": ""
  },
  "b_to_a": {
    "must_match": ""
  }
}
```

The titles `Source App` / `Target App` are placeholders, so both windows show *not found* until you edit them. Edit the `window` and `composer` fields (or use **Pick with the mouse**, **Choose from list…**, **Find parts automatically…**, or the setup guide) so they match the two apps you actually want to relay.

## Validation and safety that is not in the JSON

`profiles.validate` rejects, before a run starts:
- a side with **no window chosen** (`title_regex` empty);
- a window pattern that **matches every title** without a program filter;
- a `direction` other than `two_way` / `one_way`, or a `copy.mode` / `busy.method` it does not know;
- any regex that does not compile (title patterns, `stop_text`, `stop_button_regex`, `message_item_regex`, `must_match`).

The editor shows the same problems inline, plus a live *matches N windows* count under each window pattern. At run time CPR adds the global checks in `config.json` (max rounds, largest text, the secret check, the countdown before an auto-started Live run) and the runtime checks in the [user guide](USER_GUIDE.md#safety-checks): no empty text, never the same text twice (keyed `profile_id:role` in `logs/state.json`), exactly one matching window, message box empty, target not busy, and the stop key or the run bar's Stop.

## Managing profiles
- **Duplicate** copies a profile under a new id (the copy is untested).
- **Delete** moves the file to `profiles/.deleted/`; move it back to restore it. The shipped example can't be deleted, and **Restore the example profile** rewrites it.
- **Import…** copies a `.json` file into `profiles/` under a new id (it arrives untested and is checked when you select it); **Export…** saves the selected profile anywhere you choose. Exported profiles contain your window titles, so treat them as private.
