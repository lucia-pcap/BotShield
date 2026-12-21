# BotShield — `hg_features`

Documentation of the `packages/hg_features/` package, BotShield's feature extractor. It describes how the package works, the role of each file, the telemetry format it receives, the 41 features it computes, how sessions are labelled and how to use it.

---

## Contents

1. [Acronyms](#1-acronyms)
2. [Overview](#2-overview)
3. [Structure and role of each file](#3-structure-and-role-of-each-file)
4. [Input format: the SDK telemetry](#4-input-format-the-sdk-telemetry)
5. [The 41 features](#5-the-41-features)
6. [Metadata, labels and flags](#6-metadata-labels-and-flags)
7. [Usage](#7-usage)
8. [Glossary](#8-glossary)

---

## 1. Acronyms

| Acronym | Full name | Meaning in this project |
|---|---|---|
| **API** | *Application Programming Interface* | Server-side service (`api/`) that uses this package to compute the features of each session in real time. |
| **CSV** | *Comma-Separated Values* | Text file with one row per session and one column per feature, used to train the model. |
| **CV** | *Coefficient of Variation* | Standard deviation divided by the mean. Measures how regular a time series is. |
| **DD** | *Down-Down* | Time between pressing a key and pressing the next one. |
| **DOM** | *Document Object Model* | Tree of elements of the page; a bot can write text straight into it without pressing keys. |
| **JSON** | *JavaScript Object Notation* | Format of the telemetry the SDK sends and this package receives as input. |
| **ML** | *Machine Learning* | Statistical model trained on examples to tell human patterns from automated ones. |
| **NaN** | *Not a Number* | Value of a feature that could not be computed (for example, with no mouse movement). |
| **SDK** | *Software Development Kit* | JavaScript script (`collector.js`) embedded in the login page that measures how the mouse moves and how the user types. |
| **UD** | *Up-Down* | Time between releasing a key and pressing the next one; negative when the two keys overlap. |

---

## 2. Overview

### 2.1 How BotShield works

For an overview of the system, the telemetry and BotShield's decisions, see [the main README](../../README.md#how-it-works).

### 2.2 Where the package is used

`hg_features` turns the JSON the SDK sends into a row of numeric features. **The same code is used in two places**, which guarantees the model gets exactly the same data when it is trained and when it decides:

- **In the API** (`api/scoring/model.py`): for each `POST /v1/telemetry`, it computes the session features and passes them to the model.
- **In training** (`ml/`): it turns the labelled and synthetic sessions into the CSV files the model is trained on.

The `FEATURES_VERSION` constant (currently `0.2.0`) is stored inside the trained model. If it ever stops matching the package version, both the API and `ml/predict.py` warn that the model must be retrained.

The package only uses the Python standard library (3.10 or later) and has no external dependencies.

---

## 3. Structure and role of each file

```mermaid
flowchart TD
    JSON["SDK JSON"] --> AD["Adapter (adapter.py)"]
    AD --> SES["Normalised session (Session)"]
    SES --> FT["Feature computation (features.py)"]
    FT --> EX["extract_features() (__init__.py)"]
    EX --> API["API: real-time score"]
    EX --> ROW["build_row(): metadata + label + features"]
    ROW --> CSV["Training CSV (append_csv / cli.py)"]
```

```text
packages/hg_features/
├── README.md                   # This document
├── __init__.py                 # Public functions, feature version and metadata columns
├── adapter.py                  # Turns the SDK JSON into a stable internal structure
├── features.py                 # Computes every feature and flag
└── cli.py                      # Rebuilds a CSV from a folder of JSON files
```

### Role of each file

- **`__init__.py`**: exposes the functions the API and `ml/` use:
  - `extract_features(data)`: SDK JSON → dictionary with every feature and flag.
  - `build_row(data, received_at, label)`: adds the session metadata and the label to the features.
  - `append_csv(path, row)`: appends a row to a CSV and writes the header if the file is new.
  - `label_from_source(source)`: translates the session origin into `human`, `bot` or `unknown`.
  - `FEATURES_VERSION` and `META_COLUMNS`: computation version and columns that do not go into the model.
- **`adapter.py`**: reads the SDK JSON (schema version 1) and turns it into `Session`, `Key`, `MouseSample`, `Click` and `FormEvent` objects. It sorts the events by time, rebuilds the absolute mouse positions from the increments and also accepts older SDK formats. If the JSON schema changes, only a new adapter is needed: the features do not have to change.
- **`features.py`**: has one pure function per group (`keyboard`, `form`, `timing`, `clicks`, `mouse` and `flags`) that takes a `Session` and returns a dictionary. When a feature cannot be computed, it is `NaN`.
- **`cli.py`**: rebuilds a complete CSV from a folder of JSON files, useful when the computation of a feature changes.

---

## 4. Input format: the SDK telemetry

The SDK never sends the text typed: only timings, positions and key types. All times are in milliseconds since the page loaded and positions are in window pixels.

| Field | Content | How the adapter reads it |
|---|---|---|
| `keys.user`, `keys.pass`, `keys.other` | One entry per key: `[keydown, keyup, category, distance]` | Sorted by `keydown`; an empty `keyup` means the key was still pressed on submit (for example, `Enter`). |
| `mouse` | First point (`t0`, `x0`, `y0`) and lists of `dt`, `dx` and `dy` increments | The absolute cursor path is rebuilt. |
| `clicks` | `[down, up, x, y, button, pointer type, field]` | Sorted by `down`; `field` is `user`, `pass`, `submit` or empty (click outside the form). |
| `form` | `[type, t, field, input type]` with `focus`, `input`, `autofill`, `paste`, `blur` and `submit` | Sorted by time. |
| `meta` | SDK version, `t_first_input`, `t_submit`, `t_attempt_start`, field positions (`targets`), untrusted events and pointer type | If the window is resized, the last field positions stored in `env` are used. |

The **category** of each key says whether it is a letter (`L`), a digit (`D`), a space (`SP`), a symbol (`S`), a password character (`K`, which the SDK does not break down, for privacy) or a control key (`TAB`, `ENTER`, `SHIFT`, `MOD`, `BACK`…). The **distance** (0 to 3) says how far the key is from the previous one on a QWERTY keyboard.

---

## 5. The 41 features

Keyboard features only take into account the keys that type a character in the username and password fields. Shortcuts (for example, `Ctrl+V`) and control keys are discarded. Statistics need at least 3 values; with fewer, they are `NaN`.

### 5.1 Keyboard (14)

| Feature | What it measures |
|---|---|
| `n_keys` | Number of keys that type into the username and password fields. |
| `hold_median` | Median time each key is held down. |
| `hold_p10`, `hold_p90` | 10th and 90th percentiles of the hold time: the shortest and longest presses. |
| `hold_std` | Standard deviation of the hold time. |
| `dd_median` | Median time between pressing two consecutive keys in the same field. |
| `dd_cv` | Coefficient of variation of that time: a value close to 0 means a rhythm too steady to be human. |
| `ud_median` | Median time between releasing a key and pressing the next one. |
| `rollover_ratio` | Share of key pairs that overlap (the next key is pressed before the previous one is released). |
| `fast_dd_ratio` | Share of intervals between keys under 50 ms. |
| `fast_hold_ratio` | Share of presses under 50 ms. |
| `timing_entropy` | Entropy of the intervals between keys grouped in 25 ms bins: the more varied, the higher. |
| `dist_ratio` | In the username field, ratio between the time to reach a distant key and a nearby one. A person takes longer to reach a distant key. |
| `typing_speed` | Keys per second, from the first to the last. |

### 5.2 Form (6)

| Feature | What it measures |
|---|---|
| `inputs_without_key` | Share of text that appears in the field with no key pressed right before, as when a bot writes straight into the DOM. |
| `has_autofill` | `1` if the browser or a password manager filled in a field. |
| `has_paste` | `1` if text was pasted. |
| `n_deletes` | Number of deletions. |
| `delete_ratio` | Deletions relative to the number of characters typed. |
| `n_field_switches` | Number of field changes. |

### 5.3 Timing (4)

| Feature | What it measures |
|---|---|
| `t_first_input` | Time from the start of the attempt to the first input. On a second attempt, it counts from the start of that attempt. |
| `t_fill` | Time from the first input to the form submit. |
| `t_user_to_pass` | Pause between the last username key and the first password key. |
| `t_last_key_to_submit` | Pause between the last key release and the submit. |

### 5.4 Clicks (7)

| Feature | What it measures |
|---|---|
| `n_clicks` | Number of clicks. |
| `n_clicks_outside` | Clicks outside the fields and the button. |
| `click_dur_median` | Median time the mouse button is held down. |
| `submit_rel_x`, `submit_rel_y` | Position of the click inside the submit button, from 0 to 1 on each axis. |
| `submit_center_dist` | Distance from the click to the centre of the submit button: simple bots click exactly in the centre. |
| `submit_via_click` | `1` if the form was submitted by clicking the button rather than with `Enter`. |

### 5.5 Mouse (10)

For each click, the mouse movement right before it is taken, going back until a pause longer than 400 ms. The features are the mean over all the movements of the session (except `speed_max`, which is the maximum).

| Feature | What it measures |
|---|---|
| `path_length` | Length of the cursor path up to the click. |
| `efficiency` | Straight-line distance divided by the path: `1` is a perfectly straight line. |
| `max_deviation` | Largest distance between the path and the straight line. |
| `move_duration` | Duration of the movement up to the click. |
| `speed_mean` | Mean speed of the movement. |
| `speed_max` | Maximum speed over the whole session. |
| `n_speed_peaks` | Number of speed peaks: a person makes one main movement and small corrections. |
| `peak_time_ratio` | When the speed peak happens within the movement, from 0 (start) to 1 (end). |
| `pause_before_click` | Time between the last cursor movement and the click. |
| `click_without_move` | Share of clicks with no cursor movement in the previous second. |

### 5.6 Thresholds

The fixed values the computation uses are at the top of `features.py`:

| Constant | Value | Use |
|---|---|---|
| `MIN_VALUES` | `3` | Minimum number of values to compute a statistic. |
| `FAST_MS` | `50` ms | Limit below which a press or an interval is considered too fast. |
| `ENTROPY_BIN_MS` | `25` ms | Bin width for the entropy. |
| `KEY_INPUT_WINDOW_MS` | `50` ms | Window in which a text input is considered produced by a key. |
| `ACTION_GAP_MS` | `400` ms | Pause that separates two mouse movements. |
| `SUBMIT_CLICK_MS` | `500` ms | Margin between the click on the button and the submit. |
| `NO_MOVE_MS` | `1000` ms | Time with no movement before a click to count it as «without movement». |

---

## 6. Metadata, labels and flags

### 6.1 Metadata columns

`build_row()` adds nine columns before the features that identify the session and **do not go into the model**:

| Column | Content |
|---|---|
| `sid` | Session id. |
| `attempt` | Attempt number within the same page. |
| `schema_version`, `sdk_version` | JSON schema and SDK versions. |
| `features_version` | `hg_features` version the row was computed with. |
| `received_at` | When the session was received. |
| `label` | `human`, `bot` or `unknown`. |
| `source` | Origin of the session, for example `study:maria` or `botlab:l2`. |
| `subject` | Part of the origin after the colon: the person's alias or the bot level. |

### 6.2 Labelling

If no explicit label is given, `build_row()` takes it from the `_collect.source` field the server stores inside the telemetry from the `bs_source` cookie:

| Origin | Label |
|---|---|
| `study:<alias>` (entered through `/web/study`) | `human` |
| `botlab:<level>` (entered through `/web/botlab`) | `bot` |
| Anything else | `unknown` |

The full labelling process is explained in the [`ml` README](../../ml/README.md#41-labelling).

### 6.3 Flags

`extract_features()` also returns four flags with the `flag_` prefix. They are there to check data quality, but **do not go into the model**:

| Flag | Meaning |
|---|---|
| `flag_untrusted` | The browser marked some event as not generated by the user. |
| `flag_truncated` | The SDK dropped the oldest mouse samples because the 2,000 limit was exceeded. |
| `flag_dt_unreliable` | More than half of the mouse time increments are 0, so the speeds are not reliable. |
| `flag_device` | Main pointer type of the device: `fine` (mouse or trackpad), `coarse` (touch screen) or `none`. |

---

## 7. Usage

### 7.1 From Python

```python
import sys
from pathlib import Path
sys.path.insert(0, "packages")          # from the repository root

from hg_features import extract_features, build_row, append_csv

features = extract_features(data)                   # data: SDK JSON as a dict
row = build_row(data, received_at="2026-11-24")     # metadata + label + features
append_csv(Path("data/features.csv"), row)
```

### 7.2 From the command line

```bash
# Rebuilds a CSV from every JSON file in a folder (from the repository root)
PYTHONPATH=packages python -m hg_features.cli data/raw data/features.csv
```

*(Note: if the computation of any feature changes, bump `FEATURES_VERSION`, rebuild the CSV files and retrain the model. Otherwise the API will warn that the model was trained with a different version.)*

---

## 8. Glossary

| Term | Meaning |
|---|---|
| **Feature** | Numeric value computed from the telemetry that describes one aspect of the behaviour. |
| **Telemetry** | JSON report with the typing timings, mouse movements and clicks recorded during a login attempt. |
| **Session** | A full login attempt with its telemetry. |
| **Hold** | Time between pressing and releasing the same key. |
| **Rollover** | Pressing the next key before releasing the previous one, common when typing fast. |
| **Entropy** | Measure of how varied a series of values is: low when the intervals repeat. |
| **Efficiency** | Ratio between the straight line and the real cursor path up to a click. |
| **Adapter** | Layer that translates the SDK JSON format into an internal structure that does not depend on the SDK version. |
| **Flag** | Informative column about the quality of the session that does not go into the model. |
