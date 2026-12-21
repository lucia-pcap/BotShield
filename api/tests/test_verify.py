# VERIFY: the client backend redeems the bs_token (only once) for the decision

import time

import jwt
import pytest
from fastapi.testclient import TestClient

from config import BS_TOKEN_TTL, CLIENT_API_KEYS, JWT_ALGORITHM, JWT_SECRET
from main import app
from security.tokens import create_bs_token

client = TestClient(app)

URL = "/v1/verify"
SID = "test-session"
API_KEY_HEADERS = {"X-API-Key": CLIENT_API_KEYS[0]}
INVALID_TOKEN_BODY = {"detail": "invalid bs_token"}
INVALID_KEY_BODY = {"detail": "invalid api key"}


def post_verify(bs_token, headers=API_KEY_HEADERS):
    """Sends a bs_token to /v1/verify with the valid API key (by default)."""
    return client.post(URL, json={"bs_token": bs_token}, headers=headers)


def make_bs_token(secret=JWT_SECRET, **overrides):
    """
    Hand-builds a bs_token that create_bs_token() would never create (expired, another secret...).

    Params:
        secret: signing key (default: the real JWT_SECRET)
        **overrides: claim values to replace (e.g. exp=0)
    Returns:
        JWT
    """
    now = int(time.time())
    claims = {
        "jti": "test-bs-jti", "iat": now, "exp": now + BS_TOKEN_TTL,
        "typ": "bs", "sid": SID, "decision": "allow",
    }
    claims.update(overrides)
    return jwt.encode(claims, secret, algorithm=JWT_ALGORITHM)


# --- valid requests ---

@pytest.mark.parametrize("decision", ["allow", "verify", "block", "abstain"])
def test_valid_token_returns_sid_and_decision(decision):
    response = post_verify(create_bs_token(SID, decision))
    assert response.status_code == 200
    assert response.json() == {"sid": SID, "decision": decision}


def test_full_flow_init_telemetry_verify():
    # the whole path: the SDK asks for a token, sends telemetry, and the client backend verifies
    init_token = client.get("/v1/init").json()["init_token"]
    payload = {
        "v": 1,
        "sid": SID,
        "init_token": init_token,
        "keys": {"user": [[100, 180, "L", 1]] * 4, "pass": [[100, 180, "L", 1]] * 4, "other": []},
    }
    telemetry = client.post("/v1/telemetry", json=payload).json()

    response = post_verify(telemetry["bs_token"])
    assert response.status_code == 200
    assert response.json() == {"sid": SID, "decision": telemetry["decision"]}


# --- API key ---

def test_missing_api_key_is_rejected():
    response = post_verify(create_bs_token(SID, "allow"), headers={})
    assert response.status_code == 401
    assert response.json() == INVALID_KEY_BODY


def test_wrong_api_key_is_rejected():
    response = post_verify(create_bs_token(SID, "allow"), headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 401
    assert response.json() == INVALID_KEY_BODY


def test_api_key_is_checked_before_the_token():
    # without a key, /v1/verify cannot be used to test whether a stolen token is good
    response = post_verify("not-a-jwt", headers={})
    assert response.json() == INVALID_KEY_BODY


def test_rejected_api_key_does_not_consume_the_token():
    bs_token = create_bs_token(SID, "allow")
    post_verify(bs_token, headers={"X-API-Key": "wrong-key"})
    assert post_verify(bs_token).status_code == 200


# --- bs_token ---

def test_reused_token_is_rejected():
    bs_token = create_bs_token(SID, "allow")
    assert post_verify(bs_token).status_code == 200
    response = post_verify(bs_token)
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


def test_expired_token_is_rejected():
    response = post_verify(make_bs_token(exp=int(time.time()) - 1))
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


def test_bad_signature_token_is_rejected():
    response = post_verify(make_bs_token(secret="another-secret-of-at-least-32-bytes!!"))
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


def test_init_token_is_not_a_bs_token():
    # both are signed with the same secret: only typ tells them apart
    init_token = client.get("/v1/init").json()["init_token"]
    response = post_verify(init_token)
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


def test_garbage_token_is_rejected():
    response = post_verify("not-a-jwt")
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


# --- request format ---

def test_missing_bs_token_is_rejected():
    response = client.post(URL, json={}, headers=API_KEY_HEADERS)
    assert response.status_code == 422


def test_too_long_token_is_rejected():
    response = post_verify("a" * 3000)
    assert response.status_code == 422
