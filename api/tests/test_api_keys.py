# API KEYS: only client backends with a valid key get through

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from config import CLIENT_API_KEYS
from security.api_keys import require_api_key

# minimal app just for these tests: one endpoint protected by the dependency
app = FastAPI()


@app.get("/protected")
def protected(api_key: str = Depends(require_api_key)):
    return {"ok": True}


client = TestClient(app)

VALID_KEY = CLIENT_API_KEYS[0]
INVALID_KEY_BODY = {"detail": "invalid api key"}


def test_valid_api_key_passes():
    response = client.get("/protected", headers={"X-API-Key": VALID_KEY})
    assert response.status_code == 200


def test_header_name_is_case_insensitive():
    response = client.get("/protected", headers={"x-api-key": VALID_KEY})
    assert response.status_code == 200


def test_missing_api_key_is_rejected():
    response = client.get("/protected")
    assert response.status_code == 401
    assert response.json() == INVALID_KEY_BODY


def test_wrong_api_key_is_rejected():
    response = client.get("/protected", headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 401
    assert response.json() == INVALID_KEY_BODY


def test_empty_api_key_is_rejected():
    response = client.get("/protected", headers={"X-API-Key": ""})
    assert response.status_code == 401


def test_prefix_of_valid_key_is_rejected():
    response = client.get("/protected", headers={"X-API-Key": VALID_KEY[:-1]})
    assert response.status_code == 401


def test_non_ascii_api_key_is_rejected_not_500():
    # without .encode(), compare_digest would crash on non-ASCII characters and the API would return 500
    response = client.get("/protected", headers={"X-API-Key": "key-with-ñ".encode("latin-1")})
    assert response.status_code == 401
