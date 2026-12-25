# BotShield

<div align="center">

<p><strong>Bot detection for login forms based on user telemetry</strong></p>

<img src="media/Logo.png" alt="BotShield logo" width="260">

</div>

BotShield protects login forms against **credential stuffing**, where automated scripts test leaked username and password pairs at scale. A lightweight JavaScript SDK records *how* a user fills in the form—keystroke timing, mouse movement, and clicks—never the text they type. When the form is submitted, the BotShield API scores the interaction using a machine-learning model, runs a set of security checks, and returns one of four decisions:

| Decision | Condition | What the login page does |
|---|---|---|
| 🟢 `allow` | Bot probability below 0.3 | Allows the login to proceed |
| 🟡 `verify` | Between 0.3 and 0.7, or inconsistent browser signals | Shows a CAPTCHA |
| 🔴 `block` | 0.7 or higher | Rejects the login |
| ⚪ `abstain` | Fewer than 5 keystrokes, or no model available | Shows a CAPTCHA |

The decision is embedded in a signed, single-use token that the site's backend verifies directly with BotShield, preventing a bot from tampering with the response in the browser.

## Demo

### BotShield vs. eight bots

`botlab/` tests the demo login page against bots of increasing sophistication, ranging from plain HTTP requests to forged telemetry designed to mimic human behaviour.

#### L0 — Plain HTTP requests

Sends requests with no JavaScript and a missing or fake token (`L0a`), or uses a real token with empty or constant-interval telemetry (`L0b`).

<a href="media/L0.mp4"><img src="media/L0.webp" alt="L0 — Plain HTTP bot attack demo" width="100%"></a>

#### L1 — Default Playwright

Standard Playwright automation driving Chromium.

<a href="media/L1.mp4"><img src="media/L1.webp" alt="L1 — Default Playwright bot attack demo" width="100%"></a>

#### L2 — Patched fingerprint &amp; jitter

Patched browser fingerprint with uniform typing intervals and jittery, straight-line mouse movements.

<a href="media/L2.mp4"><img src="media/L2.webp" alt="L2 — Patched fingerprint bot attack demo" width="100%"></a>

#### L3 — Synthetic human behaviour

Minimum-jerk mouse paths governed by Fitts's law with lognormal typing (`L3a`, used for training), and sigma-lognormal mouse paths with gamma-distributed typing (`L3b`, held out for evaluation).

**L3 ×1.0**

<a href="media/L3-1.0.mp4"><img src="media/L3-1.0.webp" alt="L3 ×1.0 — Synthetic human bot attack demo" width="100%"></a>

**L3 ×0.6 (slower)**

<a href="media/L3-0.6.mp4"><img src="media/L3-0.6.webp" alt="L3 ×0.6 — Slower synthetic human bot attack demo" width="100%"></a>

#### L4 — Forged telemetry

Browserless attacks over HTTP: forged telemetry sent immediately (`L4a`), or timed realistically against the actual page layout after a one-time measurement (`L4b`, held out for evaluation).

<a href="media/L4.mp4"><img src="media/L4.webp" alt="L4 — Forged telemetry bot attack demo" width="100%"></a>

## Run it locally

All you need is Docker with Compose. Everything runs locally on `localhost`, and nothing is exposed outside your machine.

```bash
git clone <this-repo> botshield && cd botshield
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

Running `setup.sh` sets up the virtual environment, installs the Python dependencies, and downloads the Playwright browsers used by `L1`–`L3`.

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

## How it works

1. When the page loads, the SDK requests a single-use `init_token` from the API.
2. As the user fills in the form, the SDK records keystroke timings, mouse movement, and clicks. For the password field, it only records key timings—never the characters typed or keyboard distances.
3. On submit, the SDK sends the telemetry to `/v1/telemetry`. The API validates the payload, scores it with a Random Forest model across 41 behavioural features, checks for browser inconsistencies, and returns the decision inside a signed `bs_token`.
4. The site's backend verifies the `bs_token` server-to-server via `/v1/verify` using its API key and acts on the returned decision. The browser never sees the underlying score or the reasons behind it.

## Repository layout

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

Python · FastAPI · Pydantic · PyJWT · scikit-learn · PostgreSQL · JavaScript · React · TypeScript · Vite · Playwright · Docker · Traefik · Ansible · Tailscale · GitHub Actions · Cloudflare Turnstile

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
