import base64
import json

import jwt
import pytest

from config import INIT_TOKEN_TTL
from security.tokens import InvalidInitToken, create_init_token, verify_init_token


def b64url(data: dict) -> str:
    """Encodes a dict as a base64url JSON segment without padding, like one part of a JWT."""
    raw = json.dumps(data).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# --- valid tokens ---

def test_created_token_verifies():
    claims = verify_init_token(create_init_token())
    assert set(claims) == {"jti", "iat", "exp", "typ"}
    assert claims["typ"] == "init"


def test_exp_is_iat_plus_ttl():
    claims = verify_init_token(create_init_token())
    assert claims["exp"] - claims["iat"] == INIT_TOKEN_TTL


def test_each_token_has_a_different_jti():
    jtis = {verify_init_token(create_init_token())["jti"] for _ in range(50)}
    assert len(jtis) == 50


# --- rejected tokens ---

def test_bad_signature_is_rejected(make_token):
    token = make_token(secret="another-secret-that-is-32-bytes-long")
    with pytest.raises(InvalidInitToken):
        verify_init_token(token)


def test_tampered_payload_is_rejected():
    header, _, signature = create_init_token().split(".")
    fake_payload = b64url({"jti": "invented", "iat": 0, "exp": 9999999999})
    with pytest.raises(InvalidInitToken):
        verify_init_token(f"{header}.{fake_payload}.{signature}")


def test_expired_token_is_rejected(make_token):
    token = make_token(iat=1000, exp=2000)
    with pytest.raises(InvalidInitToken):
        verify_init_token(token)


@pytest.mark.parametrize("claim", ["exp", "iat", "jti", "typ"])
def test_missing_claim_is_rejected(make_token, claim):
    token = make_token(drop=[claim])
    with pytest.raises(InvalidInitToken):
        verify_init_token(token)


@pytest.mark.parametrize("typ", ["bs", "", "INIT"])
def test_other_token_type_is_rejected(make_token, typ):
    # good signature but not an init_token (e.g. a bs_token): they are not interchangeable
    token = make_token(typ=typ)
    with pytest.raises(InvalidInitToken):
        verify_init_token(token)


def test_alg_none_is_rejected():
    # unsigned token: the header says "none" and the signature is empty
    token = jwt.encode({"jti": "x", "iat": 0, "exp": 9999999999}, None, algorithm="none")
    with pytest.raises(InvalidInitToken):
        verify_init_token(token)


@pytest.mark.parametrize("garbage", ["", "mock-init-token", "a.b.c", "not.a.jwt.at.all"])
def test_garbage_is_rejected(garbage):
    with pytest.raises(InvalidInitToken):
        verify_init_token(garbage)
