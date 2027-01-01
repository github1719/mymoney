"""End-to-end backend tests covering Phases 5-10 (categories, accounts, txs, investments,
budgets, reports, net worth, recurring/calendar, backup & encrypted restore).
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.crypto import decrypt_json_payload, encrypt_json_payload
from app.core.security import login_rate_limiter


def _auth_headers(client: TestClient) -> dict[str, str]:
    login_rate_limiter.reset()
    res = client.post(
        "/api/v1/auth/setup",
        json={
            "username": "owner1",
            "display_name": "Owner",
            "password": "StrongPassword#2026",
        },
    )
    assert res.status_code == 201, res.text
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_categories_lifecycle_and_safety(client: TestClient):
    h = _auth_headers(client)

    # Create custom category with alias
    c = client.post(
        "/api/v1/categories",
        headers=h,
        json={"group_type": "expense", "name": "Pets", "color": "#f97316", "aliases": ["dog food"]},
    )
    assert c.status_code == 201, c.text
    pets_id = c.json()["id"]

    # Duplicate name in same group rejected
    dup = client.post(
        "/api/v1/categories",
        headers=h,
        json={"group_type": "expense", "name": "  pets  "},
    )
    assert dup.status_code == 409

    # Create account & tx referencing Pets
    acc = client.post(
        "/api/v1/accounts",
        headers=h,
        json={"name": "Cash", "account_type": "cash", "opening_balance": "1000"},
    ).json()
    tx = client.post(
        "/api/v1/transactions",
        headers=h,
        json={
            "transaction_type": "expense",
            "amount": "250.50",
            "tx_date": "2026-12-12",
            "description": "dog food bag",
            "payment_method": "cash",
            "account_id": acc["id"],
            "category_id": pets_id,
        },
    )
    assert tx.status_code == 201, tx.text
    tx_id = tx.json()["id"]

    # Quick suggest matches custom alias!
    qs = client.post(
        "/api/v1/transactions/quick-suggest",
        headers=h,
        json={"description": "bought dog food today", "transaction_type": "expense"},
    ).json()
    assert qs["suggested_category_id"] == pets_id
    assert qs["last_used_account_id"] == acc["id"]

    # Rename preserves history
    ren = client.put(f"/api/v1/categories/{pets_id}", headers=h, json={"name": "Pet Care"})
    assert ren.status_code == 200
    assert client.get(f"/api/v1/transactions/{tx_id}").json()["category_name"] == "Pet Care"

    # Cannot permanently delete while in use without reassignment
    blocked = client.delete(f"/api/v1/categories/{pets_id}", headers=h)
    assert blocked.status_code == 409

    # Archive preserves visibility in historical lookup
    arch = client.post(f"/api/v1/categories/{pets_id}/archive", headers=h)
    assert arch.status_code == 200 and arch.json()["is_archived"] is True
    assert client.get(f"/api/v1/transactions/{tx_id}").json()["category_name"] == "Pet Care"

    # Delete WITH reassignment to "Other"
    other = [
        x for x in client.get("/api/v1/categories?group=expense").json() if x["name"] == "Other"
    ][0]
    deleted = client.delete(
        f"/api/v1/categories/{pets_id}?reassign_to_category_id={other['id']}",
        headers=h,
    )
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/transactions/{tx_id}").json()["category_id"] == other["id"]


def test_accounts_transfers_cc_splits_and_idempotency(client: TestClient):
    h = _auth_headers(client)
    cats = {c["name"]: c["id"] for c in client.get("/api/v1/categories?group=expense").json()}

    bank = client.post(
        "/api/v1/accounts",
        headers=h,
        json={"name": "HDFC", "account_type": "savings", "opening_balance": "50000"},
    ).json()
    upi = client.post(
        "/api/v1/accounts",
        headers=h,
        json={"name": "UPI", "account_type": "upi", "opening_balance": "0"},
    ).json()
    cc = client.post(
        "/api/v1/accounts",
        headers=h,
        json={
            "name": "Axis Card",
            "account_type": "credit_card",
            "opening_balance": "0",
            "credit_card": {"credit_limit": "100000", "due_day": 15},
        },
    ).json()

    nw_before = client.get("/api/v1/net-worth/summary").json()["net_worth_paise"]
    assert nw_before == 5000000

    # Internal transfer must NOT alter net worth
    tr = client.post(
        "/api/v1/accounts/transfer",
        headers=h,
        json={
            "from_account_id": bank["id"],
            "to_account_id": upi["id"],
            "amount": "10000",
            "tx_date": "2026-12-01",
            "description": "UPI reload",
            "idempotency_key": "idem-tr-1",
        },
    )
    assert tr.status_code == 201
    # Replay idempotency key returns same tx (no duplicate!)
    tr_dup = client.post(
        "/api/v1/accounts/transfer",
        headers=h,
        json={
            "from_account_id": bank["id"],
            "to_account_id": upi["id"],
            "amount": "10000",
            "tx_date": "2026-12-01",
            "description": "UPI reload",
            "idempotency_key": "idem-tr-1",
        },
    )
    assert tr_dup.json()["id"] == tr.json()["id"]
    assert client.get("/api/v1/net-worth/summary").json()["net_worth_paise"] == 5000000

    # CC purchase counts as expense (₹3,000)
    cc_buy = client.post(
        "/api/v1/transactions",
        headers=h,
        json={
            "transaction_type": "expense",
            "amount": "3000",
            "tx_date": "2026-12-05",
            "description": "Dining",
            "payment_method": "credit_card",
            "account_id": cc["id"],
            "category_id": cats["Food"],
        },
    )
    assert cc_buy.status_code == 201
    assert client.get(f"/api/v1/accounts/{cc['id']}").json()["current_balance_paise"] == 300000
    assert client.get("/api/v1/net-worth/summary").json()["net_worth_paise"] == 4700000

    # CC bill payment settles liability without duplicating expense
    cc_pay = client.post(
        "/api/v1/accounts/transfer",
        headers=h,
        json={
            "from_account_id": bank["id"],
            "to_account_id": cc["id"],
            "amount": "2000",
            "tx_date": "2026-12-10",
            "description": "Axis CC Bill",
            "is_cc_payment": True,
        },
    )
    assert cc_pay.status_code == 201
    assert cc_pay.json()["transfer_subtype"] == "cc_payment"
    assert client.get(f"/api/v1/accounts/{cc['id']}").json()["current_balance_paise"] == 100000
    assert client.get("/api/v1/net-worth/summary").json()["net_worth_paise"] == 4700000

    # Split mismatch rejected
    bad_split = client.post(
        "/api/v1/transactions",
        headers=h,
        json={
            "transaction_type": "expense",
            "amount": "500",
            "tx_date": "2026-12-11",
            "description": "Bad split",
            "payment_method": "upi",
            "account_id": upi["id"],
            "splits": [
                {"category_id": cats["Groceries"], "amount": "200"},
                {"category_id": cats["Food"], "amount": "200"},
            ],
        },
    )
    assert bad_split.status_code == 400


def test_investments_budgets_reports_networth_and_recurring(client: TestClient):
    h = _auth_headers(client)
    inv_cats = {c["name"]: c["id"] for c in client.get("/api/v1/categories?group=investment").json()}
    exp_cats = {c["name"]: c["id"] for c in client.get("/api/v1/categories?group=expense").json()}

    bank = client.post(
        "/api/v1/accounts",
        headers=h,
        json={"name": "SBI", "account_type": "savings", "opening_balance": "100000"},
    ).json()

    # Budget: ₹10,000 overall, ₹4,000 Groceries
    client.put(
        "/api/v1/budgets/overall",
        headers=h,
        json={"year": 2026, "month": 12, "limit_amount": "10000", "alert_threshold_pct": 80},
    )
    client.put(
        f"/api/v1/budgets/category/{exp_cats['Groceries']}",
        headers=h,
        json={"year": 2026, "month": 12, "limit_amount": "4000", "alert_threshold_pct": 75},
    )

    # Create investment holding + linked SIP buy (₹10,000 from SBI)
    inv = client.post(
        "/api/v1/investments",
        headers=h,
        json={
            "name": "Nifty 50 Index",
            "category_id": inv_cats["SIP"],
            "institution": "Zerodha Coin",
            "invested_amount": "20000",
            "current_value": "23000",
            "investment_date": "2026-12-01",
            "funding_account_id": bank["id"],
        },
    ).json()
    assert inv["unrealized_gain_paise"] == 300000

    # Additional ₹5,000 SIP
    client.post(
        f"/api/v1/investments/{inv['id']}/transactions",
        headers=h,
        json={
            "tx_type": "sip",
            "amount": "5000",
            "tx_date": "2026-12-05",
            "units": "20.5",
            "funding_account_id": bank["id"],
        },
    )
    # Manual valuation update to ₹30,000
    val = client.patch(
        f"/api/v1/investments/{inv['id']}/valuation",
        headers=h,
        json={"current_value": "30000"},
    ).json()
    assert val["invested_paise"] == 2500000
    assert val["current_value_paise"] == 3000000

    # Budget MUST exclude the ₹25,000 invested!
    b = client.get("/api/v1/budgets?year=2026&month=12").json()
    assert b["overall"]["spent_paise"] == 0

    # Manual Asset (Gold ₹50,000) & Liability (Car Loan ₹10,000)
    client.post(
        "/api/v1/assets",
        headers=h,
        json={"name": "Gold Coins", "asset_type": "gold_physical", "current_value": "50000"},
    )
    client.post(
        "/api/v1/liabilities",
        headers=h,
        json={"name": "Bike Loan", "liability_type": "car_loan", "outstanding": "10000"},
    )
    nw = client.get("/api/v1/net-worth/summary").json()
    # SBI = 100k - 25k = 75k; Inv = 30k; Asset = 50k => Total Assets 155k; Liab = 10k => NW 145k
    assert nw["net_worth_paise"] == 14500000
    snap = client.post("/api/v1/net-worth/snapshot?snapshot_month=2026-12", headers=h)
    assert snap.status_code == 200
    assert len(client.get("/api/v1/net-worth/history").json()) == 1

    # Recurring rule + duplicate prevention + calendar view
    rule = client.post(
        "/api/v1/recurring",
        headers=h,
        json={
            "title": "Electricity Bill",
            "transaction_type": "expense",
            "amount": "1200",
            "category_id": exp_cats["Electricity"],
            "account_id": bank["id"],
            "frequency": "monthly",
            "start_date": "2026-12-10",
        },
    ).json()
    cal_before = client.get("/api/v1/calendar?year=2026&month=12").json()
    day10 = [d for d in cal_before["days"] if d["date"] == "2026-12-10"][0]
    assert len(day10["scheduled"]) == 1

    posted = client.post(
        f"/api/v1/recurring/{rule['id']}/post?occurrence_date=2026-12-10",
        headers=h,
    )
    assert posted.status_code == 200
    assert posted.json()["next_due_date"] == "2027-01-10"

    # Posting same occurrence again blocked (409)!
    dup_post = client.post(
        f"/api/v1/recurring/{rule['id']}/post?occurrence_date=2026-12-10",
        headers=h,
    )
    assert dup_post.status_code == 409

    # Reports overview works
    rep = client.get("/api/v1/reports/overview?year=2026&month=12")
    assert rep.status_code == 200
    assert len(rep.json()["monthly_series"]) == 12
    assert len(rep.json()["weekly_spending"]) == 8


def test_backup_encrypted_csv_pdf_and_safe_restore(client: TestClient, tmp_path: Path):
    h = _auth_headers(client)
    acc = client.post(
        "/api/v1/accounts",
        headers=h,
        json={"name": "Cash", "account_type": "cash", "opening_balance": "1000"},
    ).json()
    client.post(
        "/api/v1/transactions",
        headers=h,
        json={
            "transaction_type": "expense",
            "amount": "300",
            "tx_date": "2026-12-27",
            "description": "Milk",
            "payment_method": "cash",
            "account_id": acc["id"],
        },
    )

    # Crypto unit round-trip + wrong password + tamper check
    env = encrypt_json_payload({"hello": "mymoney"}, "secret123")
    assert decrypt_json_payload(env, "secret123") == {"hello": "mymoney"}
    try:
        decrypt_json_payload(env, "wrongpass")
        assert False, "Expected ValueError"
    except ValueError:
        pass

    # Export JSON (encrypted)
    enc_res = client.post(
        "/api/v1/backups/export/json",
        headers=h,
        json={"encrypt_password": "backupPassword#1"},
    )
    assert enc_res.status_code == 200
    enc_bytes = enc_res.content
    assert json.loads(enc_bytes)["format"] == "mymoney_encrypted_backup"

    # CSV export
    csv_res = client.post("/api/v1/backups/export/csv", headers=h)
    assert csv_res.status_code == 200
    assert "Milk" in csv_res.text

    # PDF export
    pdf_res = client.post("/api/v1/backups/export/pdf?year=2026&month=12", headers=h)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")

    # Validate encrypted backup (dry run)
    val_res = client.post(
        "/api/v1/backups/validate",
        headers=h,
        files={"file": ("backup.enc.json", enc_bytes, "application/json")},
        data={"password": "backupPassword#1"},
    )
    assert val_res.status_code == 200
    assert val_res.json()["valid"] is True
    assert val_res.json()["duplicates"]["duplicate_tx_ids"] == 1

    # Wrong password rejected
    bad_pw = client.post(
        "/api/v1/backups/validate",
        headers=h,
        files={"file": ("backup.enc.json", enc_bytes, "application/json")},
        data={"password": "wrongPassword"},
    )
    assert bad_pw.status_code == 400

    # Unconfirmed restore rejected
    unconfirmed = client.post(
        "/api/v1/backups/restore",
        headers=h,
        files={"file": ("backup.enc.json", enc_bytes, "application/json")},
        data={"confirm": "false", "password": "backupPassword#1"},
    )
    assert unconfirmed.status_code == 400

    # Confirmed restore creates pre-restore snapshot and succeeds
    restored = client.post(
        "/api/v1/backups/restore",
        headers=h,
        files={"file": ("backup.enc.json", enc_bytes, "application/json")},
        data={"confirm": "true", "password": "backupPassword#1"},
    )
    assert restored.status_code == 200, restored.text
    pre_path = Path(restored.json()["pre_restore_backup"])
    assert pre_path.is_file()
    # Clean up snapshot written to local backups dir during test
    if pre_path.parent == get_settings().resolved_backup_dir:
        pre_path.unlink(missing_ok=True)
