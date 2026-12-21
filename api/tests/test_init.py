from fastapi.testclient import TestClient

from main import app
from config import INIT_TOKEN_TTL
from security.tokens import verify_init_token

client = TestClient(app)

URL = "/v1/init"


def test_init_returns_token_and_ttl():
    response = client.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"init_token", "expires_in"}
    assert body["expires_in"] == INIT_TOKEN_TTL


def test_init_token_verifies():
    token = client.get(URL).json()["init_token"]
    claims = verify_init_token(token)
    assert claims["exp"] - claims["iat"] == INIT_TOKEN_TTL


def test_init_is_not_cached():
    assert client.get(URL).headers["cache-control"] == "no-store"


def test_two_calls_give_different_jti():
    first = verify_init_token(client.get(URL).json()["init_token"])
    second = verify_init_token(client.get(URL).json()["init_token"])
    assert first["jti"] != second["jti"]
