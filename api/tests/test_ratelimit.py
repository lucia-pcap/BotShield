# RATE LIMIT: too many requests from one IP or too many attempts from one sid -> 429

import pytest
from fastapi.testclient import TestClient

from config import RATE_LIMIT_WINDOW
from context.ratelimit import RateLimiter, ip_limiter, sid_limiter
from main import app

client = TestClient(app)

TOO_MANY_BODY = {"detail": "too many requests"}
KEY = [100, 180, "L", 1]


def make_payload(sid="test-session", init_token=None):
    """Builds a minimal valid telemetry JSON with a new init_token."""
    if init_token is None:
        init_token = client.get("/v1/init").json()["init_token"]
    return {
        "v": 1,
        "sid": sid,
        "init_token": init_token,
        "keys": {"user": [KEY] * 4, "pass": [KEY] * 4, "other": []},
    }


@pytest.fixture
def small_limits(monkeypatch):
    """Lowers the limits so the tests do not need 60 requests (monkeypatch restores them afterwards)."""
    monkeypatch.setattr(ip_limiter, "limit", 3)
    monkeypatch.setattr(sid_limiter, "limit", 2)


# --- RateLimiter (logic only, no HTTP) ---

def test_allows_up_to_the_limit_then_rejects():
    limiter = RateLimiter(limit=3, window=60)
    assert [limiter.hit("a", now=t) for t in (0, 10, 20, 30)] == [True, True, True, False]


def test_window_slides():
    # at t=61 the request from t=0 has left the window and there is room for one more
    limiter = RateLimiter(limit=3, window=60)
    for t in (0, 10, 20):
        limiter.hit("a", now=t)
    assert limiter.hit("a", now=61) is True
    assert limiter.hit("a", now=62) is False


def test_rejected_requests_are_not_counted():
    # insisting does not extend the penalty: at t=61 it passes again even if it tried at t=30..59
    limiter = RateLimiter(limit=1, window=60)
    limiter.hit("a", now=0)
    for t in range(30, 60):
        assert limiter.hit("a", now=t) is False
    assert limiter.hit("a", now=61) is True


def test_keys_are_independent():
    limiter = RateLimiter(limit=1, window=60)
    assert limiter.hit("a", now=0) is True
    assert limiter.hit("b", now=0) is True
    assert limiter.hit("a", now=1) is False


def test_old_keys_are_forgotten():
    # without purging, every IP or sid ever seen would stay in memory
    limiter = RateLimiter(limit=5, window=60)
    for i in range(100):
        limiter.hit(f"ip-{i}", now=0)
    limiter.hit("new", now=61)
    assert list(limiter._hits) == ["new"]


def test_clear_forgets_everything():
    limiter = RateLimiter(limit=1, window=60)
    limiter.hit("a", now=0)
    limiter.clear()
    assert limiter.hit("a", now=1) is True


# --- per-IP limit ---

def test_init_is_limited_per_ip(small_limits):
    for _ in range(3):
        assert client.get("/v1/init").status_code == 200
    response = client.get("/v1/init")
    assert response.status_code == 429
    assert response.json() == TOO_MANY_BODY
    assert response.headers["Retry-After"] == str(RATE_LIMIT_WINDOW)


def test_init_and_telemetry_share_the_ip_limit(small_limits):
    # 2 /v1/init + 1 /v1/telemetry = 3 requests: the next one is refused
    payload = make_payload()
    client.get("/v1/init")
    assert client.post("/v1/telemetry", json=payload).status_code == 200
    assert client.get("/v1/init").status_code == 429


def test_ip_limit_applies_before_validating_the_json(small_limits):
    # a bot sending garbage also spends its limit
    for _ in range(3):
        assert client.post("/v1/telemetry", json={}).status_code == 422
    assert client.post("/v1/telemetry", json={}).status_code == 429


def test_other_ips_are_not_affected(small_limits):
    for _ in range(4):
        client.get("/v1/init")
    other_client = TestClient(app, client=("203.0.113.7", 50000))
    assert other_client.get("/v1/init").status_code == 200


def test_health_and_verify_are_not_limited_per_ip(small_limits):
    # /healthz is used by monitors; /v1/verify is called by the client backend for all its users
    for _ in range(4):
        client.get("/v1/init")
    assert client.get("/healthz").status_code == 200
    assert client.post("/v1/verify", json={"bs_token": "x"}).status_code == 401


# --- per-sid limit ---

def test_telemetry_is_limited_per_sid(monkeypatch):
    monkeypatch.setattr(sid_limiter, "limit", 2)
    for _ in range(2):
        assert client.post("/v1/telemetry", json=make_payload()).status_code == 200
    response = client.post("/v1/telemetry", json=make_payload())
    assert response.status_code == 429
    assert response.json() == TOO_MANY_BODY


def test_other_sids_are_not_affected(monkeypatch):
    monkeypatch.setattr(sid_limiter, "limit", 1)
    assert client.post("/v1/telemetry", json=make_payload(sid="session-a")).status_code == 200
    assert client.post("/v1/telemetry", json=make_payload(sid="session-a")).status_code == 429
    assert client.post("/v1/telemetry", json=make_payload(sid="session-b")).status_code == 200


def test_sid_limit_does_not_consume_the_init_token(monkeypatch):
    # rejected by the sid limit -> the token was not marked as used and can be used later
    monkeypatch.setattr(sid_limiter, "limit", 1)
    client.post("/v1/telemetry", json=make_payload(sid="session-a"))
    init_token = client.get("/v1/init").json()["init_token"]
    assert client.post("/v1/telemetry", json=make_payload(sid="session-a", init_token=init_token)).status_code == 429

    sid_limiter.clear()
    assert client.post("/v1/telemetry", json=make_payload(sid="session-a", init_token=init_token)).status_code == 200


def test_invalid_token_does_not_count_for_the_sid(monkeypatch):
    # the sid limit comes after the signature: fake tokens do not fill memory with made-up sids
    monkeypatch.setattr(sid_limiter, "limit", 1)
    for _ in range(3):
        assert client.post("/v1/telemetry", json=make_payload(init_token="not-a-jwt")).status_code == 401
    assert client.post("/v1/telemetry", json=make_payload()).status_code == 200
