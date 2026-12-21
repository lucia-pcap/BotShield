from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from main import app
import config
from routers import console

client = TestClient(app)

@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(config, "CONSOLE_API_KEY", "console-test-secret")
    monkeypatch.setattr(config, "DB_HOST", "localhost")
    monkeypatch.setattr(console, "get_db_password", lambda: "test-password")
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = {
        "total": 1, "avg_score": .9, "allow": 1, "verify": 0, "block": 0, "abstain": 0,
    }
    conn.execute.return_value.fetchall.return_value = [{
        "id": "1", "evaluated_at": "2026-11-16T12:00:00Z", "trust_score": .9,
        "decision": "allow", "explanation": "Low risk", "telemetry": {"sid": "session-1"},
    }]
    @contextmanager
    def connect(**kwargs):
        yield conn
    monkeypatch.setattr(console.psycopg, "connect", connect)
    return conn

HEADERS = {"Authorization": "Bearer console-test-secret"}

def test_requires_separate_admin_key(db):
    assert client.get('/v1/console/decisions').status_code == 401
    assert client.get('/v1/console/decisions', headers={"X-API-Key": "dev-only-api-key"}).status_code == 401
    db.execute.assert_not_called()

def test_disabled_without_configuration(db, monkeypatch):
    monkeypatch.setattr(config, 'CONSOLE_API_KEY', '')
    assert client.get('/v1/console/decisions', headers=HEADERS).status_code == 503
    db.execute.assert_not_called()

def test_parameterized_filters_and_pagination(db):
    attack = "' OR 1=1 --"
    res = client.get('/v1/console/decisions', headers=HEADERS, params={
        'q': attack, 'decision': 'allow', 'min_score': .5, 'page': 2,
    })
    assert res.status_code == 200
    assert res.headers['cache-control'] == 'no-store'
    assert res.json()['items'][0]['telemetry']['sid'] == 'session-1'
    calls = db.execute.call_args_list
    assert 'READ ONLY' in calls[0].args[0]
    query, params = calls[-1].args
    assert attack not in query
    assert params == ['allow', .5, 1, attack, attack, attack, 25, 25]
    assert 'ORDER BY evaluated_at DESC, id DESC' in query

@pytest.mark.parametrize('params', [ {'decision':'delete'}, {'page':0}, {'page_size':101},
    {'min_score':-.1}, {'min_score':.9,'max_score':.1}, {'start':'bad-date'}, {'start':'2026-11-16T00:00:00'},
    {'start':'2026-11-17T00:00:00Z','end':'2026-11-16T00:00:00Z'}])
def test_rejects_invalid_filters(db, params):
    assert client.get('/v1/console/decisions', headers=HEADERS, params=params).status_code == 422
    db.execute.assert_not_called()

def test_database_error_does_not_leak_details(db):
    db.execute.side_effect = console.psycopg.OperationalError('private host and credentials')
    res = client.get('/v1/console/decisions', headers=HEADERS)
    assert res.status_code == 503
    assert 'private' not in res.text
