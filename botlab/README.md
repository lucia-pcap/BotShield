# BotShield — `botlab`

Documentation for `botlab/`, BotShield's bot evaluation lab. It covers the overall architecture, the role of each file, the five sophistication levels (spanning eight bot variants), the interactive web dashboard, and installation and usage instructions.

---

## Contents

1. [Acronyms and abbreviations](#1-acronyms-and-abbreviations)
2. [Overview](#2-overview)
3. [Project layout and file roles](#3-project-layout-and-file-roles)
4. [The five levels and eight bot variants](#4-the-five-levels-and-eight-bot-variants)
5. [Web dashboard: Command Center (`dashboard/`)](#5-web-dashboard-command-center-dashboard)
6. [Installation, configuration, and usage](#6-installation-configuration-and-usage)
7. [Glossary](#7-glossary)

---

## 1. Acronyms and abbreviations

| Term | Full name | Role in this project |
|---|---|---|
| **API** | *Application Programming Interface* | Backend service (`api/`) that scores user behavior and decides whether an interaction looks human or automated. |
| **CAPTCHA** | *Completely Automated Public Turing test to tell Computers and Humans Apart* | Interactive challenge (Cloudflare Turnstile) shown on borderline or low-evidence cases to confirm a real person is behind the request. |
| **CLI** | *Command-Line Interface* | Text interface for running `botlab` directly from the terminal. |
| **CSS** | *Cascading Style Sheets* | Stylesheet language controlling the visual appearance (colors, fonts, and layout) of a web page. |
| **DOM** | *Document Object Model* | Live tree of elements in a rendered web page (text inputs, buttons, and status messages). |
| **HTML** | *HyperText Markup Language* | Markup language defining the structure and elements of a web page. |
| **HTTP / HTTPS** | *HyperText Transfer Protocol (Secure)* | Communication protocol between a browser or script and a web server. |
| **JS** | *JavaScript* | Programming language executed inside the web browser. |
| **JSON** | *JavaScript Object Notation* | Structured text format used to exchange payloads between the browser, the bots, and the API. |
| **JWT** | *JSON Web Token* | Signed, expiring digital token that the server can cryptographically verify. |
| **LAN** | *Local Area Network* | Local network (for instance, machines connected to the same classroom or lab network). |
| **ML** | *Machine Learning* | Statistical model trained on labeled examples to distinguish human patterns from automated ones. |
| **QWERTY** | QWERTY keyboard layout | Standard keyboard layout whose top letter row begins with `Q-W-E-R-T-Y`. |
| **SDK** | *Software Development Kit* | Client-side JavaScript library (`collector.js`) embedded in the login page that records mouse movement and typing dynamics. |
| **SSE** | *Server-Sent Events* | HTTP streaming channel used by the dashboard backend to push each attempt's result to the browser in real time. |
| **URL** | *Uniform Resource Locator* | Full web address of a page or service endpoint. |

---

## 2. Overview

### 2.1 How BotShield works

For a high-level overview of BotShield, its telemetry pipeline, and its decision logic, see the [main README](../README.md#how-it-works).

### 2.2 API request flow and security

The interaction between the browser, the BotShield API, and the client backend—including token issuance and decision verification—is detailed in the [API README](../api/README.md#2-request-flow). For validation checks and security controls, see the [Security](../api/README.md#6-security) section of that document.

---

## 3. Project layout and file roles

```mermaid
flowchart TD
    CLI["Terminal (cli.py)"] --> RUN["Orchestrator (runner.py)"]
    UI["Web dashboard (dashboard/)"] --> RUN
    RUN --> B_HTTP["Simple HTTP bots (L0a, L0b)"]
    RUN --> B_NAV["Basic browser bots (L1, L2)"]
    RUN --> GEN["Human-behavior generators (timed Plan)"]
    GEN --> EXEC_NAV["Real-browser replay (L3a, L3b)"]
    GEN --> EXEC_FORGE["Direct JSON forgery (L4a, L4b)"]
    B_HTTP & B_NAV & EXEC_NAV & EXEC_FORGE --> COM["Shared code (common/)"]
```

```text
botlab/
├── README.md                   # This document
├── pyproject.toml              # Python package metadata
├── requirements.txt            # Required Python dependencies
├── setup.sh                    # Environment and Playwright browser installer
├── __init__.py                 # Package entry point when importing `botlab`
├── __main__.py                 # Module entry point for `python -m botlab`
├── runner.py                   # Central level registry and bot factory
├── cli.py                      # Command-line interface
├── common/                     # Code shared across all levels
│   ├── __init__.py
│   ├── base.py
│   ├── browser.py
│   ├── config.py
│   ├── labeling.py
│   └── models.py
├── dashboard/                  # Interactive web dashboard (Command Center)
│   ├── __init__.py
│   ├── __main__.py
│   ├── animated-logo.mp4
│   ├── server.py
│   └── static/                 # HTML, client JS, CSS, intro videos, and fonts
├── l0a/                        # __init__.py, bot.py
├── l0b/                        # __init__.py, bot.py, telemetry.py
├── l1/                         # __init__.py, bot.py
├── l2/                         # __init__.py, bot.py, motion.py, patches.py
├── l3a/                        # __init__.py, bot.py, generator.py, plan.py
├── l3b/                        # __init__.py, bot.py, generator.py, keyboard_layout.py, plan.py
├── l4a/                        # __init__.py, bot.py, forge.py
└── l4b/                        # __init__.py, bot.py, forge.py, layout.py
```

### Root files

- **`setup.sh`**: creates the local virtual environment (`.venv`), installs dependencies from `requirements.txt`, adds the repository root to the Python path via a `.pth` file, and downloads the Playwright browsers.
- **`pyproject.toml` and `requirements.txt`**: specify the minimum Python version (`3.10`) and the five libraries used by the lab (`playwright`, `requests`, `pydantic`, `fastapi`, and `uvicorn`).
- **`__init__.py` and `__main__.py`**: expose `botlab` both as an importable Python package and as a runnable CLI module (`python -m botlab`).
- **`runner.py`**: registers all eight bot variants with their names and descriptions, and instantiates the requested bot for both the CLI and the web dashboard.
- **`cli.py`**: parses terminal commands (`list`, `summary`, `run`, `campaign`, and `probe`), runs the corresponding bot, and prints results as plain text or JSON.

### Files in `common/`

- **`config.py`**: stores default target URLs, the default request timeout, the SDK version to emulate, and URL validation that blocks targeting human study endpoints (`/study`, `/web/study`).
- **`models.py`**: defines the shared result schemas for single attempts and multi-credential campaigns.
- **`base.py`**: provides the base class inherited by every bot (single-attempt interface, multi-credential campaign loop, and outcome classification).
- **`browser.py`**: centralizes Playwright helpers for browser-based bots—capturing API responses without interfering with the page, replaying timed mouse and keyboard actions in real time, labeling training sessions, and rendering a red cursor overlay during live demos (`--headed`).
- **`labeling.py`**: handles the training-label cookie for browserless HTTP bots (`L0b`, `L4a`, and `L4b`).

### Files in `dashboard/`

- **`__main__.py` and `__init__.py`**: launch the local web server when running `python -m botlab.dashboard`.
- **`server.py`**: FastAPI backend connecting the dashboard UI to `runner.py` and streaming attempt results live over SSE.
- **`static/index.html`, `app.js`, and `styles.css`**: dashboard interface, evasion/block rate calculations, level selector, live attempt log, and light/dark theme toggle.
- **`static/logo.png`, `favicon.ico`, `intro.webm`, `intro.mp4`, and `fonts/`**: visual assets, fullscreen intro animation, and locally hosted Red Hat fonts so the UI works offline (`animated-logo.mp4` in `dashboard/` is the source video).

---

## 4. The five levels and eight bot variants

Each variant lives in its own package so it can be inspected or modified independently.

### 4.1 `L0a` — Direct HTTP request without telemetry (`l0a/`)

- **What it does**: simulates a brute-force script that posts a username and password directly to `/web/login` without opening a browser or contacting the BotShield API. It can omit the token (`absent`) or send a fabricated one (`fake`). It also includes a security probe (`probe`) that sends a minimal payload straight to `/v1/telemetry` to verify that the API rejects requests without a valid `init_token`.
- **Why it gets caught**: without a genuine `bs_token` signed by the API, the login backend rejects the request before even checking the password.
- **Files**: `bot.py` implements direct credential submission and the API security probe.

### 4.2 `L0b` — HTTP request with empty or robotic telemetry (`l0b/`)

- **What it does**: still browserless, but follows the protocol flow—it requests a real `init_token` from `/v1/init`, posts a schema-valid JSON report to `/v1/telemetry`, and, unless blocked, submits the login with the returned `bs_token`. Supports two modes: `empty` (no keystrokes or mouse events) and `constant` (keystrokes and mouse steps spaced at perfectly uniform intervals).
- **Why it gets caught**: `empty` falls below the minimum keystroke threshold and triggers a CAPTCHA (`abstain`); `constant` exhibits mechanical regularity that the ML model flags as automated.
- **Files**: `telemetry.py` builds the empty or constant JSON payloads; `bot.py` orchestrates `/v1/init`, `/v1/telemetry`, and login submission.

### 4.3 `L1` — Default automated browser (`l1/`)

- **What it does**: launches a real Chromium instance via Playwright, loads the login page (running the genuine `collector.js`), and completes the form using Playwright's default primitives (`fill` and `click`).
- **Why it gets caught**: `fill` injects the entire string at once without firing key events (0 keystrokes), and `click` fires without prior mouse movement, causing the API to abstain and trigger a CAPTCHA. The browser also exposes standard automation fingerprints.
- **Files**: `bot.py` manages browser lifecycle, resolves the login page URL, and performs the default fill-and-click flow.

### 4.4 `L2` — Patched browser with straight-line mouse and fixed typing (`l2/`)

- **What it does**: attempts basic evasion on three fronts—it masks common Chromium automation signals, moves the mouse from a fixed starting point near the top-left corner (`(50, 50)`) to each field in a straight line with slight random jitter, and types character by character at a fixed cadence.
- **Why it gets caught**: the motion remains mechanical—it always starts from the same point, travels at constant speed without acceleration or deceleration, clicks instantaneously at the exact geometric center of each element, and keeps an unnaturally uniform typing rhythm.
- **Files**: `patches.py` applies basic fingerprint patches; `motion.py` computes linear paths with jitter; `bot.py` runs the full login sequence.

### 4.5 `L3a` — Browser with synthetic human biomechanics for training (`l3a/`)

- **What it does**: mimics realistic arm and finger dynamics inside a patched browser. This family is used to train the ML model against advanced bots.
- **How it mimics a human**:
  - Scales movement duration to target distance and size (**Fitts's law**).
  - Moves the pointer along smooth curves (**cubic Bézier curves**) that accelerate smoothly and decelerate into the target (**minimum jerk**).
  - Clicks at varied points near each target's center with realistic press-and-hold durations.
  - Types with asymmetric, variable rhythms (lognormal distribution) and includes **key rollover** (pressing the next key slightly before releasing the previous one, without re-pressing a key that is still held down).
- **Files**: `plan.py` defines the millisecond-level action timeline; `generator.py` implements the mouse and typing models; `bot.py` measures live DOM coordinates and replays the plan in real time.

### 4.6 `L3b` — Browser with alternative biomechanics for evaluation (`l3b/`)

- **What it does**: runs the exact same browser execution flow as `L3a`, but swaps in a different set of neuromuscular models. It is a **held-out test variant** excluded from training to evaluate how well the detector generalizes to unseen bots.
- **How it differs from `L3a`**:
  - **Asymmetric mouse dynamics (Sigma-Lognormal)**: reaches peak velocity before the midpoint and spends longer decelerating and refining aim over the target, with continuous curvature.
  - **Keyboard-aware typing (per-digraph Gamma)**: incorporates a physical QWERTY map so nearby key pairs (like `a` → `s`) are typed faster than distant or cross-hand pairs (like `q` → `m`).
- **Files**: `keyboard_layout.py` defines the QWERTY key map and inter-key distances; `generator.py` implements Sigma-Lognormal paths and distance-aware typing; `plan.py` defines the `Plan` schema for `L3b`; `bot.py` inherits `L3a`'s browser runner and swaps in the `L3b` generator.

### 4.7 `L4a` — Forged human telemetry sent immediately (`l4a/`)

- **What it does**: drops the browser entirely for speed. Generates a human-like plan in Python using the `L3a` model and serializes it into the exact JSON format emitted by `collector.js` (matching integer rounding, mouse throttling, and password redaction).
- **Weaknesses**:
  1. **Inconsistent clock**: requests `init_token` and submits telemetry a few milliseconds later, even though the payload claims several seconds of interaction.
  2. **Guessed coordinates**: because it never renders the page, clicks fall on hardcoded coordinates that do not match the live layout.
- **Files**: `forge.py` converts a synthetic `Plan` into an SDK-compatible JSON payload; `bot.py` fetches `init_token`, forges the telemetry, and posts it immediately over HTTP.

### 4.8 `L4b` — Consistent forgery with live layout measurement and real-time wait (`l4b/`)

- **What it does**: the most sophisticated variant in the lab and—like `L3b`—a **held-out test variant** excluded from training. It still attacks over plain HTTP without running the SDK, but fixes both of `L4a`'s weaknesses:
  1. **One-time layout measurement**: before the first attempt, it briefly opens the page headlessly to measure the exact coordinates of the username input, password input, and submit button, caches those boxes in memory, and closes the browser.
  2. **Consistent clock**: builds the full JSON report first (using the `L3b` model by default), requests `init_token`, and **waits in real time for the declared duration** before submitting the telemetry to the API.
- **Files**: `layout.py` measures and caches real DOM element positions (with fallback coordinates if the page cannot be loaded); `forge.py` builds the telemetry payload over those coordinates (using the `L3b` generator by default, or `L3a` if configured); `bot.py` synchronizes token issuance, real-time waiting, and login submission.

### 4.9 Demo videos

`botlab/` tests the demo login page against bots of increasing sophistication, ranging from plain HTTP requests to forged telemetry designed to mimic human behavior.

#### L0 — Plain HTTP requests

Sends requests with no JavaScript and a missing or fake token (`L0a`), or uses a real token with empty or constant-interval telemetry (`L0b`).

<a href="../media/L0.mp4"><img src="../media/L0.webp" alt="L0 — Plain HTTP bot attack demo" width="100%"></a>

#### L1 — Default Playwright

Standard Playwright automation driving Chromium.

<a href="../media/L1.mp4"><img src="../media/L1.webp" alt="L1 — Default Playwright bot attack demo" width="100%"></a>

#### L2 — Patched fingerprint and jitter

Patched browser fingerprint with uniform typing intervals and jittery, straight-line mouse movements.

<a href="../media/L2.mp4"><img src="../media/L2.webp" alt="L2 — Patched fingerprint bot attack demo" width="100%"></a>

#### L3 — Synthetic human behavior

Minimum-jerk mouse paths governed by Fitts's law with lognormal typing (`L3a`, used for training), and sigma-lognormal mouse paths with gamma-distributed typing (`L3b`, held out for evaluation).

**L3 ×1.0**

<a href="../media/L3-1.0.mp4"><img src="../media/L3-1.0.webp" alt="L3 ×1.0 — Synthetic human bot attack demo" width="100%"></a>

**L3 ×0.6 (slower)**

<a href="../media/L3-0.6.mp4"><img src="../media/L3-0.6.webp" alt="L3 ×0.6 — Slower synthetic human bot attack demo" width="100%"></a>

#### L4 — Forged telemetry

Browserless attacks over HTTP: forged telemetry sent immediately (`L4a`), or timed realistically against the actual page layout after a one-time measurement (`L4b`, held out for evaluation).

<a href="../media/L4.mp4"><img src="../media/L4.webp" alt="L4 — Forged telemetry bot attack demo" width="100%"></a>

---

## 5. Web dashboard: Command Center (`dashboard/`)

For live demonstrations, `botlab` includes a local web dashboard that replaces terminal commands and visualizes BotShield's response to every attack in real time.

### Interface overview

- **Top bar**: displays the active web and API target URLs, connection status, a light/dark theme toggle, and the logo (clicking it plays the fullscreen intro animation).
- **Left panel (selection and launch)**: lists all eight variants and badges the ones that drive a real browser. Includes a **Show the browser window** toggle (opening Chromium with a red dot tracking the bot's cursor) and the **Launch attempt** / **Stop** button.
- **Right panel (controls, rates, and live log)**:
  - **Credentials**: a single `user:password` pair runs one attempt; multiple comma-separated pairs (`demo:1234,admin:admin,…`) launch a sequential credential-stuffing campaign.
  - **Bot behavior controls**: exposes level-specific options (token mode for `L0a` and telemetry mode for `L0b`), along with speed factor and random seed.
  - **Cumulative rates and event log**: streams a live row per attempt showing timestamp, result, level, username, API decision, latency, and session ID, alongside live **Evasion rate** and **Block rate** counters.

### How the dashboard classifies outcomes

In campaigns using invalid passwords, the dashboard distinguishes between an attempt stopped by BotShield and one that bypassed BotShield but failed authentication:

| Outcome | Color | Meaning | Effect on rates |
|---|---|---|---|
| **Passed** | Green | BotShield allowed the bot (`allow`) and the password was correct. | Counts toward **Evasion**. |
| **Login failed** | Amber | BotShield allowed the bot (`allow`), but the password was wrong. | Also counts toward **Evasion** (the bot fooled the detector, even though the credentials failed). |
| **Blocked** | Red | BotShield stopped the bot (`block`, CAPTCHA challenge, or rejected for missing a valid token). | Counts toward **Block rate**. |
| **Error** | Gray | Network failure or unreachable service; BotShield never evaluated the attempt. | Excluded from rate calculations. |

```mermaid
flowchart LR
    INT["Bot attempt"] --> ERR{"Network or service error?"}
    ERR -->|"Yes"| R_ERR["Error (excluded from rates)"]
    ERR -->|"No"| ESC{"Did BotShield let it through?"}
    ESC -->|"No (block, CAPTCHA, or rejected token)"| R_BLK["Blocked"] --> T_BLK["Counts toward Block rate"]
    ESC -->|"Yes (allow)"| KEY{"Valid password?"}
    KEY -->|"Yes"| R_OK["Passed"] --> T_EVA["Counts toward Evasion rate"]
    KEY -->|"No"| R_FAIL["Login failed"] --> T_EVA
```

---

## 6. Installation, configuration, and usage

### 6.1 Installation

```bash
cd botlab
./setup.sh
source .venv/bin/activate
```

### 6.2 Optional environment variables

By default, `botlab` targets the local Docker stack (`http://localhost:8080/web/login` and `http://localhost:8000/v1`). Override the targets with:

| Variable | Purpose | Default |
|---|---|---|
| `BOTSHIELD_WEB_URL` | Target login endpoint URL. | `http://localhost:8080/web/login` |
| `BOTSHIELD_API_URL` | Base URL of the BotShield API. | `http://localhost:8000/v1` |
| `BOTSHIELD_TIMEOUT` | Maximum timeout per request in seconds. | `5.0` |

*(Note: `--label` applies to every level except `L0a`, which sends no telemetry. For `--label` to tag training sessions, the `web_login` server must be running with `BOTSHIELD_COLLECT=1`.)*

### 6.3 Running the web dashboard

```bash
python -m botlab.dashboard                              # Opens at http://127.0.0.1:8800
python -m botlab.dashboard --host 0.0.0.0 --port 9000   # Accessible from other machines on the LAN
```

### 6.4 Running from the command line (CLI)

```bash
# List available levels and status
python -m botlab list
python -m botlab summary

# API security probe (verifies requests without a valid init_token are rejected)
python -m botlab probe --level L0a --token-mode fake

# Run individual attempts
python -m botlab run --level L0a --token-mode absent
python -m botlab run --level L0b --telemetry-mode constant
python -m botlab run --level L1 --headed
python -m botlab run --level L2 --headed
python -m botlab run --level L3a --seed 42 --headed
python -m botlab run --level L3b --seed 42 --headed
python -m botlab run --level L4a --seed 42 --json
python -m botlab run --level L4b --seed 42 --label

# Run a multi-credential campaign
python -m botlab campaign --level L3a --credentials demo:1234,admin:admin,guest:guest --headed
```

---

## 7. Glossary

| Term | Meaning |
|---|---|
| **Telemetry** | JSON report containing the typing timings, mouse trajectories, and clicks recorded during a login attempt. |
| **`init_token`** | Single-use token issued by the API on page load that authorizes submitting one telemetry report. |
| **`bs_token`** | Signed receipt returned by the API after scoring telemetry, verified by the login backend before checking credentials. |
| **Plan** | Millisecond-level script specifying the sequence of mouse movements, clicks, and keystrokes for an attempt. |
| **Forging** | Constructing the SDK telemetry JSON directly in Python without opening a browser during the attack. |
| **Consistent clock** | Agreement between the real wall-clock time elapsed from `init_token` issuance to telemetry submission and the duration declared inside the report. |
| **Rollover** | Keystroke overlap during fast typing: pressing the next key a few milliseconds before releasing the previous one. |
| **Digraph** | Pair of consecutive characters; their physical distance on the keyboard affects the transition time between them. |
| **Held-out variant** | Bot level (`L3b` or `L4b`) excluded from ML training so the detector can be evaluated against previously unseen bots. |
