"""Comprehensive authentication, PIN, CSRF, session expiry, and security tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import SESSION_COOKIE_NAME, login_rate_limiter
from app.models.user import User, UserSession


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    login_rate_limiter.reset()
    yield
    login_rate_limiter.reset()


def _setup_owner(
    client: TestClient,
    *,
    username: str = "shahzad",
    password: str = "StrongPass#2026",
    pin: str | None = None,
) -> dict:
    res = client.post(
        "/api/v1/auth/setup",
        json={
            "username": username,
            "display_name": "Shahzad",
            "password": password,
            "pin": pin,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_status_before_and_after_setup_and_argon2_hashing(
    client: TestClient, db_session: Session
):
    status_before = client.get("/api/v1/auth/status").json()
    assert status_before["initialized"] is False
    assert status_before["authenticated"] is False

    # Unauthenticated /auth/me rejected
    assert client.get("/api/v1/auth/me").status_code == 401

    setup_data = _setup_owner(client, pin="4826")
    assert setup_data["user"]["username"] == "shahzad"
    assert setup_data["user"]["pin_enabled"] is True
    assert setup_data["csrf_token"]

    # Password and PIN stored as Argon2id hashes, never plaintext
    user = db_session.execute(select(User)).scalar_one()
    assert user.password_hash.startswith("$argon2id$")
    assert "StrongPass#2026" not in user.password_hash
    assert user.pin_hash is not None and user.pin_hash.startswith("$argon2id$")
    assert "4826" not in user.pin_hash

    # Raw session token never stored in DB
    raw_cookie = client.cookies.get(SESSION_COOKIE_NAME)
    assert raw_cookie is not None
    sess_row = db_session.execute(select(UserSession)).scalar_one()
    assert sess_row.token_hash != raw_cookie
    assert len(sess_row.token_hash) == 64

    # Duplicate setup rejected
    dup = client.post(
        "/api/v1/auth/setup",
        json={"username": "attacker", "password": "AnotherPassword123!"},
    )
    assert dup.status_code == 409

    status_after = client.get("/api/v1/auth/status").json()
    assert status_after["initialized"] is True
    assert status_after["authenticated"] is True
    assert status_after["pin_enabled"] is True


def test_csrf_protection_on_mutating_endpoints(client: TestClient):
    data = _setup_owner(client)
    csrf = data["csrf_token"]

    # Missing CSRF rejected
    assert client.post("/api/v1/auth/logout").status_code == 403
    # Wrong CSRF rejected
    assert (
        client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code
        == 403
    )
    # Valid CSRF succeeds
    ok = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_failed_login_lockout_and_valid_login(client: TestClient):
    _setup_owner(client)
    client.cookies.clear()

    for _ in range(5):
        res = client.post(
            "/api/v1/auth/login",
            json={"username": "shahzad", "password": "WrongPassword!"},
        )
        assert res.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"username": "shahzad", "password": "StrongPass#2026"},
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "account_locked"


def test_pin_configure_login_and_disable(client: TestClient):
    data = _setup_owner(client)
    csrf = data["csrf_token"]

    # Enable PIN
    en = client.put(
        "/api/v1/auth/pin",
        headers={"X-CSRF-Token": csrf},
        json={"current_password": "StrongPass#2026", "enabled": True, "pin": "135790"},
    )
    assert en.status_code == 200
    assert en.json()["pin_enabled"] is True

    client.cookies.clear()

    bad = client.post("/api/v1/auth/login/pin", json={"pin": "000000"})
    assert bad.status_code == 401

    ok = client.post("/api/v1/auth/login/pin", json={"pin": "135790"})
    assert ok.status_code == 200
    new_csrf = ok.json()["csrf_token"]

    dis = client.put(
        "/api/v1/auth/pin",
        headers={"X-CSRF-Token": new_csrf},
        json={"current_password": "StrongPass#2026", "enabled": False},
    )
    assert dis.status_code == 200
    assert dis.json()["pin_enabled"] is False

    client.cookies.clear()
    after_disable = client.post("/api/v1/auth/login/pin", json={"pin": "135790"})
    assert after_disable.status_code == 400


def test_session_expiration_enforced(client: TestClient, db_session: Session):
    _setup_owner(client)
    sess_row = db_session.execute(select(UserSession)).scalar_one()
    sess_row.last_seen_at = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    db_session.commit()

    assert client.get("/api/v1/auth/me").status_code == 401
    db_session.expire_all()
    refreshed = db_session.get(UserSession, sess_row.id)
    assert refreshed is not None and refreshed.revoked_at is not None


def test_change_password_revokes_other_sessions(client: TestClient, db_session: Session):
    _setup_owner(client)
    # Create a second session
    login2 = client.post(
        "/api/v1/auth/login",
        json={"username": "shahzad", "password": "StrongPass#2026", "device_label": "iPhone"},
    )
    assert login2.status_code == 200
    csrf2 = login2.json()["csrf_token"]

    sessions_before = client.get("/api/v1/auth/sessions").json()
    assert len(sessions_before) == 2

    res = client.put(
        "/api/v1/auth/password",
        headers={"X-CSRF-Token": csrf2},
        json={"current_password": "StrongPass#2026", "new_password": "NewStrongPass#2027"},
    )
    assert res.status_code == 200

    sessions_after = client.get("/api/v1/auth/sessions").json()
    assert len(sessions_after) == 1

    # Old password fails, new password works
    client.cookies.clear()
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "shahzad", "password": "StrongPass#2026"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "shahzad", "password": "NewStrongPass#2027"},
        ).status_code
        == 200
    )


def test_sensitive_paths_return_404(client: TestClient):
    for path in ["/data/mymoney.db", "/backups/test.json", "/.env", "/backend/app/main.py"]:
        res = client.get(path)
        assert res.status_code == 404, f"Expected 404 for {path}, got {res.status_code}"
