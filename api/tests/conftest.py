# SHARED PYTEST FIXTURES: CLEAN JTI STORE, RATE LIMITS AT ZERO AND HAND-MADE TOKENS

import time
from unittest.mock import Mock

import jwt
import pytest

import store
from context.ratelimit import ip_limiter, sid_limiter
from config import INIT_TOKEN_TTL, JWT_ALGORITHM, JWT_SECRET


@pytest.fixture(autouse=True)
def decision_storage(monkeypatch):
    """Isolates the HTTP tests from PostgreSQL and lets them check the INSERTs."""
    save = Mock()
    monkeypatch.setattr("routers.telemetry.save_decision", save)
    return save


@pytest.fixture(autouse=True)
def clean_store():
    """Starts and ends each test with an empty jti store, so tests do not depend on each other."""
    store.clear()
    yield
    store.clear()


@pytest.fixture(autouse=True)
def clean_rate_limits():
    """Starts and ends each test with the rate limit counters at zero (every test comes from the same IP)."""
    ip_limiter.clear()
    sid_limiter.clear()
    yield
    ip_limiter.clear()
    sid_limiter.clear()


@pytest.fixture(autouse=True)
def fixed_score(request, monkeypatch):
    """
    /v1/telemetry uses a fixed score of 0.1 (what used to be FAKE_SCORE), so the flow tests
    do not depend on the trained model. The model tests (test_scoring.py) carry the
    real_model marker and are not affected.
    """
    if "real_model" in request.keywords:
        return
    monkeypatch.setattr("routers.telemetry.model_score", lambda data: 0.1)


@pytest.fixture
def make_token():
    """
    Factory of tokens that create_init_token() would never create
    (expired, signed with another secret, missing claims...).

    Params (of the returned function):
        secret: signing key (default: the real JWT_SECRET)
        drop: names of the claims to leave out
        **overrides: claim values to replace (e.g. exp=0)
    Returns:
        function that returns a JWT
    """
    def _make(secret=JWT_SECRET, drop=(), **overrides):
        now = int(time.time())
        claims = {"jti": "test-jti", "iat": now, "exp": now + INIT_TOKEN_TTL, "typ": "init"}
        claims.update(overrides)
        for name in drop:
            claims.pop(name, None)
        return jwt.encode(claims, secret, algorithm=JWT_ALGORITHM)

    return _make

@pytest.fixture(autouse=True)
def training_storage(monkeypatch):
    """Isolates the tests from PostgreSQL and lets them check what goes into the training table."""
    save = Mock()
    monkeypatch.setattr("routers.telemetry.save_telemetry", save)
    return save
