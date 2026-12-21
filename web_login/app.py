import csv
import html
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# local feature testing helper: uses hg_features (packages/) and stores the data
# in data/ (ignored by git). Inside Docker packages/ is not there,
# so these endpoints are disabled and the rest of the site works the same
ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "packages"))
try:
    from hg_features import append_csv, build_row
except ImportError:
    build_row = None

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CSV_FILE = DATA_DIR / "features.csv"

# labelled data collection: /study (humans) and /botlab (bots) only exist
# when started with BOTSHIELD_COLLECT=1 (never in production)
COLLECT = os.environ.get("BOTSHIELD_COLLECT") == "1"
SOURCE_COOKIE = "bs_source"
NAME_RE = re.compile(r"[a-z0-9_-]{1,32}")

# application instance
app = FastAPI()

# serve static files (css, js) from /web/static
app.mount("/web/static", StaticFiles(directory=Path(__file__).parent / "static"), name="web-static")

HTML_FILE = Path(__file__).parent / "static" / "index.html"
FAVICON_FILE = Path(__file__).parent / "static" / "favicon.ico"

# serves the favicon from both /favicon.ico and /web/favicon.ico
@app.get("/favicon.ico", include_in_schema=False)
@app.get("/web/favicon.ico", include_in_schema=False)
def favicon():
    if not FAVICON_FILE.exists():
        raise HTTPException(status_code=404, detail="Favicon not found")
    return FileResponse(FAVICON_FILE)

# Docker healthcheck endpoint
@app.get("/healthz")
def healthz():
    return {"ok": True}

# serves the login page (accepts both /web and /web/)
@app.get("/web", response_class=HTMLResponse)
@app.get("/web/", response_class=HTMLResponse)
def index():
    return HTML_FILE.read_text(encoding="utf-8")

from typing import Optional, Dict, Any
import httpx

# settings to connect to the BotShield API
BOTSHIELD_API_URL = os.environ.get("BOTSHIELD_API_URL", "http://localhost:8000").rstrip("/")
BOTSHIELD_API_KEY = os.environ.get("BOTSHIELD_API_KEY", "dev-only-api-key")
BOTSHIELD_ENFORCE = os.environ.get("BOTSHIELD_ENFORCE", "1") == "1"

# CAPTCHA (Cloudflare Turnstile) for the "verify" decision.
# Defaults to Cloudflare's test keys:
#   sitekey 3x...FF -> forces ticking the box; secret 1x...AA -> validation always passes
# In production the real keys must be set through environment variables
TURNSTILE_SITEKEY = os.environ.get("TURNSTILE_SITEKEY", "3x00000000000000000000FF")
TURNSTILE_SECRET = os.environ.get("TURNSTILE_SECRET", "1x0000000000000000000000000000000AA")
TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

# defines the JSON we expect on login
# here: {"username":"x", "password": "x", "bs_token": "...", "captcha_token": "..."}
class LoginRequest(BaseModel):
    username: str
    password: str
    bs_token: Optional[str] = None
    captcha_token: Optional[str] = None  # only when BotShield said "verify"
    telemetry: Optional[Dict[str, Any]] = None


# the browser asks for the sitekey to draw the widget (the secret never leaves the server)
@app.get("/web/captcha/config")
def captcha_config():
    return {"sitekey": TURNSTILE_SITEKEY}


async def captcha_valid(token: str) -> bool:
    """Checks the widget token with Cloudflare. Any error counts as invalid (fail-closed)."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            res = await client.post(TURNSTILE_VERIFY_URL, data={"secret": TURNSTILE_SECRET, "response": token})
        return res.status_code == 200 and res.json().get("success") is True
    except Exception:
        return False

# login endpoint with server-side verification against BotShield
@app.post("/web/login")
async def login(data: LoginRequest):
    if BOTSHIELD_ENFORCE:
        if not data.bs_token:
            return {"ok": False, "message": "Access denied: missing BotShield token"}

        verify_url = f"{BOTSHIELD_API_URL}/verify" if BOTSHIELD_API_URL.endswith("/v1") else f"{BOTSHIELD_API_URL}/v1/verify"
        headers = {"X-API-Key": BOTSHIELD_API_KEY}

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.post(verify_url, json={"bs_token": data.bs_token}, headers=headers)
        except Exception:
            # network or service failure: fail-closed
            return {"ok": False, "message": "Service error: could not verify with BotShield"}

        if res.status_code == 401:
            return {"ok": False, "message": "Access denied: invalid or expired token"}
        elif res.status_code != 200:
            return {"ok": False, "message": f"Access denied: verification error ({res.status_code})"}

        verify_data = res.json()
        decision = verify_data.get("decision")

        if decision == "block":
            return {"ok": False, "message": "Access blocked: automated activity detected"}
        elif decision in ("verify", "abstain"):
            # uncertain result (doubtful score) or not enough evidence (few keys):
            # it only passes if the CAPTCHA is correct
            if not data.captcha_token:
                return {"ok": False, "captcha": True, "message": "Access held: additional verification required (CAPTCHA)"}
            if not await captcha_valid(data.captcha_token):
                return {"ok": False, "captcha": True, "message": "Invalid CAPTCHA, please try again"}
        elif decision != "allow":
            return {"ok": False, "message": "Access denied by BotShield policy"}

    if (data.username == "demo" and data.password == "1234"):
        return {"ok": True, "message": "Login successful. Welcome"}
    else:
        return {"ok": False, "message": "Incorrect username or password"}


# local feature testing helper: receives the SDK JSON, stores it raw
# in data/raw and appends the feature row to data/features.csv
@app.post("/web/telemetry")
def telemetry(request: Request, data: dict = Body(...)):
    if build_row is None:
        raise HTTPException(status_code=503, detail="hg_features not available")

    now = datetime.now().strftime("%Y%m%dT%H%M%S")
    sid = str(data.get("sid", ""))
    safe_sid = sid if re.fullmatch(r"[A-Za-z0-9-]{1,64}", sid) else uuid.uuid4().hex
    attempt = data.get("attempt", 1)

    # session origin (decided by the server from the cookie, never from the client JSON)
    data["_collect"] = {"source": request.cookies.get(SOURCE_COOKIE, ""), "received_at": now}

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / f"{now}_{safe_sid}_{attempt}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    row = build_row(data, received_at=now)
    append_csv(CSV_FILE, row)
    return {"ok": True, "n_keys": row["n_keys"]}


# local feature testing helper: shows the features CSV as a table
@app.get("/web/features", response_class=HTMLResponse)
def features_table():
    if not CSV_FILE.exists():
        return "<p>No sessions yet. Log in first.</p>"
    with CSV_FILE.open(encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = "".join(f"<th>{html.escape(c)}</th>" for c in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><link rel="icon" type="image/x-icon" href="/web/static/favicon.ico"><title>Features</title>
<style>body{{font-family:sans-serif;margin:16px}} table{{border-collapse:collapse;font-size:12px}}
th,td{{border:1px solid #ccc;padding:4px 6px;white-space:nowrap}} th{{background:#f0f0f0;position:sticky;top:0}}
td:empty{{background:#fafafa}}</style></head>
<body><h3>{len(rows) - 1} sessions · {CSV_FILE}</h3><div style="overflow:auto"><table>
<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></body></html>"""


# entry point for data collection: sets the origin cookie and redirects to the normal login
def _start_collection(kind: str, name: str):
    if not COLLECT:
        raise HTTPException(status_code=404)
    name = name.lower()
    if not NAME_RE.fullmatch(name):
        raise HTTPException(status_code=400, detail="invalid name (a-z, 0-9, _ and -)")
    resp = RedirectResponse("/web/", status_code=303)
    # path="/": the cookie also reaches /api, which uses it to label the data
    resp.set_cookie(SOURCE_COOKIE, f"{kind}:{name}", max_age=3600, httponly=True, samesite="lax", path="/")
    return resp


# humans: /web/study or /web/study?p=maria (without p an anonymous id is generated per browser)
@app.get("/web/study")
def study(p: str | None = None):
    return _start_collection("study", p or f"anon-{uuid.uuid4().hex[:4]}")


# bots: /web/botlab or /web/botlab?bot=<script name>
@app.get("/web/botlab")
def botlab(bot: str | None = None):
    return _start_collection("botlab", bot or "unnamed")


# leaves collection mode: deletes the cookie
@app.get("/web/study/exit")
def study_exit():
    resp = RedirectResponse("/web/", status_code=303)
    resp.delete_cookie(SOURCE_COOKIE, path="/")
    return resp