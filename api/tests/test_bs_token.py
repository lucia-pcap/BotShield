# BS_TOKEN: the signed proof of the decision that the client backend redeems at /v1/verify

import base64
import json
import time

import jwt
import pytest

from config import BS_TOKEN_TTL, JWT_ALGORITHM, JWT_SECRET
from security.tokens import (
    InvalidBsToken,
    InvalidInitToken,
    create_bs_token,
    create_init_token,
    verify_bs_token,
    verify_init_token,
)

SID = "test-session"


def make_bs_token(secret=JWT_SECRET, drop=(), **overrides):
    """
    Hand-builds a bs_token that create_bs_token() would never create (expired, another secret, missing claims...).

    Params:
        secret: signing key (default: the real JWT_SECRET)
        drop: names of the claims to leave out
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
    for name in drop:
        claims.pop(name, None)
    return jwt.encode(claims, secret, algorithm=JWT_ALGORITHM)


def b64url(data: dict) -> str:
    """Encodes a dict as a base64url JSON segment without padding, like one part of a JWT."""
    raw = json.dumps(data).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# --- valid tokens ---

@pytest.mark.parametrize("decision", ["allow", "verify", "block", "abstain"])
def test_created_token_verifies_and_keeps_sid_and_decision(decision):
    claims = verify_bs_token(create_bs_token(SID, decision))
    assert set(claims) == {"jti", "iat", "exp", "typ", "sid", "decision"}
    assert claims["typ"] == "bs"
    assert claims["sid"] == SID
    assert claims["decision"] == decision


def test_exp_is_iat_plus_bs_ttl():
    claims = verify_bs_token(create_bs_token(SID, "allow"))
    assert claims["exp"] - claims["iat"] == BS_TOKEN_TTL


def test_each_bs_token_has_a_different_jti():
    jtis = {verify_bs_token(create_bs_token(SID, "allow"))["jti"] for _ in range(50)}
    assert len(jtis) == 50


# --- rejected tokens ---

def test_bad_signature_is_rejected():
    token = make_bs_token(secret="another-secret-that-is-32-bytes-long")
    with pytest.raises(InvalidBsToken):
        verify_bs_token(token)


def test_tampered_decision_is_rejected():
    # an attacker swaps "block" for "allow" without knowing the secret: the signature stops matching
    header, payload, signature = create_bs_token(SID, "block").split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["decision"] = "allow"
    with pytest.raises(InvalidBsToken):
        verify_bs_token(f"{header}.{b64url(claims)}.{signature}")


def test_expired_bs_token_is_rejected():
    token = make_bs_token(iat=1000, exp=2000)
    with pytest.raises(InvalidBsToken):
        verify_bs_token(token)


@pytest.mark.parametrize("claim", ["exp", "iat", "jti", "typ", "sid", "decision"])
def test_missing_claim_is_rejected(claim):
    token = make_bs_token(drop=[claim])
    with pytest.raises(InvalidBsToken):
        verify_bs_token(token)


@pytest.mark.parametrize("garbage", ["", "mock-bs-token", "a.b.c", "not.a.jwt.at.all"])
def test_garbage_is_rejected(garbage):
    with pytest.raises(InvalidBsToken):
        verify_bs_token(garbage)


# --- the two types are not interchangeable ---

def test_init_token_is_not_a_bs_token():
    with pytest.raises(InvalidBsToken):
        verify_bs_token(create_init_token())


def test_bs_token_is_not_an_init_token():
    with pytest.raises(InvalidInitToken):
        verify_init_token(create_bs_token(SID, "allow"))


def test_bs_typ_with_init_type_is_rejected():
    # it has sid and decision, but claims to be an init_token
    token = make_bs_token(typ="init")
    with pytest.raises(InvalidBsToken):
        verify_bs_token(token)
