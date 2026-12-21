# BotShield — `web_login`

BotShield's demo login site and the JavaScript SDK (`collector.js`). It shows how a third-party application integrates BotShield: the browser sends the telemetry to the API and the site's backend verifies the decision, server to server, before checking the password.

## Contents

1. [What it is](#1-what-it-is)
2. [Login flow](#2-login-flow)
3. [Endpoints](#3-endpoints)
4. [What the backend decides](#4-what-the-backend-decides)
5. [The SDK: `collector.js`](#5-the-sdk-collectorjs)
6. [Integrating it in another site](#6-integrating-it-in-another-site)
7. [Data collection mode](#7-data-collection-mode)
8. [Structure](#8-structure)
9. [Configuration](#9-configuration)
10. [Usage](#10-usage)
11. [Limitations](#11-limitations)

## 1. What it is

`web_login/` holds two things that live together but can be separated:

| Part | Files | What it does |
|---|---|---|
| **Demo site** | `app.py`, `static/index.html`, `static/login.js` | Login form with a FastAPI backend. It verifies the `bs_token` with the BotShield API, asks for a CAPTCHA when needed and checks the credentials |
| **SDK** | `static/collector.js` | Plain JavaScript script with no dependencies. It records how the user interacts with the form and sends it to the API. It is the only piece a site that wants to use BotShield has to include |

The site **has no user base**: it only accepts the test account `demo` / `1234`. It exists to demonstrate the full circuit and as a test bench for the [BotLab](../botlab/README.md), which launches its attacks against it.

## 2. Login flow

```mermaid
sequenceDiagram
    actor U as User
    participant N as Browser<br/>(collector.js + login.js)
    participant W as Site backend<br/>(app.py)
    participant A as BotShield API

    N->>W: GET /web/
    W-->>N: index.html + scripts
    N->>A: GET /v1/init
    A-->>N: init_token
    U->>N: Types username and password
    U->>N: Clicks «Sign in»
    N->>A: POST /v1/telemetry
    A-->>N: decision + bs_token
    opt decision = verify or abstain
        N->>N: Shows the CAPTCHA (Turnstile)
    end
    N->>W: POST /web/login<br/>(credentials, bs_token, captcha_token)
    W->>A: POST /v1/verify (X-API-Key)
    A-->>W: verified decision
    opt decision = verify or abstain
        W->>W: Validates the captcha_token with Cloudflare
    end
    W-->>N: ok / error message
```

1. When the page opens, `collector.js` loads and asks `/v1/init` for an `init_token`.
2. While the user fills in the form, the SDK records keys, mouse, clicks and form actions, **never the text typed**.
3. On «Sign in», `login.js` calls `BotShield.send()`, which sends the telemetry to `/v1/telemetry` and returns the decision and the `bs_token`.
4. If the decision is `verify` or `abstain`, `login.js` shows the Cloudflare Turnstile CAPTCHA.
5. `login.js` sends the username, password, `bs_token` and, if present, `captcha_token` to `/web/login`.
6. The backend **does not trust the decision the browser saw**: it sends the `bs_token` to `/v1/verify` with its API key and acts on the decision the API returns. Only if everything is correct does it check the password.

## 3. Endpoints

On the servers, Traefik exposes the whole application under the `/web` prefix.

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/web`, `/web/` | Serves the login page (`index.html`) |
| `GET` | `/web/static/*` | Static files: JS, CSS, favicon and welcome page |
| `POST` | `/web/login` | Verifies the `bs_token` with the API, validates the CAPTCHA if needed and checks the credentials |
| `GET` | `/web/captcha/config` | Returns the public Turnstile `sitekey` so the browser can render the widget |
| `GET` | `/web/study`, `/web/botlab`, `/web/study/exit` | Only with `BOTSHIELD_COLLECT=1`. See [data collection mode](#7-data-collection-mode) |
| `POST` | `/web/telemetry` | Local development only: stores a copy of the telemetry and computes its features |
| `GET` | `/web/features` | Local development only: shows the computed features as a table |

**`POST /web/login` body**

```json
{
  "username": "demo",
  "password": "1234",
  "bs_token": "<token received from /v1/telemetry>",
  "captcha_token": "<Turnstile token, only if the decision was verify or abstain>"
}
```

The response is always `200` with a JSON `{"ok": true | false, "message": "..."}`. When a CAPTCHA is required and has not been solved, it also carries `"captcha": true`.

## 4. What the backend decides

`POST /web/login` applies these rules in order. The first one that matches ends the process.

| Situation | Response (`ok`) | Message |
|---|---|---|
| No `bs_token` | `false` | Access denied: missing BotShield token |
| The API does not answer (network error or 5 s timeout) | `false` | Service error: could not verify with BotShield |
| The API answers `401` (invalid, expired or already used token) | `false` | Access denied: invalid or expired token |
| The API answers any other code than `200` | `false` | Access denied: verification error (code) |
| Decision `block` | `false` | Access blocked: automated activity detected |
| Decision `verify` or `abstain`, without `captcha_token` | `false`, `captcha: true` | Access held: additional verification required (CAPTCHA) |
| Decision `verify` or `abstain`, with a `captcha_token` Cloudflare does not validate | `false`, `captcha: true` | Invalid CAPTCHA, please try again |
| Any other decision that is not `allow` | `false` | Access denied by BotShield policy |
| Decision `allow`, or `verify`/`abstain` with a valid CAPTCHA, and wrong credentials | `false` | Incorrect username or password |
| Decision `allow`, or `verify`/`abstain` with a valid CAPTCHA, and correct credentials | `true` | Login successful. Welcome |

The backend is **fail-closed**: if the token is missing, the API does not answer or Cloudflare fails, the login is rejected. A bot cannot skip BotShield by not calling it.

> [!NOTE]
> The browser SDK, on the other hand, is **fail-open**: if the telemetry API does not answer, `BotShield.send()` returns `decision: null` and `bs_token: null` and the form goes on. This keeps a BotShield outage from freezing the form in the browser, but the backend then rejects the login because there is no token. Whether the site keeps working without BotShield is the backend's call. `BOTSHIELD_ENFORCE=0` turns verification off (see [configuration](#9-configuration)).

## 5. The SDK: `collector.js`

`static/collector.js` is a single plain JavaScript file, with no dependencies and no bundler. The current version is `1.3.2` (the `meta.sdk` field of the telemetry). It creates a `telemetryData` object for each login attempt and registers keyboard, pointer, form field and window listeners.

**What it records**

| Block | Content |
|---|---|
| `sid`, `attempt`, `init_token` | Random session id (UUID v4), attempt number and the single-use token requested from `/v1/init` |
| `meta` | Attempt timings (start, first interaction, submit), device context (pointer type, touch or mobile), screen, language, time zone and position of the fields and the button |
| `keys` | For each key: `[down, up, category, distance]`, split into `user`, `pass` and `other`. The category is the kind of key (letter, digit, delete…), **never which key it is**. In the password, every key that types a character is recorded as `K`, with no distance |
| `mouse` | Delta encoding: a starting point and `dt`, `dx`, `dy` increments. A sample is only kept if the mouse moved 5 px or 50 ms went by |
| `clicks` | `[down, up, x, y, button, pointer type, field]` |
| `form` | `focus`, `input`, `autofill`, `paste`, `blur` and `submit` (with `enter` or `click`) |
| `env` | Tab changes (`hidden`/`visible`) and window resizes |

**Robustness**

- `meta.untrusted` counts the events with `isTrusted = false`, that is, generated by a script.
- Buffers are bounded: 200 keys per field and 2000 mouse samples. Past that, the oldest are dropped and `meta.truncated` is set.
- If the token has expired, `send()` retries once with a new token.
- If the user fails the login and tries again, the object is reset (new attempt) and the `sid` is kept.

**Public API**

The SDK exposes a single function, `window.BotShield.send(event)`. It closes the attempt, sends the telemetry with `POST /v1/telemetry` and returns:

```js
{ decision, bs_token, payload }   // decision and bs_token are null if the API did not answer
```

The SDK **decides nothing**: it only records and sends. All the logic lives in the API, because anyone can read and change code that runs in the browser.

**API address**

`collector.js` works out the API base URL like this:

1. If `window.BOTSHIELD_API_BASE` exists, it uses it.
2. If the site is opened on `localhost:8080`, it uses `http://localhost:8000`.
3. Otherwise, it uses `/api` (same domain, behind Traefik).

## 6. Integrating it in another site

The SDK does not depend on this demo site. To use it in another login form:

**1. Give the form the ids the SDK expects.** `collector.js` finds the fields by `id` and the button by type:

| Element | How it is found |
|---|---|
| Username field | `id="username"` |
| Password field | `id="password"` |
| Submit button | `<button type="submit">` |

If the fields have another `id`, the SDK still records data, but it cannot tell username keys from password keys.

**2. Include the script** and, if the API is on another domain, set its address before loading it:

```html
<script>window.BOTSHIELD_API_BASE = "https://api.example.com";</script>
<script src="/static/collector.js"></script>
```

**3. Call `BotShield.send()` on submit** and send the `bs_token` to your backend together with the credentials:

```js
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const { decision, bs_token } = await window.BotShield.send(e);
  // if decision is "verify" or "abstain", show a CAPTCHA before going on
  await fetch("/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      username: document.getElementById("username").value,
      password: document.getElementById("password").value,
      bs_token
    })
  });
});
```

**4. In the backend, verify the token with the API** before checking the password:

```bash
curl -X POST https://api.example.com/v1/verify \
  -H "X-API-Key: <your backend key>" \
  -H "Content-Type: application/json" \
  -d '{"bs_token": "<token received from the browser>"}'
# {"sid": "...", "decision": "allow"}
```

Depending on the decision, the backend accepts the login (`allow`), asks for a CAPTCHA (`verify`, `abstain`) or rejects it (`block`). [`app.py`](app.py) has a complete implementation. For the browser to call the API from another domain, that domain must be added to the [API](../api/README.md)'s `CORS_ORIGINS`.

## 7. Data collection mode

Training the model requires knowing, for each login, whether a person or a bot made it. With `BOTSHIELD_COLLECT=1`, the site opens a few routes that set a cookie with the session origin:

| Route | Used by | Cookie it sets |
|---|---|---|
| `/web/study?p=<name>` | Human volunteers. Without `p`, an anonymous id is generated (`anon-xxxx`) | `bs_source=study:<name>` |
| `/web/botlab?bot=<name>` | The [BotLab](../botlab/README.md), before each attack | `bs_source=botlab:<name>` |
| `/web/study/exit` | Anyone | Deletes the cookie |

The setup routes answer with a redirect to `/web/`. The name can only contain `a-z`, `0-9`, `_` and `-` (32 characters at most). The cookie is `HttpOnly`, lasts 1 hour and travels to the API, which uses it to label the telemetry.

**The label is decided by the server, never by the browser's JSON.** A client cannot declare itself human inside the JSON. Without `BOTSHIELD_COLLECT=1`, these routes answer `404`.

> [!WARNING]
> This repository's [`compose.yaml`](compose.yaml) sets `BOTSHIELD_COLLECT=1` because the deployed site is the one used to collect training data. In a real production environment, remove that variable.

**Local development tools.** When working inside the repository, `app.py` can import `packages/hg_features`. In that case `login.js` sends a copy of the telemetry to `/web/telemetry` (through `local_telemetry.js`), which stores it in `data/raw/` and appends the feature row to `data/features.csv`. `/web/features` shows that CSV as a table. `packages/` is not in the Docker image, so there `/web/telemetry` answers `503` and nothing happens.

## 8. Structure

```text
web_login/
├── app.py                # FastAPI backend: page, login, verification and captcha
├── static/
│   ├── index.html        # login form
│   ├── welcome.html      # page shown after a successful login
│   ├── collector.js      # BotShield SDK
│   ├── login.js          # form logic: telemetry, CAPTCHA and login
│   ├── local_telemetry.js  # local tests only: copy of the telemetry to /web/telemetry
│   ├── styles.css        # styles
│   └── favicon.ico
├── tests/
│   └── test_login.py     # backend tests (pytest)
├── Dockerfile            # Python 3.13 image, unprivileged user
├── compose.yaml          # service to deploy it behind Traefik
├── requirements.txt      # fastapi, uvicorn, pydantic, httpx
└── .dockerignore
```

## 9. Configuration

Every variable is read from the environment in [`app.py`](app.py). The defaults are only meant for development.

| Variable | Purpose | Default |
|---|---|---|
| `BOTSHIELD_API_URL` | API address the backend uses to verify the `bs_token` | `http://localhost:8000` |
| `BOTSHIELD_API_KEY` | The backend's API key, sent as `X-API-Key`. It must be in the API's `CLIENT_API_KEYS` | `dev-only-api-key` |
| `BOTSHIELD_ENFORCE` | With `1`, the login requires a valid `bs_token`. With `0`, verification is turned off | `1` |
| `BOTSHIELD_COLLECT` | With `1`, enables the `/web/study` and `/web/botlab` routes | Off |
| `TURNSTILE_SITEKEY` | Public key of the Cloudflare Turnstile CAPTCHA | Cloudflare test key |
| `TURNSTILE_SECRET` | Turnstile secret key, to validate the CAPTCHA on the server | Cloudflare test key |

> [!WARNING]
> The default `TURNSTILE_SITEKEY` and `TURNSTILE_SECRET` are Cloudflare's test keys: the sitekey forces the user to tick the box and the secret always validates the result, so **the CAPTCHA protects nothing**. In production set the real keys, and also your own `BOTSHIELD_API_KEY`.

## 10. Usage

**Only the site, without Docker** (from `web_login/`):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --port 8080
```

Open <http://localhost:8080/web/>. The SDK looks for the API at `http://localhost:8000`, and by default the API only accepts requests from `http://localhost:8080`, so the site must run on port 8080. If the API is not running, the login is rejected (see [what the backend decides](#4-what-the-backend-decides)). To try only the form, without BotShield:

```bash
BOTSHIELD_ENFORCE=0 uvicorn app:app --port 8080
```

The test account is `demo` / `1234`.

**Tests** (from `web_login/`):

```bash
pip install pytest
pytest
```

There are 8 tests. They mock the BotShield API, so it does not need to be running. They cover no token, `allow` with correct and wrong credentials, `block`, an invalid or expired token (`401`), the API being down (*fail-closed*) and the favicon.

## 11. Limitations

- **It is a demo.** There is a single user (`demo` / `1234`), hard-coded in `app.py`. There is no user base, no sessions and no authentication cookies.
- **The SDK needs specific ids.** The fields must be `username` and `password`, and the button a `button[type="submit"]`. They are not configurable.
- **One form per page.** The SDK listens to every `input` on the page and assumes a single login form.
- **No brute-force protection of its own.** The site does not limit attempts: rate limiting lives in the API.
