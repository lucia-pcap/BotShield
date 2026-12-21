# BotShield — `botlab`

Documentation of the `botlab/` package, BotShield's bot lab. It describes how the system works, the role of each file, the five sophistication levels with eight bot variants, the interactive web dashboard and how to use it.

---

## Contents

1. [Acronyms](#1-acronyms)
2. [Overview](#2-overview)
3. [Structure and role of each file](#3-structure-and-role-of-each-file)
4. [The five levels and eight bot variants](#4-the-five-levels-and-eight-bot-variants)
5. [Web dashboard: Command Center (`dashboard/`)](#5-web-dashboard-command-center-dashboard)
6. [Installation, configuration and usage](#6-installation-configuration-and-usage)
7. [Glossary](#7-glossary)

---

## 1. Acronyms

| Acronym | Full name | Meaning in this project |
|---|---|---|
| **API** | *Application Programming Interface* | Server-side service (`api/`) that analyses the user's behaviour and decides whether it looks human or bot. |
| **CAPTCHA** | *Completely Automated Public Turing test to tell Computers and Humans Apart* | Interactive test (Cloudflare Turnstile) the site shows in doubtful cases to confirm there is a person behind it. |
| **CLI** | *Command-Line Interface* | Text interface to run `botlab` with commands in the terminal. |
| **CSS** | *Cascading Style Sheets* | Language that defines the look (colours, fonts and layout) of a web page. |
| **DOM** | *Document Object Model* | Tree of visible elements of a loaded web page (text boxes, buttons and messages). |
| **HTML** | *HyperText Markup Language* | Language that defines the content and elements of a web page. |
| **HTTP / HTTPS** | *HyperText Transfer Protocol (Secure)* | Communication protocol between a browser or script and a web server. |
| **JS** | *JavaScript* | Programming language that runs inside the web browser. |
| **JSON** | *JavaScript Object Notation* | Structured text format used to send data between the browser, the bots and the API. |
| **JWT** | *JSON Web Token* | Signed digital pass with an expiry date that the server can verify. |
| **LAN** | *Local Area Network* | Local network (for example, the computers connected to the same classroom network). |
| **ML** | *Machine Learning* | Statistical model trained on examples to tell human patterns from automated ones. |
| **QWERTY** | QWERTY keyboard layout | Layout in which the first six letters of the top row spell «QWERTY». |
| **SDK** | *Software Development Kit* | JavaScript script (`collector.js`) embedded in the login page that measures how the mouse moves and how the user types. |
| **SSE** | *Server-Sent Events* | HTTP channel through which the dashboard server sends the browser the result of each attempt in real time. |
| **URL** | *Uniform Resource Locator* | Full address of a web page or service. |

---

## 2. Overview

### 2.1 How BotShield works

For an overview of the system, the telemetry and BotShield's decisions, see [the main README](../README.md#how-it-works).

### 2.2 Request flow and API security

The circuit between the browser, the API and the client backend, including the tokens and the decision verification, is explained in the [API README](../api/README.md#2-request-flow). For the details of the checks and security measures, see its [Security](../api/README.md#6-security) section too.

---

## 3. Structure and role of each file

```mermaid
flowchart TD
    CLI["Terminal (cli.py)"] --> RUN["Orchestrator (runner.py)"]
    UI["Web dashboard (dashboard/)"] --> RUN
    RUN --> B_HTTP["Simple HTTP bots (L0a, L0b)"]
    RUN --> B_NAV["Basic browser bots (L1, L2)"]
    RUN --> GEN["Human behaviour generators (Plan in ms)"]
    GEN --> EXEC_NAV["Run in a real browser (L3a, L3b)"]
    GEN --> EXEC_FORGE["Direct JSON forgery (L4a, L4b)"]
    B_HTTP & B_NAV & EXEC_NAV & EXEC_FORGE --> COM["Shared code (common/)"]
```

```text
botlab/
├── README.md                   # This document
├── pyproject.toml              # Python package metadata
├── requirements.txt            # Required libraries
├── setup.sh                    # Sets up the environment and the browsers
├── __init__.py                 # Entry point when importing `botlab` from Python
├── __main__.py                 # Entry point when running `python -m botlab`
├── runner.py                   # Central catalogue of levels and bot creation
├── cli.py                      # Command-line interface (terminal)
├── common/                     # Code shared by every level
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
│   └── static/                 # Web page, UI logic, styles, videos and fonts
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

- **`setup.sh`**: creates the local virtual environment (`.venv`), installs the dependencies from `requirements.txt` and downloads the Playwright browsers.
- **`pyproject.toml` and `requirements.txt`**: set the minimum Python version (`3.10`) and the five libraries the lab uses (`playwright`, `requests`, `pydantic`, `fastapi` and `uvicorn`).
- **`__init__.py` and `__main__.py`**: let you use `botlab` as a library from other Python scripts or run it as a command from the terminal.
- **`runner.py`**: registers the eight available variants with their name and description, and creates the requested bot for both the CLI and the web dashboard.
- **`cli.py`**: handles the terminal commands (`list`, `summary`, `run`, `campaign` and `probe`), runs the matching bot and prints the result as text or JSON.

### `common/` files

- **`config.py`**: holds the default target server URLs, the SDK version to imitate and the check that refuses to target `/study`.
- **`models.py`**: defines the common format of the results of a single attempt and of a multi-attempt campaign.
- **`base.py`**: defines the common template every bot inherits from (running an attempt, a campaign loop over several credentials and classifying the results).
- **`browser.py`**: groups the Playwright helpers for the browser bots: capturing the API responses without interfering with the page, replaying mouse and keyboard movements in real time, labelling the session and drawing a red pointer during demos (`--headed`).
- **`labeling.py`**: handles the training label cookie for the bots that work over HTTP without a browser (`L0b`, `L4a` and `L4b`).

### `dashboard/` files

- **`__main__.py` and `__init__.py`**: start the local web server when running `python -m botlab.dashboard`.
- **`server.py`**: FastAPI server that connects the web page buttons to `runner.py` and streams the result of each attempt live through SSE.
- **`static/index.html`, `app.js` and `styles.css`**: the dashboard UI, evasion and block rate computation, level picker, live log and light/dark theme switch.
- **`static/logo.png`, `favicon.ico`, `intro.webm`, `intro.mp4` and `fonts/`**: graphics, full-screen intro video and locally hosted Red Hat typefaces so it works offline (`animated-logo.mp4` is the original video file).

---

## 4. The five levels and eight bot variants

Each variant lives in its own folder so it can be studied or changed on its own.

### 4.1 `L0a` — Direct HTTP request without telemetry (`l0a/`)

- **What it is**: simulates a brute-force script that sends the username and password to `/web/login` without opening the site or talking to the BotShield API. It can send the request with no receipt (`absent`) or with a made-up one (`fake`). It also includes a probe (`probe`) that sends empty data to the API to check that it always requires a valid pass.
- **Why it is detected**: since it carries no genuine `bs_token` receipt from the API, the web server rejects the request before checking the password.
- **Files**: `bot.py` implements the direct credential submission and the security probe against the API.

### 4.2 `L0b` — HTTP request with empty or robotic telemetry (`l0b/`)

- **What it is**: still no browser, but it follows the protocol steps: it requests a real pass from `/v1/init`, sends a valid JSON report to `/v1/telemetry` and uses the receipt it gets to try the login. It has two modes: `empty` (report with no keys or movement) and `constant` (keys and mouse steps repeated at identical intervals).
- **Why it is detected**: the empty mode does not reach the minimum number of keys and is held for a CAPTCHA (`abstain`). The constant mode shows a regularity too precise to be human, which the ML model flags as a bot.
- **Files**: `telemetry.py` builds the empty or constant JSON reports; `bot.py` coordinates the pass request, the telemetry submission and the login.

### 4.3 `L1` — Default automated browser (`l1/`)

- **What it is**: opens a real Chromium browser with Playwright, loads the login page (where the genuine `collector.js` runs) and fills in the form with the direct automation functions (`fill` to type and `click` to submit).
- **Why it is detected**: `fill` pastes the whole text at once without pressing keys (0 keyboard events) and clicks without having moved the mouse across the screen, which triggers a CAPTCHA. The browser also shows signs that it is automated.
- **Files**: `bot.py` opens the browser, turns the login URL into the page URL and runs the direct fill.

### 4.4 `L2` — Disguised browser with straight lines and fixed typing (`l2/`)

- **What it is**: tries to hide the automation in three ways: it hides the basic signs that give away automated Chromium, moves the mouse from a corner to each field in a straight line with small random variations (*jitter*), and types letter by letter at a fixed speed.
- **Why it is detected**: its behaviour is still mechanical: it always starts from the same point, moves at constant speed without speeding up or slowing down, clicks instantly at the exact geometric centre of each button and keeps the same rhythm between all the letters.
- **Files**: `patches.py` applies the basic browser disguise; `motion.py` computes the straight path with small variations; `bot.py` runs the full login sequence.

### 4.5 `L3a` — Browser with human biomechanics, for training (`l3a/`)

- **What it is**: mimics the real movement of the arm and fingers in a disguised browser. It is used to train the ML model against advanced bots.
- **How it imitates a person**:
  - Computes how long each movement should last from the distance and the size of the button (**Fitts's law**).
  - Moves the mouse along smooth arcs (**Bézier curves**): it starts slowly, speeds up in the middle and slows down on arrival (**minimum jerk**).
  - Clicks at varied points near the centre, holding the button down for a moment.
  - Types with variable, asymmetric rhythms (lognormal distribution) and includes **key overlap** (*rollover*: pressing the next letter a moment before releasing the previous one, never pressing a key that is still down).
- **Files**: `plan.py` defines the format of the action script in milliseconds; `generator.py` holds the mouse and keyboard maths; `bot.py` measures where the fields are on the page and replays the script in real time.

### 4.6 `L3b` — Browser with alternative biomechanics, for evaluation (`l3b/`)

- **What it is**: replays the same browser flow as `L3a`, but swaps the equations for other neuromuscular models. It is a **variant held out of training** used to evaluate how well the detector generalises.
- **How it differs from `L3a`**:
  - **Asymmetric mouse (Sigma-Lognormal)**: reaches top speed before halfway and spends more time braking and fine-tuning its aim on the button, with continuous direction changes.
  - **Typing based on the physical keyboard (Gamma per digraph)**: includes a QWERTY keyboard map and takes less time to press two nearby letters (like `a` and `s`) than two distant ones or ones typed with different hands (like `q` and `m`).
- **Files**: `keyboard_layout.py` holds the physical QWERTY map and the distances between key pairs; `generator.py` implements the Sigma-Lognormal movement and distance-based typing; `plan.py` defines the script; `bot.py` reuses the `L3a` browser and only changes the generator.

### 4.7 `L4a` — Forged human telemetry sent instantly (`l4a/`)

- **What it is**: drops the browser to go faster. It generates a human script in Python with the `L3a` model and translates it into the same JSON `collector.js` would send (respecting its rounding, its mouse sample filter and its password masking).
- **Its weak points**:
  1. **Inconsistent clock**: it requests the `init_token` and delivers the telemetry a few milliseconds later, even though the report claims it took several seconds to fill in the page.
  2. **Made-up coordinates**: since it never loads the site, it places the clicks on fixed positions that do not match the real page layout.
- **Files**: `forge.py` translates any movement script into the exact SDK JSON format; `bot.py` requests the pass, builds the telemetry and sends it straight away over HTTP.

### 4.8 `L4b` — Forgery with prior layout measurement and real waiting (`l4b/`)

- **What it is**: the most complete variant in the lab and, like `L3b`, **held out of training** to evaluate the detector. It still works over HTTP without running the SDK, but tackles the two weak points of `L4a`:
  1. **Measures the real layout once**: before the first attempt it briefly opens the page in the background, measures the coordinates of the username and password fields and the button, keeps the measurements in memory and closes the browser.
  2. **Consistent clock**: it prepares the whole JSON report first (by default with the `L3b` model), then requests the `init_token` and **waits for the time stated** in the report before sending it to the API.
- **Files**: `layout.py` measures and caches the real position of the page elements (with fallback measurements if the site does not load); `forge.py` generates the telemetry over those real coordinates; `bot.py` coordinates the pass request, the real-time wait and the login.

---

## 5. Web dashboard: Command Center (`dashboard/`)

For live demos, `botlab` includes a local web dashboard that avoids the terminal and shows on screen how BotShield reacts to each attack.

### What the UI offers

- **Top bar**: shows the active site and API addresses, the connection status, a light/dark theme toggle and the logo (clicking it plays the full-screen intro animation).
- **Left panel (selection and launch)**: lists the eight variants and shows which ones open a real browser. It includes the **Show the browser window** switch (which opens Chromium on screen with a red dot following the bot's movements) and the **Launch attempt** / **Stop** button.
- **Right panel (parameters, rates and log)**:
  - **Credentials**: a single `user:password` pair launches a single attempt; several comma-separated pairs (`demo:1234,admin:admin,…`) launch a campaign in sequence.
  - **Bot behaviour**: tunes options specific to the chosen level (token mode on `L0a`, telemetry mode on `L0b`, speed factor and random seed).
  - **Cumulative rates and log table**: shows a live row per attempt with the time, the result, the API decision and the time taken. At the top, it shows the **Evasion rate** and **Block rate** percentages.

### How the dashboard reads each result

In a campaign with wrong passwords, the dashboard tells apart whether an attempt failed because of BotShield or just because the password was wrong:

| Result | Colour | Meaning | Effect on the rates |
|---|---|---|---|
| **Passed** | Green | BotShield let the bot through (`allow`) and the password was correct. | Counts towards **Evasion**. |
| **Login failed** | Amber | BotShield let the bot through (`allow`), but the password was wrong. | Also counts towards **Evasion** (the bot fooled the detector, even if it got the password wrong). |
| **Blocked** | Red | BotShield stopped the bot (`block`, CAPTCHA request or rejection for lack of a valid receipt). | Counts towards **Block**. |
| **Error** | Grey | Network failure or service down; BotShield never got to evaluate the attempt. | Not counted in the rates. |

```mermaid
flowchart LR
    INT["Bot attempt"] --> ERR{"Network failure?"}
    ERR -->|"Yes"| R_ERR["Error (not counted in the rates)"]
    ERR -->|"No"| ESC{"Did BotShield let it through?"}
    ESC -->|"No (block or CAPTCHA)"| R_BLK["Blocked"] --> T_BLK["Counts towards Block rate"]
    ESC -->|"Yes (allow)"| KEY{"Correct password?"}
    KEY -->|"Yes"| R_OK["Passed"] --> T_EVA["Counts towards Evasion rate"]
    KEY -->|"No"| R_FAIL["Login failed"] --> T_EVA
```

---

## 6. Installation, configuration and usage

### 6.1 Installation

```bash
cd botlab
./setup.sh
source .venv/bin/activate
```

### 6.2 Optional environment variables

By default, `botlab` targets the local environment started with `api/compose.test.yaml` (see the [main README](../README.md#run-it-locally)): `http://localhost:8080/web/login` and `http://localhost:8000/v1`. Change the targets with these variables:

| Variable | Use |
|---|---|
| `BOTSHIELD_WEB_URL` | URL of the target login endpoint. |
| `BOTSHIELD_API_URL` | Base URL of the BotShield API. |
| `BOTSHIELD_TIMEOUT` | Maximum wait per request in seconds (default `5.0`). |

To attack a deployed server instead, behind Traefik's `/web` and `/api` prefixes:

```bash
export BOTSHIELD_WEB_URL=https://<your-server>/web/login
export BOTSHIELD_API_URL=https://<your-server>/api/v1
```

*(Note: for the `--label` option to label training sessions, the `web_login` server must be running with `BOTSHIELD_COLLECT=1`.)*

### 6.3 Using the web dashboard

```bash
python -m botlab.dashboard                         # Opens http://127.0.0.1:8800
python -m botlab.dashboard --host 0.0.0.0 --port 9000   # Reachable from other computers on the LAN
```

### 6.4 Using the command line (CLI)

```bash
# List the available levels and their status
python -m botlab list
python -m botlab summary

# Security probe against the API (checks it rejects submissions without a real pass)
python -m botlab probe --level L0a --token-mode fake

# Single attempts
python -m botlab run --level L0a --token-mode absent
python -m botlab run --level L0b --telemetry-mode constant
python -m botlab run --level L1 --headed
python -m botlab run --level L2 --headed
python -m botlab run --level L3a --seed 42 --headed
python -m botlab run --level L3b --seed 42 --headed
python -m botlab run --level L4a --seed 42 --json
python -m botlab run --level L4b --seed 42 --label

# A campaign over several credentials
python -m botlab campaign --level L3a --credentials demo:1234,admin:admin,guest:guest --headed
```

---

## 7. Glossary

| Term | Meaning |
|---|---|
| **Telemetry** | JSON report with the typing timings, mouse movements and clicks recorded during a login attempt. |
| **`init_token`** | Single-use digital pass the API hands out when the page opens and that authorises sending one telemetry report. |
| **`bs_token`** | Signed receipt the API hands out after evaluating the telemetry, which the login server verifies before checking the password. |
| **Plan** | Script computed in milliseconds with the sequence of mouse movements, clicks and key presses of an attempt. |
| **Forge** | Building the telemetry JSON report from Python without opening a web browser during the attack. |
| **Consistent clock** | Agreement between the real time from requesting the `init_token` to sending the telemetry and the duration stated inside the report. |
| **Rollover** | Overlap when typing fast: pressing the next key a few milliseconds before releasing the previous one. |
| **Digraph** | Pair of letters typed one after the other; their physical distance on the keyboard affects the time it takes to go from one to the other. |
| **Held-out variant** | Bot level (`L3b` or `L4b`) not included in the ML model training, to check whether the detector can identify new bots. |
