# Profile schema

A **profile** is a JSON file in `profiles/`. The file name (without `.json`) is the profile id you pass to `--profile`, unless the file itself sets `"id"`. Missing keys are filled from the defaults below. The GUI New / Edit dialog writes a complete file.

The shipped example is `default_two_way.json` (**Two-way relay (example)**). It uses placeholder window titles (`Source App`, `Target App`). A private `my_relay.json` in the same folder is gitignored and is used automatically when present.

Related code: `profiles.py` (`normalize`, `validate`, `load`, `save`, `compile_cfg`).

## Top-level fields

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `id` | string | slug of `name` | File stem, e.g. `default_two_way`. Must be unique. |
| `name` | string | required | Label in the GUI dropdown, e.g. `Two-way relay (example)`. |
| `description` | string | `""` | Short explanation shown under the dropdown. |
| `tested` | bool | `false` | If false, the GUI shows an **untested** tag and reminds you to use Dry-run, then Step. |
| `direction` | `"two_way"` or `"one_way"` | `"two_way"` | Two-way: A → B, then B → A, then the next round. One-way: A → B, then wait for new text in A. |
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
| `title_regex` | string[] | `[".*"]` | The window title must match **any** of these regexes. |
| `require_exe_contains` | string | `""` | If set, the process path must contain this (useful when two apps share a title). |
| `exclude_exe_contains` | string | `""` | If set, windows whose process path contains this are ignored. |

The relay picks the largest visible, non-minimised match. Some browser windows use only the **active tab** as the title, so a pattern may not match unless that tab is in front. The picker fills a sensible regex for you (for titles of the form `page - app`, the page part plus the app name).

### `composer`

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `edit_name` | string | `""` | UIA name of the message box. Exact match (case-insensitive), or `re:<regex>`. Blank = the last `Edit` (a `Document` is allowed as a fallback). |

Examples: `Message`, `Prompt`.

### `copy` — how to read the reply

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `mode` | string | `"last_text"` | `after_label`, `last_button`, or `last_text`. |
| `label` | string | `"Writing"` | For `after_label`: the header label on the box to copy. |
| `button` | string | `"Copy"` | Copy button name for `after_label` and `last_button`. |
| `user_msg_copy` | string | `"Copy message"` | For `last_button`: the copy button on **your** message, so the relay takes a Copy **after** that (the reply). |
| `require_after_last_user_msg` | bool | `true` | Enforce the "after the last user-message copy" rule when `mode` is `last_button`. |
| `min_chars` | int | `20` | For `last_text`: ignore shorter Text elements. |
| `block_gap_px` | int | `0` | For `last_text`: also join Text elements within this many pixels of the last one (0 = do not join). |

**Modes:**

- `after_label` — find the last element named `label` and take the `button` on that header row.
- `last_button` — the last `button` (Copy) that appears after the last `user_msg_copy`.
- `last_text` — read the last sufficiently long `Text` element above the composer, through UI Automation. No Copy button required.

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

## Defaults (applied to any missing key)

```json
{
  "name": "App",
  "subtitle": "",
  "window": {
    "title_regex": [".*"],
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
  "ocr_banner": false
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
      "title_regex": ["^Source App$"],
      "require_exe_contains": "",
      "exclude_exe_contains": "TargetApp"
    },
    "composer": { "edit_name": "Message" },
    "copy": { "mode": "after_label", "label": "Writing", "button": "Copy", "user_msg_copy": "Copy message" },
    "busy": { "method": "pixel", "stop_button_regex": "\\bstop\\b|cancel|interrupt" },
    "pixel": { "enabled": true, "idle_ref": "refs/source_idle_button.png", "busy_ref": "refs/source_busy_button.png" },
    "stop_text": "",
    "ocr_banner": false
  },
  "b": {
    "name": "Target window",
    "subtitle": "Target window",
    "window": {
      "title_regex": ["^Target App$"],
      "require_exe_contains": "TargetApp",
      "exclude_exe_contains": ""
    },
    "composer": { "edit_name": "Prompt" },
    "copy": { "mode": "last_button", "button": "Copy", "user_msg_copy": "Copy message" },
    "busy": { "method": "pixel", "stop_button_regex": "\\bstop\\b|cancel|interrupt" },
    "pixel": { "enabled": true, "idle_ref": "refs/target_idle_button.png", "busy_ref": "refs/target_busy_button.png" },
    "stop_text": "usage\\s+limit",
    "ocr_banner": true
  },
  "a_to_b": { "must_match": "" },
  "b_to_a": { "must_match": "" }
}
```

Edit the `window` and `composer` fields (or use **Pick window…** / **Probe…**) so they match the two apps you actually want to relay.

## Validation and safety that is not in the JSON

`profiles.validate` rejects a `direction` other than `two_way` / `one_way`, a `copy.mode` or `busy.method` it does not know, and any regex that does not compile (title patterns, `stop_text`, `stop_button_regex`, `must_match`). Nothing else is checked up front, so test a new profile in Dry-run. The relay then applies the global guards in `config.json` (max rounds, max characters, poll interval, timeouts) and the runtime guards listed in the [user guide](USER_GUIDE.md#safety-guards): no empty text, never the same text twice (keyed `profile_id:role` in `logs/state.json`), composer must be empty, target must not be busy, **F9** always stops.
