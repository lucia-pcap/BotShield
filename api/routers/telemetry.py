# -- RECEIVES THE SDK TELEMETRY AND MAKES A DECISION

import logging
import re

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request

import store
from db import DatabaseNotConfigured, save_decision, save_telemetry
from context import consistency
from context.ratelimit import limit_ip, limit_sid
from models.telemetry import Telemetry
from decision.engine import decide
from scoring.model import score as model_score
from security.tokens import InvalidInitToken, verify_init_token, create_bs_token


router = APIRouter(prefix="/v1")
logger = logging.getLogger(__name__)

# warning level so it shows up in the uvicorn console without configuring logging (for the demo)
log = logging.getLogger("botshield.telemetry")

# same message for any problem with the token: the client must not learn why it failed
INVALID_TOKEN_DETAIL = "invalid init_token"

# training data label: web_login sets it in this cookie (/web/study, /web/botlab).
# Same format as NAME_RE in web_login/app.py
SOURCE_COOKIE = "bs_source"
SOURCE_RE = re.compile(r"(study|botlab):[a-z0-9_-]{1,32}")


def training_copy(payload: dict, request: Request) -> dict:
    """
    Copy of the JSON for the training table, with the session's origin.

    Params:
        payload: JSON exactly as the SDK sent it
        request: HTTP request, to read the bs_source cookie
    Returns:
        the same JSON without any "_collect" the client may have sent and, if the cookie is valid,
        with "_collect": {"source": "study:<name>"} (or "botlab:<name>"), the format hg_features reads
    """
    # only the server decides the label: a bot could send "_collect" to pass as human
    copy = {k: v for k, v in payload.items() if k != "_collect"}
    source = request.cookies.get(SOURCE_COOKIE, "")
    if SOURCE_RE.fullmatch(source):
        copy["_collect"] = {"source": source}
    return copy


async def read_sdk_json(request: Request) -> dict:
    # keeps the extra fields and avoids adding Pydantic's defaults to the JSON
    try:
        return await request.json()
    except ValueError:
        # empty body or not JSON: 422 like any invalid JSON, not a 500.
        # JSONDecodeError and UnicodeDecodeError inherit from ValueError
        raise HTTPException(status_code=422, detail="invalid JSON body")


# rate limit per IP before anything else, even before validating the JSON
@router.post("/telemetry", dependencies=[Depends(limit_ip)])
def receive_telemetry(
    data: Telemetry,
    request: Request,
    payload: dict = Depends(read_sdk_json),
):
    """
    Receives the telemetry of a login and decides what to do.

    Params:
       data: telemetry JSON sent by the SDK, already validated
       request: HTTP request, to read its headers
    Returns:
       sid, decision (allow, verify, block or abstain) and bs_token
    Raises:
       HTTPException 401: the init_token is invalid, expired or already used
       HTTPException 429: too many requests from this IP or too many attempts for this sid

    """
    # 1. signature first, so nobody can fill the store with made-up jtis
    try:
        claims = verify_init_token(data.init_token)
    except InvalidInitToken:
        raise HTTPException(status_code=401, detail=INVALID_TOKEN_DETAIL)

    # 2. attempt limit per session. Goes after the signature (so nobody can fill memory
    #    with made-up sids) and before marking the jti (so the token is not spent if rejected)
    limit_sid(data.sid)

    # 3. single use: checks and marks the jti in one atomic step
    if not store.check_and_mark(claims["jti"], claims["exp"]):
        raise HTTPException(status_code=401, detail=INVALID_TOKEN_DETAIL)

    # 4. copy of the whole JSON for training the ML model.
    #    Goes after the token check: only valid, non-repeated telemetry is stored.
    #    Carries the label (study / botlab) if the session comes from /web/study or /web/botlab
    try:
        save_telemetry(training_copy(payload, request))
    except (psycopg.Error, DatabaseNotConfigured) as exc:
        # only the error type: the message could contain connection details
        logger.error("Could not store training telemetry (%s)", type(exc).__name__)

    # only the keys typed into the login fields count as evidence
    n_keys = len(data.keys.user) + len(data.keys.pass_)

    # does the browser contradict itself? (headers vs what the SDK reads). Reasons are never sent to the client
    reasons = consistency.check(request.headers.get("user-agent"), data.meta.device)

    # bot probability according to the model (None if there is no model -> ABSTAIN). by_alias: "pass", not "pass_",
    # because hg_features reads the JSON with the SDK names. The score is never sent to the browser
    score = model_score(data.model_dump(by_alias=True))

    outcome = decide(score, n_keys, inconsistent=bool(reasons))
    log.warning("sid=%s score=%s n_keys=%d inconsistent=%s decision=%s",
                data.sid, None if score is None else round(score, 3), n_keys, bool(reasons), outcome.value)

    # in the table, 1 means maximum trust (the model's score is bot risk)
    # without a model there is no score: trust_score is stored as NULL
    trust_score = None if score is None else 1 - score
    reasons_text = {
        "allow": "Low risk, enough keystrokes and no inconsistencies.",
        "verify": "Verification required because of the score or inconsistencies.",
        "block": "The risk reaches the block threshold.",
        "abstain": "Not enough evidence to decide (too few keystrokes or model unavailable).",
    }
    explanation = (
        f"{reasons_text[outcome.value]} "
        f"Bot probability: {'unavailable' if score is None else round(score, 3)}; "
        f"keystrokes: {n_keys}; "
        f"inconsistencies: {', '.join(reasons) or 'none'}."
    )

    try:
        save_decision(payload, trust_score, outcome.value, explanation)
    except (psycopg.Error, DatabaseNotConfigured) as exc:
        logger.error("Could not store the evaluation (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Could not store the evaluation.",
        ) from exc

    # signed proof of the decision: the client backend will redeem it at /v1/verify
    bs_token = create_bs_token(data.sid, outcome.value)

    return {"sid": data.sid, "decision": outcome.value, "bs_token": bs_token}
