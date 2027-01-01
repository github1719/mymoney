"""Tests for /api/v1/health endpoint and baseline security headers."""

from fastapi.testclient import TestClient


def test_health_endpoint_ok_and_headers(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["app"] == "MyMoney"
    assert body["database"] == "ok"
    assert body["currency"] == "INR"

    # Baseline security headers (allows same-origin mic only for local offline Whisper)
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["referrer-policy"] == "no-referrer"
    assert "microphone=(self)" in res.headers["permissions-policy"]
    assert "default-src 'self'" in res.headers["content-security-policy"]


def test_unknown_api_route_returns_json_error(client: TestClient):
    res = client.get("/api/v1/does-not-exist")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_found"
