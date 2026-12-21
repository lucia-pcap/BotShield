from fastapi.testclient import TestClient

from main import app
from decision.engine import MIN_KEYSTROKES
from security.tokens import verify_bs_token

client = TestClient(app)

URL = "/v1/telemetry"

# a fake key: [down, up, category, distance]
KEY = [100, 180, "L", 1]

# body of any 401: it must not say why the token failed
INVALID_TOKEN_BODY = {"detail": "invalid init_token"}


def get_init_token():
    """Asks GET /v1/init for a real single-use token."""
    return client.get("/v1/init").json()["init_token"]


def make_payload(n_user_keys=4, n_pass_keys=4, init_token=None):
    """Builds a minimal valid telemetry JSON with the given number of keys and a new token."""
    if init_token is None:
        init_token = get_init_token()
    return {
        "v": 1,
        "sid": "test-session",
        "init_token": init_token,
        "keys": {
            "user": [KEY] * n_user_keys,
            "pass": [KEY] * n_pass_keys,
            "other": [],
        },
    }


# --- valid requests ---

def test_valid_telemetry_returns_decision():
    response = client.post(URL, json=make_payload())
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"sid", "decision", "bs_token"}
    assert body["sid"] == "test-session"
    assert body["decision"] == "allow"


def test_bs_token_carries_sid_and_decision():
    # the client backend trusts what is inside the bs_token, not the JSON of the response
    body = client.post(URL, json=make_payload()).json()
    claims = verify_bs_token(body["bs_token"])
    assert claims["sid"] == body["sid"]
    assert claims["decision"] == body["decision"]


def test_few_keys_abstains():
    payload = make_payload(n_user_keys=MIN_KEYSTROKES - 1, n_pass_keys=0)
    body = client.post(URL, json=payload).json()
    assert body["decision"] == "abstain"
    # there is a bs_token too: the client backend must know BotShield abstained
    assert verify_bs_token(body["bs_token"])["decision"] == "abstain"


def test_other_keys_do_not_count():
    payload = make_payload(n_user_keys=0, n_pass_keys=0)
    payload["keys"]["other"] = [KEY] * 20
    response = client.post(URL, json=payload)
    assert response.json()["decision"] == "abstain"


# --- invalid requests are rejected (422) ---

def test_wrong_version_is_rejected():
    payload = make_payload()
    payload["v"] = 2
    assert client.post(URL, json=payload).status_code == 422


def test_missing_sid_is_rejected():
    payload = make_payload()
    del payload["sid"]
    assert client.post(URL, json=payload).status_code == 422


def test_too_many_keys_is_rejected():
    payload = make_payload(n_user_keys=201)
    assert client.post(URL, json=payload).status_code == 422


def test_missing_init_token_is_rejected():
    payload = make_payload()
    del payload["init_token"]
    assert client.post(URL, json=payload).status_code == 422


def test_rejected_payload_does_not_consume_the_token():
    # the 422 happens before the endpoint runs, so the token stays unused
    payload = make_payload()
    payload["v"] = 2
    assert client.post(URL, json=payload).status_code == 422

    payload["v"] = 1
    assert client.post(URL, json=payload).status_code == 200


def test_empty_json_object_is_rejected():
    # {} -> v, sid and init_token are missing
    assert client.post(URL, json={}).status_code == 422


def test_empty_body_is_rejected():
    # empty body: it used to crash in read_sdk_json and return a 500
    response = client.post(URL, content=b"", headers={"Content-Type": "application/json"})
    assert response.status_code == 422


# --- an invalid init_token is rejected (401, always with the same body) ---

def test_bad_signature_token_is_rejected(make_token):
    token = make_token(secret="another-secret-that-is-32-bytes-long")
    response = client.post(URL, json=make_payload(init_token=token))
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


def test_expired_token_is_rejected(make_token):
    token = make_token(iat=1000, exp=2000)
    response = client.post(URL, json=make_payload(init_token=token))
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


def test_reused_token_is_rejected():
    payload = make_payload()
    assert client.post(URL, json=payload).status_code == 200

    response = client.post(URL, json=payload)
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY


def test_garbage_token_is_rejected():
    response = client.post(URL, json=make_payload(init_token="mock-init-token"))
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN_BODY
