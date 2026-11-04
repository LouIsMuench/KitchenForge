"""API tests for the optional passcode (SPEC.md section 10).

Section 10 has exactly two states: no `KITCHENFORGE_PASSCODE` means no login at
all, a set one means the cookie is checked on every `/api` call. Both are tested
here, plus the cookie's absence-flags (HttpOnly, 30 days).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.routers import auth


@pytest.fixture(name="passcode")
def passcode_fixture(monkeypatch: pytest.MonkeyPatch) -> str:
    """Set KITCHENFORGE_PASSCODE for the duration of one test (SPEC.md §10)."""
    value = "geheim-123"
    monkeypatch.setenv("KITCHENFORGE_PASSCODE", value)
    return value


def test_without_a_passcode_no_login_is_needed(client: TestClient) -> None:
    """SPEC.md section 10: "Wenn nicht gesetzt: kein Login"."""
    status = client.get("/api/auth/status")

    assert status.status_code == 200
    assert status.json() == {"required": False, "authenticated": True}
    # And protected data is simply reachable.
    assert client.get("/api/ingredients").status_code == 200


def test_with_a_passcode_the_api_is_locked(
    client: TestClient, passcode: str
) -> None:
    """SPEC.md section 10: the middleware checks every /api call."""
    status = client.get("/api/auth/status")
    assert status.json() == {"required": True, "authenticated": False}

    blocked = client.get("/api/ingredients")
    assert blocked.status_code == 401
    assert blocked.json()["detail"] == "Nicht angemeldet."


def test_health_stays_public_for_the_server_probe(
    client: TestClient, passcode: str
) -> None:
    """docker-compose waits on /api/health, so it must never need a cookie."""
    assert client.get("/api/health").status_code == 200


def test_login_sets_an_httponly_cookie_and_unlocks_the_api(
    client: TestClient, passcode: str
) -> None:
    """SPEC.md section 10: HttpOnly cookie, 30 days."""
    response = client.post("/api/auth/login", json={"passcode": passcode})

    assert response.status_code == 200
    assert response.json() == {"required": True, "authenticated": True}
    set_cookie = response.headers["set-cookie"]
    assert auth.COOKIE_NAME in set_cookie
    assert "HttpOnly" in set_cookie
    assert f"Max-Age={auth.COOKIE_MAX_AGE_SECONDS}" in set_cookie
    # 30 days.
    assert auth.COOKIE_MAX_AGE_SECONDS == 30 * 24 * 60 * 60

    # The cookie is now sent by the client, so the API opens up.
    assert client.get("/api/ingredients").status_code == 200
    assert client.get("/api/auth/status").json()["authenticated"] is True


def test_a_wrong_passcode_is_rejected(client: TestClient, passcode: str) -> None:
    """SPEC.md section 10: one shared secret, checked in constant time."""
    response = client.post("/api/auth/login", json={"passcode": "falsch"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Falscher Passcode."
    assert client.get("/api/ingredients").status_code == 401


def test_logout_drops_the_cookie(client: TestClient, passcode: str) -> None:
    """SPEC.md section 10: logging out invalidates the session."""
    client.post("/api/auth/login", json={"passcode": passcode})
    assert client.get("/api/ingredients").status_code == 200

    client.post("/api/auth/logout")

    assert client.get("/api/ingredients").status_code == 401


def test_a_forged_cookie_is_not_accepted(client: TestClient, passcode: str) -> None:
    """The cookie is an HMAC of the passcode, so guessing it is not enough."""
    client.cookies.set(auth.COOKIE_NAME, "deadbeef")

    assert client.get("/api/ingredients").status_code == 401


def test_changing_the_passcode_invalidates_old_cookies(
    client: TestClient, passcode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new secret must not keep old sessions alive."""
    client.post("/api/auth/login", json={"passcode": passcode})
    assert client.get("/api/ingredients").status_code == 200

    monkeypatch.setenv("KITCHENFORGE_PASSCODE", "ein-anderes-geheimnis")

    assert client.get("/api/ingredients").status_code == 401


def test_the_cookie_never_carries_the_passcode(client: TestClient, passcode: str) -> None:
    """A leaked cookie must not be a leaked secret (SPEC.md section 10)."""
    response = client.post("/api/auth/login", json={"passcode": passcode})

    assert passcode not in response.headers["set-cookie"]


def test_recipe_images_need_the_cookie_too(client: TestClient, passcode: str) -> None:
    """Private photos under /images are guarded like the API."""
    assert client.get("/images/whatever.webp").status_code == 401

    client.post("/api/auth/login", json={"passcode": passcode})
    assert client.get("/images/whatever.webp").status_code != 401


def test_the_cookie_secret_is_random_per_install_and_persisted(tmp_path) -> None:
    first = auth.load_cookie_secret(tmp_path / "a" / "cookie-secret")
    again = auth.load_cookie_secret(tmp_path / "a" / "cookie-secret")
    other = auth.load_cookie_secret(tmp_path / "b" / "cookie-secret")

    assert len(first) == 32
    assert first == again
    assert first != other


def test_a_truncated_secret_file_is_replaced(tmp_path) -> None:
    path = tmp_path / "cookie-secret"
    path.write_bytes(b"short")

    secret = auth.load_cookie_secret(path)

    assert len(secret) == 32
    assert path.read_bytes() == secret
