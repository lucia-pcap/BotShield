# CORS: the demo website can call the API from the browser, another website cannot

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

ALLOWED = "http://localhost:8080"
OTHER = "http://evil.example"


def preflight(origin):
    """Simulates the preflight request (OPTIONS) the browser sends before a POST with JSON."""
    return client.options(
        "/v1/telemetry",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )


def test_preflight_from_demo_web_is_allowed():
    response = preflight(ALLOWED)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_preflight_from_other_origin_is_rejected():
    response = preflight(OTHER)
    assert "access-control-allow-origin" not in response.headers


def test_get_init_from_demo_web_has_cors_header():
    response = client.get("/v1/init", headers={"Origin": ALLOWED})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
