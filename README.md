# BotShield

<div align="center">

<p><strong>Bot detection for login forms based on how people actually type and move the mouse</strong></p>

<p>University project for <a href="https://www.fib.upc.edu/en/bachelors/bachelor-degree-informatics-engineering/curriculum/syllabus/PTI">PTI (Information Technology Project)</a> at the <a href="https://www.fib.upc.edu/en">Barcelona School of Informatics (FIB)</a>, <a href="https://www.upc.edu/en">Universitat Politècnica de Catalunya (UPC)</a>, 2026</p>

<a href="media/animated-logo.mp4">
  <img src="media/portada.webp" alt="BotShield animated logo" width="560">
</a>

</div>

BotShield protects a login form against **credential stuffing**, where bots try leaked username/password pairs at scale. A small JavaScript SDK records *how* the user fills in the form: keystroke timing, mouse movement and clicks, never the text typed. When the form is submitted, the BotShield API scores the interaction with a machine-learning model, runs a set of security checks and answers with one of four decisions:

| Decision | When | What the login page does |
|---|---|---|
| 🟢 `allow` | Bot probability below 0.3 | Lets the login continue |
| 🟡 `verify` | 0.3 to 0.7, or the browser contradicts itself | Shows a CAPTCHA |
| 🔴 `block` | 0.7 or higher | Rejects the login |
| ⚪ `abstain` | Fewer than 5 keystrokes, or no model available | Shows a CAPTCHA |

The decision travels inside a signed, single-use token that the site's own backend verifies with BotShield, so a bot cannot just rewrite the answer it gets in the browser.

## Demo

### BotShield vs. eight bots

`botlab/` attacks the demo login page with bots of increasing sophistication, from plain HTTP requests to forged telemetry that mimics a human. Each video shows one level running from the BotLab dashboard.

| Level | Bot | Video |
|---|---|---|
| **L0** | Plain HTTP requests: no JavaScript, missing or fake token (L0a), or a real token with empty/constant telemetry (L0b) | [▶ L0](media/L0.mp4) |
| **L1** | Default Playwright driving Chromium | [▶ L1](media/L1.mp4) |
| **L2** | Patched browser fingerprint, uniform typing and jittery mouse | [▶ L2](media/L2.mp4) |
| **L3** | Synthetic human behaviour: minimum-jerk + Fitts mouse paths and lognormal typing (L3a, used for training); sigma-lognormal + gamma (L3b, held out for testing) | [▶ L3 ×1.0](media/L3-1.0.mp4) · [▶ L3 ×0.6](media/L3-0.6.mp4) |
| **L4** | No browser at all: forged telemetry sent instantly (L4a) or on a consistent clock over the real page layout (L4b, held out) | [▶ L4](media/L4.mp4) |

### The demo login page

<img src="media/web-login.png" alt="Demo login page protected by BotShield" width="360">

## Run it locally

You need Docker with Compose. Everything runs on `localhost`; nothing is exposed outside your machine.

```bash
git clone <this-repo> botshield && cd botshield
export CONSOLE_API_KEY="$(openssl rand -hex 32)"
docker compose -p botshield -f api/compose.test.yaml up -d --build
```

This starts PostgreSQL, the API, the demo login page and the decision console:

| Open | URL | Notes |
|---|---|---|
| Demo login page | <http://localhost:8080/web/> | Credentials `demo` / `1234` |
| Decision console | <http://localhost:8090/console/> | Paste the value of `$CONSOLE_API_KEY` |
| API docs (Swagger) | <http://localhost:8000/docs> | |

### 1. Log in as a human

Open the login page and sign in with `demo` / `1234`. Depending on the decision you go straight in, get a CAPTCHA (local runs use Cloudflare Turnstile's test keys, so it always passes) or get blocked.

### 2. Attack it with the bots

The browserless levels (L0a, L0b, L4a and L4b) only need Python. `setup.sh` also installs the Playwright browsers for L1–L3.

```bash
cd botlab && ./setup.sh && source .venv/bin/activate
export BOTSHIELD_WEB_URL=http://localhost:8080/web/login
export BOTSHIELD_API_URL=http://localhost:8000/v1

python -m botlab list                                   # every level and its status
python -m botlab run --level L4a                        # one attempt
python -m botlab campaign --level L4b --credentials demo:1234,admin:admin   # credential stuffing
python -m botlab.dashboard                              # web dashboard at http://127.0.0.1:8800
```

A blocked attempt looks like this:

```text
Login success:   NO
HTTP code:       403
Message:         Access blocked by BotShield after telemetry evaluation
API decision:    block
```

### 3. See why

Open the console and connect with your key. Every evaluation is listed with its decision, bot probability, keystroke count and the reasons behind it, for example:

> The risk reaches the block threshold. Bot probability: 1.0; keystrokes: 8; inconsistencies: none.

### Stop

```bash
docker compose -p botshield -f api/compose.test.yaml down -v
```


1. When the page loads, the SDK asks the API for a single-use `init_token`.
2. While the user types, the SDK records timings, mouse movement and clicks. For the password it only keeps timings.
3. On submit, the API validates the payload, scores it with a Random Forest model over 41 behavioural features, checks that the browser is consistent with itself, and returns the decision inside a signed `bs_token`.
4. The site's backend sends the `bs_token` to `/v1/verify` with its API key and acts on the decision. The browser never sees the score or the reasons.

## Repository layout

```text
.
├── api/                   # BotShield API (FastAPI): tokens, rate limiting, scoring, decisions
├── web_login/             # demo login site + the JavaScript SDK (collector.js)
├── apps/console/          # decision console (React + TypeScript)
├── packages/hg_features/  # feature extraction, shared by training and serving
├── ml/                    # synthetic data, training and the deployed model
├── botlab/                # bot levels L0–L4, CLI and web dashboard
├── infra/                 # Traefik, PostgreSQL, Portainer, Adminer and Ansible playbooks
├── media/                 # demo videos and images
└── .github/workflows/     # Docker image builds (GHCR)
```

Each folder has its own README with the details:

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

Python · FastAPI · Pydantic · PyJWT · scikit-learn · PostgreSQL · JavaScript · React · TypeScript · Vite · Playwright · Docker · Traefik · Ansible · Tailscale · GitHub Actions · Cloudflare Turnstile

## Team

BotShield was built as a university project for [PTI (Information Technology Project)](https://www.fib.upc.edu/en/bachelors/bachelor-degree-informatics-engineering/curriculum/syllabus/PTI) at the [Barcelona School of Informatics (FIB)](https://www.fib.upc.edu/en) of the [Universitat Politècnica de Catalunya (UPC)](https://www.upc.edu/en), autumn 2026.

| Name | Area |
|---|---|
| Maria Arqués Vargas | JavaScript SDK and demo login site |
| Joel Marcos Cano | Infrastructure, database and decision console |
| Albert Mur Martínez de Treviño | Infrastructure, CI and BotLab |
| Lucía Pan | API, backend and security |
| Jorge Villa Gamez | Machine-learning model and feature extraction |
