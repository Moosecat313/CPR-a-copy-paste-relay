# Configuration reference

`config.json` sits next to `CopyPasteRelay.exe` and holds global settings; per-window settings live in `profiles\*.json`. Most settings are available in the app's Settings page.

## config.json

### Top-level keys

| Key | Default | Meaning |
|-----|---------|---------|
| `poll_interval_s` | `2.0` | Seconds between polls when checking window state. |
| `heartbeat_polls` | `15` | Number of polls before a heartbeat signal is emitted. |
| `dry_run` | `true` | When true, CPR runs through all steps without actually copying or pasting. |
| `pixel_check` | `true` | Enable pixel-based checks (button state, busy detection). |

### button

| Key | Default | Meaning |
|-----|---------|---------|
| `search_frac` | `[0.45, 0.86, 1.0, 1.0]` | Fraction of the window (x0, y0, x1, y1) to search for the round blue composer button. |
| `hsv_lo` | `[95, 110, 110]` | Lower HSV bounds (hue 0–179, saturation and value 0–255) for the button colour. |
| `hsv_hi` | `[130, 255, 255]` | Upper HSV bounds for the button colour. |
| `min_area` | `350` | Minimum pixel area to accept a button candidate. |
| `max_area` | `3500` | Maximum pixel area to accept a button candidate. |
| `min_circularity` | `0.8` | Minimum circularity score for the detected button shape. |
| `stop_fill_min` | `0.75` | Minimum fill ratio for the stop button state. |
| `stop_aspect_min` | `0.75` | Minimum aspect ratio for the stop button state. |
| `stop_aspect_max` | `1.33` | Maximum aspect ratio for the stop button state. |
| `idle_template_threshold` | `0.8` | Template match threshold for the idle button image. |

### ocr

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `true` | Enable OCR reading of on-screen text. |
| `scale` | `2` | Upscale factor applied before OCR for better accuracy. |
| `engine` | `"system"` | Which offline OCR engine reads pixels: `system` (the OCR built into Windows), `bundled` (the small engine shipped inside CPR, English) or `auto` (Windows OCR, or the bundled engine when Windows has none). If the chosen engine can't load, CPR uses the other one. Both run on this PC only. |
| `bundled_scale` | `1` | Upscale factor for the bundled engine (it reads normal-size screen text well at 1). |
| `above_button_px` | `[700, 60]` | Region measured upward from the blue button centre (height, width in pixels) used for text extraction. |
| `banner_strip_above_button_px` | `[180, 60]` | Strip region measured upward from the button centre (height, width in pixels) used for banner detection. |

### uia

| Key | Default | Meaning |
|-----|---------|---------|
| `min_elements` | `60` | Minimum UIA element count to consider the window accessible. |
| `banner_max_gap_px` | `150` | Maximum pixel gap to associate a UIA element with the banner region. |
| `copy_click_fallback` | `true` | Fall back to clicking the copy button if UIA text extraction fails. |
| `paste_value_fallback` | `true` | Fall back to setting the paste value directly if UIA paste fails. |
| `paste_wait_s` | `4` | Seconds to wait after pasting before verifying. |
| `sent_wait_s` | `8` | Seconds to wait after sending before checking for a reply. |

### waits

| Key | Default | Meaning |
|-----|---------|---------|
| `busy_start_timeout_s` | `90` | Seconds to wait for the source to enter a busy state before giving up. |
| `stable_polls` | `3` | Number of consecutive polls with unchanged text to consider the reply stable. |
| `copy_wait_s` | `3` | Seconds to wait after copying before proceeding. |
| `a_timeout_s` | `1800` | Maximum seconds to wait for the source (A) to finish its reply. |
| `b_timeout_s` | `14400` | Maximum seconds to wait for the target (B) to finish processing. |
| `settle_s` | `1.0` | Seconds CPR re-reads the source before taking a reply; if the text changed it waits for the reply to finish again. With `settle_auto` this is the lowest wait CPR ever uses. |
| `settle_auto` | `true` | Learn the settle wait per window from the pauses seen inside its replies (longest recent pause × 1.25 + 0.25 s), kept between `settle_s` and `settle_max_s` and stored in `logs/settle.json`. `false` = always `settle_s`. |
| `settle_max_s` | `10.0` | Upper limit for the learned settle wait. |
| `turn_cooldown_s` | `1.5` | Two-way: after CPR sends into a window it leaves that window alone this long, so the app's copy of CPR's message appears before CPR looks for the reply. |

### safety

| Key | Default | Meaning |
|-----|---------|---------|
| `max_rounds` | `1` | Maximum relay rounds per run before CPR stops. |
| `max_chars` | `60000` | Maximum character length of relayed text; longer text is truncated. |
| `sensitive_guard` | `true` | Pause if sensitive content is detected in the relayed text. |
| `pause_on_user_activity` | `true` | Pause the relay when user activity is detected in the window. |
| `autostart_countdown_s` | `5` | Seconds of countdown before a run starts automatically. |

### privacy

| Key | Default | Meaning |
|-----|---------|---------|
| `save_full_text` | `true` | Keep each relayed text in `logs/rounds` (deleted after `keep_days`; 0 = keep forever). |
| `log_text_preview` | `false` | Write the first line of each relayed text to `relay.log`. |
| `keep_days` | `30` | Days to keep saved relay texts before deletion. |
| `restore_clipboard` | `true` | Restore the original clipboard content after a relay. |
| `hide_from_clipboard_history` | `true` | Attempt to hide relayed text from the system clipboard history. |

### ui

| Key | Default | Meaning |
|-----|---------|---------|
| `first_run_done` | `false` | Set to true after the first-run wizard completes. |
| `text_scale` | `1.0` | Scale factor for UI text rendering. |
| `show_advanced` | `false` | Show advanced settings in the Settings page. |
| `reduce_motion` | `false` | Turn off short animations in the UI. |

### paths

| Key | Default | Meaning |
|-----|---------|---------|
| `log` | `logs/relay.log` | Path to the main log file. |
| `shots` | `shots` | Directory for screenshot captures. |
| `rounds` | `logs/rounds` | Directory for saved relay text files. |
| `state` | `logs/state.json` | Path to the persisted state file. |

### hotkeys

| Key | Default | Meaning |
|-----|---------|---------|
| `stop` | `F9` | Global hotkey to stop the current run (registered only while a run is active). |
| `pause` | `F8` | Global hotkey to pause the current run (registered only while a run is active). |
| `confirm` | `F7` | Global hotkey to confirm a Step prompt (registered only while a prompt waits). |
| `start` | `Ctrl+Alt+F9` | Global hotkey to open the Safety check from any app; empty string means off. |

## Profiles (profiles\*.json)

Each profile file defines one relay connection. Endpoints `a` and `b` share the same shape.

### Top-level profile keys

| Key | Default | Meaning |
|-----|---------|---------|
| `id` | derived from name | Unique slug identifier for the profile. |
| `name` | — | Human-readable profile name. |
| `description` | `""` | Free-text description of the connection. |
| `tested` | `false` | Whether the profile has been verified to work. |
| `direction` | `"two_way"` | Relay direction: `two_way`, `a_to_b`, or `b_to_a`. |
| `wait_for_me` | `true` | When a timeout occurs, pause the run and wait for the user instead of halting. |
| `a_to_b.must_match` | `""` | Regex the copied text must match before pasting into B. |
| `b_to_a.must_match` | `""` | Regex the copied text must match before pasting into A. |

### window (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| `title_regex` | e.g. `["^Source App$"]` | List of regex patterns matched against the window title. |
| `require_exe_contains` | `""` | If non-empty, the window's executable name must contain this string. |
| `exclude_exe_contains` | `""` | If non-empty, the window's executable name must not contain this string. |

### composer (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| `edit_name` | `"Message"` / `"Prompt"` | UIA name of the text input (composer) element. Empty = CPR picks the chat box by position (the lowest visible edit box in the window). |

### copy (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| `mode` | `"after_label"` / `"last_button"` | Strategy for locating the copy button: `after_label` finds it after a text label, `last_button` uses the last copy button in the window. |
| `label` | `"Writing"` | Text label to search for when mode is `after_label`. |
| `button` | `"Copy"` | UIA name of the copy button. |
| `user_msg_copy` | `"Copy message"` | UIA name of the copy button on user messages. |
| `require_after_last_user_msg` | `true` | Only copy if the copy button appears after the last user message. |

### busy (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| `method` | `"pixel"` | Method used to detect busy state (`pixel` or `uia`). |
| `stop_button_regex` | `\bstop\b\|cancel\|interrupt` | Regex matched against the stop button text to detect busy state. |
| `text_stable_s` | not set | Seconds the reply text must stay unchanged to count as finished; overrides `text_stable_polls` × `poll_interval_s`. |

### pixel (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `true` | Enable pixel-based busy detection for this endpoint. |
| `idle_ref` | e.g. `"refs/source_idle_button.png"` | Path to the reference image of the idle button state. |
| `busy_ref` | `""` | Path to the reference image of the busy button state (optional). |

### stop_text (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| *(value)* | e.g. `r"usage\s+limit"` | Regex matched against OCR text; if found, the endpoint is considered stopped. |

### ocr_banner (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| *(value)* | `true` | Enable OCR banner detection for this endpoint. |

### message_item_regex (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| *(value)* | — | Regex to identify message items in the UIA tree. |

### hand_off (per endpoint)

| Key | Default | Meaning |
|-----|---------|---------|
| *(value)* | — | Configuration for handing off control between endpoints. |

## Tips

- Keep `dry_run` set to `true` for the first run of any new profile to verify window detection and button matching without side effects.
- If replies pause in the middle while they stream, raise `text_stable_s` in the busy section of the relevant endpoint so CPR does not copy mid-stream.
- Never put secrets (API keys, tokens) in profile files; profiles are plain JSON and may be shared or committed.
- Use `a_to_b.must_match` and `b_to_a.must_match` to filter relayed text and avoid pasting irrelevant content.
- Set `wait_for_me` to `true` if you want CPR to pause on timeout rather than abort, giving you time to intervene.
