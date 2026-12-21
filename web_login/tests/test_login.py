import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
import httpx

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from app import app

client = TestClient(app)

def test_login_missing_bs_token_rejected():
    response = client.post("/web/login", json={"username": "demo", "password": "1234"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "missing botshield token" in data["message"].lower()

@patch("httpx.AsyncClient.post")
def test_login_allowed_success(mock_post):
    mock_post.return_value = httpx.Response(200, json={"sid": "s1", "decision": "allow"})
    response = client.post("/web/login", json={"username": "demo", "password": "1234", "bs_token": "valid-token"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert "welcome" in data["message"].lower()

@patch("httpx.AsyncClient.post")
def test_login_allowed_wrong_credentials(mock_post):
    mock_post.return_value = httpx.Response(200, json={"sid": "s1", "decision": "allow"})
    response = client.post("/web/login", json={"username": "demo", "password": "wrongpassword", "bs_token": "valid-token"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "incorrect" in data["message"].lower()

@patch("httpx.AsyncClient.post")
def test_login_blocked_by_botshield(mock_post):
    mock_post.return_value = httpx.Response(200, json={"sid": "s1", "decision": "block"})
    response = client.post("/web/login", json={"username": "demo", "password": "1234", "bs_token": "blocked-token"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "blocked" in data["message"].lower()

@patch("httpx.AsyncClient.post")
def test_login_invalid_or_expired_token(mock_post):
    mock_post.return_value = httpx.Response(401, json={"detail": "invalid bs_token"})
    response = client.post("/web/login", json={"username": "demo", "password": "1234", "bs_token": "expired-token"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "token" in data["message"].lower()

@patch("httpx.AsyncClient.post")
def test_login_service_error_fail_closed(mock_post):
    mock_post.side_effect = httpx.ConnectError("Connection refused")
    response = client.post("/web/login", json={"username": "demo", "password": "1234", "bs_token": "any-token"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "service error" in data["message"].lower()

def test_favicon_endpoints():
    for path in ["/favicon.ico", "/web/favicon.ico", "/web/static/favicon.ico"]:
        response = client.get(path)
        assert response.status_code == 200
        assert len(response.content) > 0

def test_index_html_includes_favicon():
    response = client.get("/web/")
    assert response.status_code == 200
    assert '<link rel="icon" type="image/x-icon" href="/web/static/favicon.ico">' in response.text

