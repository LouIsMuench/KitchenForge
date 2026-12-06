"""The Android APK calls the Pi cross-origin (SPEC.md section 2).

The bundled frontend runs at http://localhost and reaches the API by the
home-network IP, so exactly that origin gets CORS headers, and /api/health
identifies the server so the APK can tell it from another device.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import APK_ORIGIN, app


def test_health_identifies_kitchenforge() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").json()["app"] == "kitchenforge"


def test_apk_origin_gets_cors_headers() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health", headers={"Origin": APK_ORIGIN})
    assert response.headers["access-control-allow-origin"] == APK_ORIGIN


def test_apk_preflight_for_json_writes_is_answered() -> None:
    with TestClient(app) as client:
        response = client.options(
            "/api/recipes/1",
            headers={
                "Origin": APK_ORIGIN,
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "content-type",
            },
        )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == APK_ORIGIN


def test_other_origins_get_no_cors_headers() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers
