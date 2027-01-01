"""Tests for Dashboard calculations, financial isolation rules, splits, and period views."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import login_rate_limiter
from app.database.seed import seed_defaults
from app.models.account import Account, CreditCard
from app.models.budget import Budget
from app.models.category import Category
from app.models.investment import Investment
from app.models.transaction import Transaction, TransactionSplit


def _authenticate(client: TestClient) -> str:
    login_rate_limiter.reset()
    res = client.post(
        "/api/v1/auth/setup",
        json={
            "username": "dashowner",
            "display_name": "Dash Owner",
            "password": "StrongPassword#99",
        },
    )
    assert res.status_code == 201
    return res.json()["user"]["id"]


def _get_cat(db: Session, user_id: str, group: str, name: str) -> Category:
    return db.execute(
        select(Category).where(
            Category.user_id == user_id, Category.group_type == group, Category.name == name
        )
    ).scalar_one()


def test_dashboard_requires_auth(client: TestClient):
    res = client.get("/api/v1/dashboard")
    assert res.status_code == 401


def test_dashboard_financial_rules_and_isolation(client: TestClient, db_session: Session):
    uid = _authenticate(client)

    salary_cat = _get_cat(db_session, uid, "income", "Salary")
    groc_cat = _get_cat(db_session, uid, "expense", "Groceries")
    food_cat = _get_cat(db_session, uid, "expense", "Food")
    petrol_cat = _get_cat(db_session, uid, "expense", "Petrol")
    sip_cat = _get_cat(db_session, uid, "investment", "SIP")

    bank = Account(
        user_id=uid,
        name="HDFC Savings",
        account_type="savings",
        opening_balance_paise=10000000,  # ₹1,00,000
        opening_balance_date="2026-01-01",
    )
    upi = Account(
        user_id=uid,
        name="UPI Wallet",
        account_type="upi",
        opening_balance_paise=500000,  # ₹5,000
        opening_balance_date="2026-01-01",
    )
    cc = Account(
        user_id=uid,
        name="ICICI Amazon Card",
        account_type="credit_card",
        opening_balance_paise=0,
        opening_balance_date="2026-01-01",
    )
    db_session.add_all([bank, upi, cc])
    db_session.flush()
    db_session.add(CreditCard(account_id=cc.id, credit_limit_paise=20000000))

    # Monthly overall budget: ₹20,000 (alert at 80%)
    db_session.add(
        Budget(user_id=uid, year=2026, month=12, category_id=None, limit_paise=2000000, alert_threshold_pct=80)
    )

    # 1. Salary income: ₹95,000 -> bank
    db_session.add(
        Transaction(
            user_id=uid,
            transaction_type="income",
            amount_paise=9500000,
            tx_date="2026-12-01",
            occurred_at="2026-12-01T09:00:00+00:00",
            description="Monthly salary",
            payment_method="net_banking",
            account_id=bank.id,
            category_id=salary_cat.id,
        )
    )
    # 2. Credit card purchase (counts as household expense!): ₹4,000 Petrol
    db_session.add(
        Transaction(
            user_id=uid,
            transaction_type="expense",
            amount_paise=400000,
            tx_date="2026-12-05",
            occurred_at="2026-12-05T10:00:00+00:00",
            description="Petrol",
            payment_method="credit_card",
            account_id=cc.id,
            category_id=petrol_cat.id,
        )
    )
    # 3. Credit card bill payment (settlement transfer — MUST NOT duplicate expense!)
    db_session.add(
        Transaction(
            user_id=uid,
            transaction_type="transfer",
            transfer_subtype="cc_payment",
            amount_paise=250000,
            tx_date="2026-12-10",
            occurred_at="2026-12-10T10:00:00+00:00",
            description="CC Bill Payment",
            payment_method="net_banking",
            account_id=bank.id,
            to_account_id=cc.id,
        )
    )
    # 4. Internal transfer bank -> UPI (NOT income, NOT expense)
    db_session.add(
        Transaction(
            user_id=uid,
            transaction_type="transfer",
            transfer_subtype="account_transfer",
            amount_paise=1000000,
            tx_date="2026-12-06",
            occurred_at="2026-12-06T10:00:00+00:00",
            description="Top-up UPI",
            payment_method="upi",
            account_id=bank.id,
            to_account_id=upi.id,
        )
    )
    # 5. Investment SIP: ₹15,000 (MUST NOT count as household expense or budget!)
    db_session.add(
        Transaction(
            user_id=uid,
            transaction_type="investment",
            amount_paise=1500000,
            tx_date="2026-12-07",
            occurred_at="2026-12-07T07:00:00+00:00",
            description="Monthly SIP",
            payment_method="auto_debit",
            account_id=bank.id,
            category_id=sip_cat.id,
        )
    )
    # 6. Split expense: ₹1,500 (₹1,000 Groceries + ₹500 Food)
    split_tx = Transaction(
        user_id=uid,
        transaction_type="expense",
        amount_paise=150000,
        tx_date="2026-12-08",
        occurred_at="2026-12-08T12:00:00+00:00",
        description="Supermarket run",
        payment_method="upi",
        account_id=upi.id,
        is_split=True,
    )
    db_session.add(split_tx)
    db_session.flush()
    db_session.add_all(
        [
            TransactionSplit(
                transaction_id=split_tx.id, category_id=groc_cat.id, amount_paise=100000, sort_order=0
            ),
            TransactionSplit(
                transaction_id=split_tx.id, category_id=food_cat.id, amount_paise=50000, sort_order=1
            ),
        ]
    )
    # 7. Refund: ₹500 on Groceries (reduces net expense without inflating income!)
    db_session.add(
        Transaction(
            user_id=uid,
            transaction_type="refund",
            amount_paise=50000,
            tx_date="2026-12-09",
            occurred_at="2026-12-09T12:00:00+00:00",
            description="Grocery refund",
            payment_method="upi",
            account_id=upi.id,
            category_id=groc_cat.id,
        )
    )
    # 8. Investment holding with manual valuation
    db_session.add(
        Investment(
            user_id=uid,
            name="Parag Parikh Flexi Cap",
            category_id=sip_cat.id,
            invested_paise=5000000,
            current_value_paise=5750000,
            last_valued_at="2026-12-15T10:00:00+00:00",
        )
    )
    db_session.commit()

    # Query December 2026
    res = client.get("/api/v1/dashboard?scope=month&year=2026&month=12")
    assert res.status_code == 200, res.text
    data = res.json()

    kpis = data["kpis"]
    assert kpis["income_paise"] == 9500000
    assert kpis["gross_expense_paise"] == 550000  # ₹4,000 + ₹1,500
    assert kpis["refund_reimbursement_paise"] == 50000  # ₹500 refund
    assert kpis["expense_paise"] == 500000  # Net ₹5,000 ONLY! (CC bill, transfer, SIP excluded)
    assert kpis["investment_amount_paise"] == 1500000  # ₹15,000
    assert kpis["transfer_amount_paise"] == 1250000  # ₹10,000 + ₹2,500
    assert kpis["remaining_balance_paise"] == 7500000  # ₹95,000 - ₹5,000 - ₹15,000
    assert kpis["net_savings_paise"] == 9000000  # ₹95,000 - ₹5,000
    assert kpis["savings_rate_pct"] == 94.7

    # Account balances
    bal_by_name = {a["name"]: a for a in data["accounts"]}
    # HDFC: 1,00,000 + 95,000 - 2,500 (CC) - 10,000 (UPI) - 15,000 (SIP) = 1,67,500
    assert bal_by_name["HDFC Savings"]["balance_paise"] == 16750000
    # UPI: 5,000 + 10,000 - 1,500 + 500 = 14,000
    assert bal_by_name["UPI Wallet"]["balance_paise"] == 1400000
    # CC outstanding liability: 0 + 4,000 purchase - 2,500 payment = 1,500 owed!
    assert bal_by_name["ICICI Amazon Card"]["balance_paise"] == 150000
    assert bal_by_name["ICICI Amazon Card"]["is_liability"] is True
    # Liquid savings = HDFC + UPI (CC excluded from savings!)
    assert kpis["total_savings_paise"] == 18150000

    # Budget utilization (uses net household expense ₹5,000 / ₹20,000 = 25%)
    budget = data["budget"]
    assert budget["has_budget"] is True
    assert budget["spent_paise"] == 500000
    assert budget["utilization_pct"] == 25.0
    assert budget["status"] == "ok"

    # Expense breakdown (Petrol ₹4,000, Groceries ₹1,000 - ₹500 = ₹500, Food ₹500)
    breakdown = {c["name"]: c["amount_paise"] for c in data["expense_breakdown"]}
    assert breakdown == {"Petrol": 400000, "Groceries": 50000, "Food": 50000}

    # Investment summary
    inv = data["investment_summary"]
    assert inv["holdings_count"] == 1
    assert inv["total_invested_paise"] == 5000000
    assert inv["current_value_paise"] == 5750000
    assert inv["unrealized_gain_paise"] == 750000
    assert inv["unrealized_gain_pct"] == 15.0

    # Month view returns 6 bars and 31 daily points for Dec
    assert len(data["income_vs_expense"]) == 6
    assert len(data["spending_trend"]) == 31

    # Year view returns 12 bars and 12 monthly points
    year_res = client.get("/api/v1/dashboard?scope=year&year=2026").json()
    assert year_res["period"]["scope"] == "year"
    assert len(year_res["income_vs_expense"]) == 12
    assert len(year_res["spending_trend"]) == 12


def test_today_expense_uses_ist_timezone(client: TestClient, db_session: Session):
    uid = _authenticate(client)
    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d")

    acc = Account(user_id=uid, name="Cash", account_type="cash", opening_balance_date="2026-01-01")
    db_session.add(acc)
    db_session.flush()
    db_session.add(
        Transaction(
            user_id=uid,
            transaction_type="expense",
            amount_paise=30000,
            tx_date=today_ist,
            occurred_at=datetime.now(ZoneInfo("UTC")).isoformat(),
            description="Milk",
            payment_method="cash",
            account_id=acc.id,
        )
    )
    db_session.commit()

    data = client.get("/api/v1/dashboard").json()
    assert data["kpis"]["today_expense_paise"] == 30000
