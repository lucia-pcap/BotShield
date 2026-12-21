import pytest
from fastapi.testclient import TestClient

from main import app
from scoring import model as scoring

# these tests use the real model (conftest.fixed_score is not applied)
pytestmark = pytest.mark.real_model

client = TestClient(app)

KEY = [100, 180, "L", 1]


def payload(init_token, n_keys=6):
    return {"v": 1, "sid": "test-scoring", "init_token": init_token,
            "keys": {"user": [KEY] * n_keys, "pass": [KEY] * n_keys, "other": []}}


needs_model = pytest.mark.skipif(not scoring.is_loaded(), reason="ml/artifacts/model.joblib not found")


@needs_model
def test_score_is_probability():
    p = scoring.score(payload("x"))
    assert isinstance(p, float)
    assert 0.0 <= p <= 1.0


@needs_model
def test_score_with_empty_session():
    # without keys or mouse every feature is NaN: the model imputes them and still answers
    p = scoring.score({"v": 1, "sid": "s", "init_token": "x"})
    assert 0.0 <= p <= 1.0


def test_score_none_without_model(monkeypatch):
    monkeypatch.setattr(scoring, "_bundle", None)
    assert scoring.score(payload("x")) is None


def test_score_none_on_error(monkeypatch):
    def boom(data):
        raise ValueError("odd JSON")
    monkeypatch.setattr(scoring, "extract_features", boom)
    if scoring.is_loaded():
        assert scoring.score(payload("x")) is None


def test_telemetry_without_model_abstains(monkeypatch):
    monkeypatch.setattr(scoring, "_bundle", None)
    token = client.get("/v1/init").json()["init_token"]
    body = client.post("/v1/telemetry", json=payload(token)).json()
    assert body["decision"] == "abstain"
    assert "score" not in body          # the score is never given to the browser


@needs_model
def test_telemetry_uses_model():
    token = client.get("/v1/init").json()["init_token"]
    r = client.post("/v1/telemetry", json=payload(token))
    assert r.status_code == 200
    assert r.json()["decision"] in {"allow", "verify", "block"}
