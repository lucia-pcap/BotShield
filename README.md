<div align="center">

<img src="media/logo-small.webp" alt="BotShield logo" width="200">

<h1>BotShield</h1>

<p><strong>Bot detection for login forms based on user telemetry</strong></p>

<p>
  <img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white" alt="scikit-learn">
  <img src="https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB" alt="React">
  <img src="https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white" alt="Docker">
</p>

<p>
  <a href="#demo">Demo</a> ·
  <a href="#features">Features</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#team">Team</a>
</p>

</div>

---

BotShield protects login forms against **credential stuffing**, where automated scripts test leaked username and password pairs at scale. A lightweight JavaScript SDK records *how* a user fills in the form—keystroke timing, mouse movement, and clicks—never the text they type. When the form is submitted, the BotShield API scores the interaction using a machine-learning model, runs a set of security checks, and returns one of four decisions:

| Decision | Condition | What the login page does |
|---|---|---|
| 🟢 `allow` | Bot probability below 0.3 | Allows the login to proceed |
| 🟡 `verify` | Between 0.3 and 0.7, or inconsistent browser signals | Shows a CAPTCHA |
| 🔴 `block` | 0.7 or higher | Rejects the login |
| ⚪ `abstain` | Fewer than 5 keystrokes, or no model available | Shows a CAPTCHA |

The decision is embedded in a signed, single-use token that the site's backend verifies directly with BotShield, preventing a bot from tampering with the response in the browser.

## Demo

A browser bot with synthetic human mouse movements and typing (level `L3`) tries to log in, and BotShield blocks it:

<a href="media/L3-1.0.mp4"><img src="media/L3-1.0.webp" alt="L3 — Synthetic human bot blocked by BotShield" width="100%"></a>

<p align="center">
  <strong><a href="botlab/README.md#49-demo-videos">▶ Watch BotShield against all eight bots (L0–L4)</a></strong>
</p>

## Features

- **Privacy-first SDK** — `collector.js` records keystroke timings, mouse paths, and clicks, but never the characters typed.
- **Machine-learning scoring** — a Random Forest over 41 behavioural features, with a per-session explanation of every decision.
- **Secure API** — signed single-use JWT tokens, rate limiting, API keys, strict payload validation, and quiet responses that give attackers nothing to tune against.
- **Decision console** — a React dashboard listing every evaluation with its decision, trust score, and the reasons behind it.
- **BotLab** — eight attack bots across five levels (`L0`–`L4`), from plain HTTP to forged human telemetry, with a CLI and a web dashboard.
- **Automated deployment** — Docker images built in CI, Traefik, PostgreSQL, and Ansible playbooks.

## How it works

```mermaid
sequenceDiagram
    participant B as Browser + SDK
    participant A as BotShield API
    participant S as Site backend
    B->>A: GET /v1/init
    A-->>B: init_token (single-use)
    Note over B: User fills in the form<br/>(keystrokes, mouse, clicks)
    B->>A: POST /v1/telemetry
    Note over A: Validate · ML score · consistency checks
    A-->>B: bs_token (signed decision)
    B->>S: Login form + bs_token
    S->>A: POST /v1/verify (API key)
    A-->>S: allow · verify · block · abstain
```

1. When the page loads, the SDK requests a single-use `init_token` from the API.
2. As the user fills in the form, the SDK records keystroke timings, mouse movement, and clicks. For the password field, it only records key timings—never the characters typed or keyboard distances.
3. On submit, the SDK sends the telemetry to `/v1/telemetry`. The API validates the payload, scores it with a Random Forest model across 41 behavioural features, checks for browser inconsistencies, and returns the decision inside a signed `bs_token`.
4. The site's backend verifies the `bs_token` server-to-server via `/v1/verify` using its API key and acts on the returned decision. The browser never sees the underlying score or the reasons behind it.

### Results

Evaluated with leave-one-person-out cross-validation on 73 real human sessions from 13 people plus bot sessions from BotLab (see the [ML README](ml/README.md#6-evaluation) for details):

| Metric | Value |
|---|---|
| Human sessions that pass without a CAPTCHA | 97.1 % |
| Human sessions blocked | 0 % |
| Known bots detected (`verify` or `block`) | 100 % |
| Held-out bots (`L3b`, `L4b`) detected | 100 % |

> [!NOTE]
> Read these results with caution: 73 sessions from 13 people is a small sample, and the bots come from the same lab that designed the detector.

## Quick start

All you need is Docker with Compose (plus Python 3.10 or later to run the bots in step 2). Everything runs locally on `localhost`, and nothing is exposed outside your machine.

```bash
git clone https://github.com/lucia-pcap/BotShield.git botshield && cd botshield
export CONSOLE_API_KEY="$(openssl rand -hex 32)"
docker compose -p botshield -f api/compose.test.yaml up -d --build
```

This starts PostgreSQL, the API, the demo login page, and the decision console:

| Service | URL | Notes |
|---|---|---|
| Demo login page | <http://localhost:8080/web/> | Credentials: `demo` / `1234` |
| Decision console | <http://localhost:8090/console/> | Paste the value of `$CONSOLE_API_KEY` |
| API docs (Swagger) | <http://localhost:8000/docs> | Interactive OpenAPI documentation |

### 1. Log in as a human

Open the login page and sign in with `demo` / `1234`. Depending on the decision, you will either log straight in, be prompted for a CAPTCHA (local runs use Cloudflare Turnstile's test keys, so it always passes), or be blocked.

### 2. Attack it with the bots

This step requires Python 3.10 or later. Running `setup.sh` sets up the virtual environment, installs the Python dependencies, and downloads the Playwright browsers used by `L1`–`L3`.

The easiest way to launch attacks, tweak bot parameters, and inspect results live is through the **BotLab web dashboard**:

```bash
cd botlab && ./setup.sh && source .venv/bin/activate
export BOTSHIELD_WEB_URL=http://localhost:8080/web/login
export BOTSHIELD_API_URL=http://localhost:8000/v1

python -m botlab.dashboard                              # web dashboard at http://127.0.0.1:8800
```

Open <http://127.0.0.1:8800> in your browser, pick any bot level (`L0a`–`L4b`), optionally display the browser window for `L1`–`L3`, and run single attempts or credential-stuffing campaigns directly from the dashboard.

You can also run attacks from the CLI:

```bash
python -m botlab list                                   # every level and its status
python -m botlab run --level L4a                        # single attempt
python -m botlab campaign --level L4b --credentials demo:1234,admin:admin   # credential stuffing
```

A blocked attempt looks like this:

```text
Login success:   NO
HTTP code:       403
Message:         Access blocked by BotShield after telemetry evaluation
API decision:    block
```

### 3. See why

Open the decision console and sign in with your key. Each evaluation is listed with its decision, trust score, and an explanation detailing the bot probability, keystroke count, and any detected inconsistencies—for example:

> The risk reaches the block threshold. Bot probability: 1.0; keystrokes: 8; inconsistencies: none.

### Stop

Stop the stack and remove the local database volume:

```bash
docker compose -p botshield -f api/compose.test.yaml down -v
```

## Documentation

```text
.
├── api/                   # BotShield API (FastAPI): tokens, rate limiting, scoring, and decisions
├── web_login/             # Demo login site and the JavaScript SDK (collector.js)
├── apps/console/          # Decision console (React + TypeScript)
├── packages/hg_features/  # Feature extraction, shared by training and serving
├── ml/                    # Synthetic data, model training, and the deployed model
├── botlab/                # Bot levels L0–L4, CLI, and web dashboard
├── infra/                 # Traefik, PostgreSQL, Portainer, Adminer, and Ansible playbooks
├── media/                 # Demo videos and images
└── .github/workflows/     # Docker image builds (GHCR)
```

Each component has its own README with further details:

| Component | README |
|---|---|
| API and security | [api/](api/README.md) |
| Demo login site and SDK | [web_login/](web_login/README.md) |
| Decision console | [apps/console/](apps/console/README.md) |
| Feature extraction | [packages/hg_features/](packages/hg_features/README.md) |
| Machine-learning model | [ml/](ml/README.md) |
| BotLab | [botlab/](botlab/README.md) |
| Infrastructure and deployment | [infra/](infra/README.md), [infra/ansible/](infra/ansible/README.md) |
| CI | [.github/workflows/](.github/workflows/README.md) |

## Built with

| Area | Technologies |
|---|---|
| Backend and ML | ![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![Pydantic](https://img.shields.io/badge/Pydantic-E92063?logo=pydantic&logoColor=white) ![PyJWT](https://img.shields.io/badge/PyJWT-000000?logo=jsonwebtokens&logoColor=white) ![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white) |
| Frontend and SDK | ![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white) ![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB) ![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white) |
| Bots and CAPTCHA | ![Playwright](media/playwright-badge.svg) ![Cloudflare Turnstile](https://img.shields.io/badge/Cloudflare%20Turnstile-F38020?logo=cloudflare&logoColor=white) |
| Infrastructure and CI | ![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white) ![Traefik](https://img.shields.io/badge/Traefik-24A1C1?logo=traefikproxy&logoColor=white) ![Ansible](https://img.shields.io/badge/Ansible-EE0000?logo=ansible&logoColor=white) ![Tailscale](https://img.shields.io/badge/Tailscale-242424?logo=tailscale&logoColor=white) ![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?logo=githubactions&logoColor=white) |

## Team

BotShield was built as a university project for [PTI (Information Technology Project)](https://www.fib.upc.edu/en/bachelors/bachelor-degree-informatics-engineering/curriculum/syllabus/PTI) at the [Barcelona School of Informatics (FIB)](https://www.fib.upc.edu/en) of the [Universitat Politècnica de Catalunya (UPC)](https://www.upc.edu/en), autumn 2026.

| Name | Area | GitHub |
|---|---|---|
| Maria Arqués Vargas | JavaScript SDK and demo login site | [@mariaarquess](https://github.com/mariaarquess) |
| Joel Marcos Cano | Infrastructure, database, and decision console | [@joelmarcos1](https://github.com/joelmarcos1) |
| Albert Mur Martínez de Treviño | Infrastructure, CI, and BotLab | [@albertmur](https://github.com/albertmur) |
| Lucía Pan | API, backend, and security | [@lucia-pcap](https://github.com/lucia-pcap) |
| Jorge Villa Gamez | Machine-learning model and feature extraction | [@Villa-made](https://github.com/Villa-made) |

<div align="center">

<br>

<a href="media/animated-logo.mp4">
  <img src="media/portada.webp" alt="BotShield animated logo" width="560">
</a>

</div>