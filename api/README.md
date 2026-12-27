# BotShield — `API`

The main BotShield API, built with FastAPI. It receives the telemetry the SDK sends from the browser, estimates how likely it is that the user is a bot, makes a decision and hands it, signed, to the client application's backend.

To just start it and try it, go straight to [Usage](#9-usage).

## Contents

1. [What it is](#1-what-it-is)
2. [Request flow](#2-request-flow)
3. [Endpoints](#3-endpoints)
4. [What happens in `/v1/telemetry`](#4-what-happens-in-v1telemetry)
5. [Decision engine](#5-decision-engine)
6. [Security](#6-security)
7. [Structure](#7-structure)
8. [Configuration](#8-configuration)
9. [Usage](#9-usage)
10. [Limitations](#10-limitations)

## 1. What it is

The API is a **FastAPI** application written in Python 3.13. It is organised in layers, each in its own folder:

| Layer | Folder | What it does |
|---|---|---|
| Endpoints | `routers/` | One file per endpoint. They only chain the other layers together |
| Validation | `models/` | Pydantic models with the exact shape of the SDK JSON and a maximum size on every list |
| Security | `security/` | Signed single-use tokens (JWT, HS256) and client API keys |
| Context | `context/` | Rate limiting per IP and per session, and browser consistency checks |
| Scoring | `scoring/` | Loads the ML model once and returns the bot probability. The features come from `packages/hg_features`, the same code used for training |
| Decision | `decision/` | Turns the probability, the keystroke count and the consistency checks into `allow`, `verify`, `block` or `abstain` |
| Storage | `db.py`, `store.py` | PostgreSQL for the decisions and the training telemetry; memory for the token ids already used |

The API never trusts the browser: the decision that counts is the one the client backend gets from `/v1/verify`, server to server. It runs as a Docker image behind Traefik, under the `/api` prefix.

## 2. Request flow

![Request flow between the browser, the BotShield API, PostgreSQL and the client backend](request-flow.svg)

1. When the login page loads, the SDK asks `/v1/init` for an `init_token`.
2. While the user types, the SDK records keys, mouse movement and clicks.
3. On submit, the SDK sends all the telemetry to `/v1/telemetry`. The API decides and returns the decision and a `bs_token`.
4. The browser sends the login form to the client backend together with the `bs_token`. If the decision is `verify` or `abstain`, it must solve a CAPTCHA first.
5. The client backend sends the `bs_token` to `/v1/verify` with its API key.
6. The API returns the decision, and the backend accepts or rejects the login.

The decision that counts is the one from step 6, server to server. Even if a bot changes the response its browser gets in step 3, it cannot change the one the backend gets.

## 3. Endpoints

On the servers, Traefik exposes every route under the `/api` prefix (for example, `/api/v1/init`).

| Method | Route | Called by | Authentication | Response |
|---|---|---|---|---|
| `GET` | `/healthz` | Monitoring | None | `{"status": "ok"}` |
| `GET` | `/v1/init` | SDK | None (per-IP limit) | `{"init_token", "expires_in": 600}` |
| `POST` | `/v1/telemetry` | SDK | `init_token` inside the JSON | `{"sid", "decision", "bs_token"}` |
| `POST` | `/v1/verify` | Client backend | `X-API-Key` header | `{"sid", "decision"}` |
| `GET` | `/v1/console/decisions` | Console | `Authorization: Bearer <key>` | Stored decisions, statistics and pagination |

**Error codes**

| Code | When |
|---|---|
| `401` | The `init_token` or the `bs_token` is invalid, expired or already used, or the API key is wrong. The message only says which credential was rejected, never why, so an attacker cannot tell an expired token from a forged or reused one |
| `422` | The body is not JSON or does not have the shape the SDK sends |
| `429` | Too many requests. The `Retry-After` header says how many seconds to wait |
| `503` | The decision could not be stored in the database, or the console is not configured |

**Example: a full round trip**

With the [local environment](#91-full-environment-with-docker) running, these are the three calls of a login. In a real one, the SDK makes the first two and the client backend the third.

```bash
# 1. The SDK asks for an init_token
curl http://localhost:8000/v1/init
# {"init_token": "eyJ...", "expires_in": 600}

# 2. The SDK sends the telemetry (here, the minimum valid JSON, with no keystrokes)
curl -X POST http://localhost:8000/v1/telemetry \
  -H "Content-Type: application/json" \
  -d '{"v": 1, "sid": "example", "init_token": "<init_token from step 1>"}'
# {"sid": "example", "decision": "abstain", "bs_token": "eyJ..."}

# 3. The client backend verifies the login
curl -X POST http://localhost:8000/v1/verify \
  -H "X-API-Key: dev-only-api-key" \
  -H "Content-Type: application/json" \
  -d '{"bs_token": "<bs_token from step 2>"}'
# {"sid": "example", "decision": "abstain"}
```

The decision is `abstain` because there are no keystrokes to judge. Repeating step 2 or 3 with the same token returns `401`, since each token works only once. The full telemetry format is in [`models/telemetry.py`](models/telemetry.py).

With the API running, the interactive docs for every endpoint are at <http://localhost:8000/docs>.

## 4. What happens in `/v1/telemetry`

The steps run in this order on purpose: cheap checks and the ones that prevent abuse go first.

1. **Per-IP limit.** Before reading anything.
2. **JSON validation.** Pydantic checks that it has the exact shape the SDK sends and that no list goes over its maximum size.
3. **`init_token` signature.** If it is invalid, `401`. This happens before storing anything, so nobody can fill the memory with made-up tokens.
4. **Per-session limit (`sid`).** Before spending the token, so a rejected request does not consume it.
5. **Single use.** The token's `jti` is checked and marked in a single step. If it was already used, `401`.
6. **Training copy.** The whole JSON is stored in the training table, with the origin label if the session comes from the human study or from the bot lab. If this fails, the error is only logged and the request goes on.
7. **Evidence.** The keystrokes in the username and password fields are counted, and the browser consistency is checked.
8. **Model.** The bot probability is computed. If the model is not available, there is no score.
9. **Decision.** The decision engine combines the score, the keystrokes and the consistency checks.
10. **Storage.** The decision is stored in PostgreSQL. If that fails, `503` and no `bs_token` is issued (a decision that is not recorded is not trusted).
11. **`bs_token`.** The signed receipt with the decision is created, valid for 2 minutes.

## 5. Decision engine

| Condition | Decision |
|---|---|
| Fewer than 5 keystrokes, or no model score | `abstain` |
| Bot probability ≥ 0.7 | `block` |
| Bot probability between 0.3 and 0.7 | `verify` |
| Bot probability < 0.3 | `allow` |

If the browser contradicts itself, an `allow` or an `abstain` becomes `verify`. Inconsistencies never block on their own. The checks are:

- the `User-Agent` HTTP header matches the one the SDK reads;
- the operating system in the `User-Agent` matches the platform the browser reports;
- a mobile browser has a touch screen.

The thresholds are in [`decision/engine.py`](decision/engine.py).

## 6. Security

- **Signed JWT tokens (HS256).** The `init_token` lasts 10 minutes and the `bs_token` 2. Each token carries a `typ` field, so an `init_token` cannot pass as a `bs_token` or the other way round.
- **Single use.** Each token has a unique id (`jti`) that is marked when used. Replaying the same request is rejected.
- **Rate limiting.** 60-second sliding window: 60 requests per IP (across `/v1/init` and `/v1/telemetry`) and 10 attempts per session. Behind Traefik, the real IP is read from `X-Forwarded-For`.
- **API keys.** `/v1/verify` only accepts backends holding a key from `CLIENT_API_KEYS`. The console has its own separate key. Keys are compared in constant time.
- **Strict validation.** Maximum sizes on the JSON lists (200 keystrokes per field, 2,000 mouse points, 200 clicks) to stop huge requests.
- **Quiet responses.** The browser never gets the score or the reasons for the decision, so an attacker cannot use them to tune the bot.
- **Server-side labels.** The origin label of the training data comes from a cookie set by the website, not from the JSON. If the JSON carries a label, it is dropped, so a bot cannot pass as a human in the training data.
- **No characters.** The SDK only sends the category of each key and its timings, never the text typed.
- **CORS.** Only the sites in `CORS_ORIGINS` can call the API from the browser.

## 7. Structure

```text
api/
├── main.py              creates the FastAPI app, configures CORS and registers the routers
├── config.py            configuration and secrets read from the environment
├── store.py             used jtis: check_and_mark() guarantees single-use tokens
├── db.py                stores the decisions and the training telemetry in PostgreSQL
│
├── routers/             the endpoints
│   ├── health.py        GET  /healthz
│   ├── init.py          GET  /v1/init
│   ├── telemetry.py     POST /v1/telemetry
│   ├── verify.py        POST /v1/verify
│   └── console.py       GET  /v1/console/decisions
│
├── models/              JSON shape (Pydantic)
│   ├── telemetry.py     the JSON the SDK sends
│   └── verify.py        the {bs_token} the client backend sends
│
├── security/
│   ├── tokens.py        creates and verifies the init_token and the bs_token
│   └── api_keys.py      checks the X-API-Key header
│
├── context/
│   ├── ratelimit.py     rate limiting per IP and per session (429 + Retry-After)
│   └── consistency.py   browser consistency
│
├── scoring/
│   └── model.py         loads the ML model and computes the bot probability
│
├── decision/
│   └── engine.py        decide(): allow, verify, block or abstain
│
├── tests/               one test_*.py per part, with pytest
├── README.md            this file
├── request-flow.svg     request flow diagram
├── Dockerfile           API image (includes packages/hg_features and the model)
├── compose.yaml         deployment behind Traefik (/api)
├── compose.test.yaml    full local environment: database, API, demo site and console
├── .env.example         example environment variables
├── requirements.txt     Python dependencies
└── pytest.ini           pytest configuration
```

## 8. Configuration

Every variable is read from the environment in [`config.py`](config.py). The defaults are only meant for development and tests.

| Variable | Purpose | Default |
|---|---|---|
| `JWT_SECRET` | Key used to sign the tokens | Development key |
| `CLIENT_API_KEYS` | Client backend keys, comma-separated | `dev-only-api-key` |
| `CONSOLE_API_KEY` | Console key. If empty, the console answers `503` | Empty |
| `CORS_ORIGINS` | Sites allowed to call the API from the browser | `http://localhost:8080` |
| `DB_HOST` | PostgreSQL host. If empty, decisions cannot be stored and `/v1/telemetry` answers `503` | Empty |
| `DB_PORT` | PostgreSQL port | `5432` |
| `DB_NAME` | Database name | `botshield` |
| `DB_USER` | PostgreSQL user | `bs` |
| `DB_PASSWORD` | PostgreSQL password. In Docker it is read from the `db_password` secret | Empty |
| `MODEL_PATH` | Trained model file | `ml/artifacts/model.joblib` |

> [!WARNING]
> In production always set `JWT_SECRET`, `CLIENT_API_KEYS` and `CONSOLE_API_KEY` to your own values. With the defaults, anyone who reads the code could sign tokens.

## 9. Usage

### 9.1 Full environment with Docker

From the repository root:

```bash
export CONSOLE_API_KEY="$(openssl rand -hex 32)"
docker compose -p botshield -f api/compose.test.yaml up -d --build
curl http://localhost:8000/healthz      # {"status":"ok"}
```

It starts PostgreSQL, the API (port 8000), the demo site (port 8080) and the console (port 8090).

### 9.2 Only the API, without Docker

From `api/`, with Python 3.13. A database must be running, because `/v1/telemetry` answers `503` when it cannot store the decision:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=../packages DB_HOST=127.0.0.1 DB_PASSWORD=<password> uvicorn main:app --port 8000
```

`PYTHONPATH` is needed because the API imports `hg_features` to compute the model features.

### 9.3 Tests

From `api/`, with the virtual environment from 9.2 active:

```bash
pip install pytest
pytest                  # pytest.ini already adds ../packages to the import path
```

The tests cover the tokens, single use, rate limiting, consistency, the decision engine, the model, the endpoints and the database storage. They do not need a real database.

## 10. Limitations

- **State in memory.** The ids of the used tokens (`store.py`) and the rate limiting counters (`context/ratelimit.py`) live in the memory of the process. They are lost on restart, so a token that was already used and has not expired would be accepted again.
- **A single process.** That memory is not shared, so running several workers or replicas would break the single-use guarantee and multiply the limits. Scaling out needs a shared store, such as Redis.
- **Provisional thresholds.** The 0.3 and 0.7 limits of the decision engine are fixed in the code and are not configurable from the environment.
