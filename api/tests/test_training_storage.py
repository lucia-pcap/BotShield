# TESTS FOR THE TELEMETRY COPY IN THE TRAINING TABLE (ai_training_telemetry_events)

import logging

import psycopg
import pytest
from fastapi.testclient import TestClient

from db import DatabaseNotConfigured
from main import app

client = TestClient(app)


def payload():
    """Minimal valid JSON with a new init_token and a field Pydantic does not know."""
    return {
        "v": 1,
        "sid": "training-test",
        "init_token": client.get("/v1/init").json()["init_token"],
        "keys": {"user": [[10, 20, "L", None]] * 6, "pass": []},
        "future_sdk_field": {"preserve": True},
    }


def test_stores_original_payload(training_storage):
    """The JSON is stored as it arrives, unknown fields included."""
    original = payload()
    assert client.post("/v1/telemetry", json=original).status_code == 200
    training_storage.assert_called_once_with(original)


@pytest.mark.parametrize("field,value,status", [
    ("v", 2, 422),                  # JSON that fails validation
    ("init_token", "invalid", 401), # fake token
])
def test_rejected_requests_are_not_stored(training_storage, field, value, status):
    """Rejected requests never reach the table."""
    original = payload()
    original[field] = value
    assert client.post("/v1/telemetry", json=original).status_code == status
    training_storage.assert_not_called()


def test_replayed_request_is_not_stored_twice(training_storage):
    """A JSON resent with the same init_token is only stored the first time."""
    original = payload()
    assert client.post("/v1/telemetry", json=original).status_code == 200
    assert client.post("/v1/telemetry", json=original).status_code == 401
    training_storage.assert_called_once()


@pytest.mark.parametrize("error", [
    psycopg.OperationalError("private details"),
    DatabaseNotConfigured(),
])
def test_storage_failure_does_not_break_login(training_storage, decision_storage, caplog, error):
    """If the training copy fails the login goes on, and the log does not leak the error message."""
    training_storage.side_effect = error
    with caplog.at_level(logging.ERROR):
        response = client.post("/v1/telemetry", json=payload())

    assert response.status_code == 200
    assert "bs_token" in response.json()
    decision_storage.assert_called_once()   # the decision is still stored
    assert "Could not store training telemetry" in caplog.text
    assert "private details" not in caplog.text


# --- origin label (bs_source cookie set by web_login on /web/study and /web/botlab) ---

def stored(training_storage) -> dict:
    """JSON passed to save_telemetry."""
    training_storage.assert_called_once()
    return training_storage.call_args.args[0]


@pytest.mark.parametrize("source", ["study:maria", "study:anon-a6d9", "botlab:l2"])
def test_source_cookie_labels_training_copy(training_storage, source):
    """With a valid cookie, the copy carries _collect.source, which hg_features uses as the label."""
    original = payload()
    labeled = TestClient(app, cookies={"bs_source": source})
    assert labeled.post("/v1/telemetry", json=original).status_code == 200
    assert stored(training_storage) == {**original, "_collect": {"source": source}}


@pytest.mark.parametrize("source", ["admin:x", "study:", "study:Maria", "study:a b", "study:" + "a" * 33, "human"])
def test_invalid_source_cookie_is_ignored(training_storage, source):
    """A cookie in a format web_login would never set labels nothing."""
    original = payload()
    labeled = TestClient(app, cookies={"bs_source": source})
    assert labeled.post("/v1/telemetry", json=original).status_code == 200
    assert "_collect" not in stored(training_storage)


@pytest.mark.parametrize("cookie", [None, "botlab:l2"])
def test_client_cannot_choose_its_label(training_storage, cookie):
    """A _collect sent inside the JSON is removed: the label only comes from the server cookie."""
    forged = {**payload(), "_collect": {"source": "study:fake-human"}}
    c = TestClient(app, cookies={"bs_source": cookie} if cookie else None)
    assert c.post("/v1/telemetry", json=forged).status_code == 200
    saved = stored(training_storage)
    assert saved.get("_collect") == ({"source": cookie} if cookie else None)


def test_decision_table_keeps_original_payload(training_storage, decision_storage):
    """The label only goes to the training table; the decisions table stores the JSON as it arrives."""
    original = payload()
    labeled = TestClient(app, cookies={"bs_source": "study:maria"})
    assert labeled.post("/v1/telemetry", json=original).status_code == 200
    assert decision_storage.call_args.args[0] == original
