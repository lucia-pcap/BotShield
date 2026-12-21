import psycopg
import pytest
from fastapi.testclient import TestClient

from db import DatabaseNotConfigured
from main import app
from routers import telemetry

client = TestClient(app)


def payload(n_keys=6):
    return {
        "v": 1,
        "sid": "persistence-test",
        "init_token": client.get("/v1/init").json()["init_token"],
        "keys": {"user": [[10, 20, "L", None]] * n_keys, "pass": []},
        "future_sdk_field": {"preserve": True},
    }


@pytest.mark.parametrize("risk,n_keys,decision", [
    (0.1, 6, "allow"), (0.1, 0, "abstain"),
    (0.5, 6, "verify"), (0.8, 6, "block"),
])
def test_stores_original_payload_and_same_decision(monkeypatch, decision_storage, risk, n_keys, decision):
    monkeypatch.setattr(telemetry, "model_score", lambda data: risk)
    original = payload(n_keys)
    response = client.post("/v1/telemetry", json=original)
    assert response.status_code == 200
    assert response.json()["decision"] == decision
    decision_storage.assert_called_once()
    stored, confidence, result, explanation = decision_storage.call_args.args
    assert stored == original
    assert confidence == pytest.approx(1 - risk)
    assert result == decision
    assert f"Bot probability: {risk}" in explanation
    assert f"keystrokes: {n_keys}" in explanation


def test_inconsistency_reason_is_stored(decision_storage):
    original = payload()
    original["meta"] = {"device": {"ua": "sdk-user-agent"}}
    response = client.post("/v1/telemetry", json=original, headers={"User-Agent": "different"})
    assert response.json()["decision"] == "verify"
    assert "ua_header_mismatch" in decision_storage.call_args.args[3]


@pytest.mark.parametrize("invalid,status", [("schema", 422), ("token", 401)])
def test_rejected_requests_are_not_inserted(decision_storage, invalid, status):
    original = payload()
    original["v" if invalid == "schema" else "init_token"] = 2 if invalid == "schema" else "invalid"
    assert client.post("/v1/telemetry", json=original).status_code == status
    decision_storage.assert_not_called()


@pytest.mark.parametrize("error", [psycopg.OperationalError("private details"), DatabaseNotConfigured()])
def test_storage_failure_returns_503_without_token(decision_storage, error):
    decision_storage.side_effect = error
    response = client.post("/v1/telemetry", json=payload())
    assert response.status_code == 503
    assert response.json() == {"detail": "Could not store the evaluation."}


def test_replayed_request_is_not_inserted_twice(decision_storage):
    original = payload()
    assert client.post("/v1/telemetry", json=original).status_code == 200
    assert client.post("/v1/telemetry", json=original).status_code == 401
    decision_storage.assert_called_once()
