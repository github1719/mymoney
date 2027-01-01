"""Multi-user registration, concurrent sessions, PIN scoping, and strict data isolation tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import login_rate_limiter
from app.database.session import get_db
from app.main import create_app


def _make_client(db_session: Session) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)


def test_multi_user_concurrent_sessions_and_strict_isolation(db_session: Session):
    login_rate_limiter.reset()
    client_a = _make_client(db_session)
    client_b = _make_client(db_session)

    # User A registers
    reg_a = client_a.post(
        "/api/v1/auth/register",
        json={
            "username": "alice",
            "display_name": "Alice",
            "password": "AlicePassword#2027",
            "pin": "1111",
        },
    )
    assert reg_a.status_code == 201, reg_a.text
    csrf_a = reg_a.json()["csrf_token"]

    # User B registers simultaneously
    reg_b = client_b.post(
        "/api/v1/auth/register",
        json={
            "username": "bob",
            "display_name": "Bob",
            "password": "BobPassword#2027",
            "pin": "2222",
        },
    )
    assert reg_b.status_code == 201, reg_b.text
    csrf_b = reg_b.json()["csrf_token"]

    # Duplicate username rejected
    dup = client_b.post(
        "/api/v1/auth/register",
        json={"username": "ALICE", "password": "OtherPassword#2027"},
    )
    assert dup.status_code == 409

    # Both sessions remain active concurrently
    assert client_a.get("/api/v1/auth/me").json()["user"]["username"] == "alice"
    assert client_b.get("/api/v1/auth/me").json()["user"]["username"] == "bob"

    # Both users received their own 31 seeded categories
    assert len(client_a.get("/api/v1/categories").json()) == 31
    assert len(client_b.get("/api/v1/categories").json()) == 31

    # Alice creates an account and transaction
    acc_a = client_a.post(
        "/api/v1/accounts",
        headers={"X-CSRF-Token": csrf_a},
        json={"name": "Alice HDFC", "account_type": "savings", "opening_balance": "50000"},
    ).json()
    tx_a = client_a.post(
        "/api/v1/transactions",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "transaction_type": "expense",
            "amount": "1200",
            "tx_date": "2027-01-02",
            "description": "Electricity",
            "payment_method": "upi",
            "account_id": acc_a["id"],
        },
    ).json()

    # Bob sees zero of Alice's data
    assert client_b.get("/api/v1/accounts").json() == []
    assert client_b.get("/api/v1/transactions").json()["total"] == 0
    assert client_b.get("/api/v1/dashboard?scope=month&year=2027&month=1").json()["kpis"]["expense_paise"] == 0

    # Bob cannot read, edit, or delete Alice's account or transaction
    assert client_b.get(f"/api/v1/accounts/{acc_a['id']}").status_code == 404
    assert client_b.get(f"/api/v1/transactions/{tx_a['id']}").status_code == 404
    assert (
        client_b.delete(f"/api/v1/transactions/{tx_a['id']}", headers={"X-CSRF-Token": csrf_b}).status_code
        == 404
    )

    # Bob's backup export contains zero Alice transactions
    bob_snap = client_b.post("/api/v1/backups/export/json", headers={"X-CSRF-Token": csrf_b}).json()
    assert len(bob_snap["data"]["transactions"]) == 0
    assert len(bob_snap["data"]["accounts"]) == 0

    # Multi-user PIN login requires username when multiple users have PINs
    client_b.cookies.clear()
    no_user_pin = client_b.post("/api/v1/auth/login/pin", json={"pin": "2222"})
    assert no_user_pin.status_code == 400
    assert no_user_pin.json()["error"]["code"] == "username_required"

    ok_pin = client_b.post("/api/v1/auth/login/pin", json={"username": "bob", "pin": "2222"})
    assert ok_pin.status_code == 200
    assert ok_pin.json()["user"]["username"] == "bob"


def test_allow_registration_flag_can_disable_signup(client: TestClient, monkeypatch):
    login_rate_limiter.reset()
    settings = get_settings()
    monkeypatch.setattr(settings, "allow_registration", False)

    res = client.post(
        "/api/v1/auth/register",
        json={"username": "blocked", "password": "StrongPassword#2027"},
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "registration_disabled"
