"""Tests for SQLite schema constraints, DecimalText, WAL mode, and idempotent seeding."""

from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.base import Base
from app.database.seed import seed_defaults
from app.database.session import create_db_engine
from app.models import (
    Account,
    AppSettings,
    Budget,
    Category,
    CategoryAlias,
    Investment,
    RecurringTransaction,
    Transaction,
    User,
)


EXPECTED_TABLES = {
    "users",
    "user_sessions",
    "app_settings",
    "categories",
    "category_aliases",
    "accounts",
    "credit_cards",
    "transactions",
    "transaction_splits",
    "budgets",
    "investments",
    "investment_transactions",
    "recurring_transactions",
    "assets",
    "liabilities",
    "net_worth_snapshots",
    "backup_history",
}


def test_all_tables_created(db_session: Session):
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)


def test_file_sqlite_uses_wal_and_foreign_keys(tmp_path: Path):
    db_file = tmp_path / "test_wal.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        with engine.connect() as conn:
            journal_mode = conn.execute(text("PRAGMA journal_mode;")).scalar_one()
            fk_enabled = conn.execute(text("PRAGMA foreign_keys;")).scalar_one()
            assert str(journal_mode).lower() == "wal"
            assert fk_enabled == 1
    finally:
        engine.dispose()


def test_seed_defaults_is_idempotent(db_session: Session):
    first = seed_defaults(db_session)
    assert first["created_categories"] == 31
    assert first["created_aliases"] > 0

    second = seed_defaults(db_session)
    assert second["created_categories"] == 0
    assert second["created_aliases"] == 0

    assert db_session.execute(select(AppSettings)).scalar_one_or_none() is not None
    expense_count = len(
        db_session.execute(select(Category).where(Category.group_type == "expense")).scalars().all()
    )
    income_count = len(
        db_session.execute(select(Category).where(Category.group_type == "income")).scalars().all()
    )
    investment_count = len(
        db_session.execute(
            select(Category).where(Category.group_type == "investment")
        ).scalars().all()
    )
    assert (expense_count, income_count, investment_count) == (16, 7, 8)
    assert (
        db_session.execute(
            select(CategoryAlias).where(CategoryAlias.normalized_alias == "milk")
        ).scalar_one_or_none()
        is not None
    )


def test_duplicate_category_rejected_within_same_group(db_session: Session):
    u = User(username="cattest", password_hash="hash")
    db_session.add(u)
    db_session.commit()
    seed_defaults(db_session, user_id=u.id)
    dup = Category(
        user_id=u.id,
        group_type="expense",
        name="groceries",
        normalized_name="groceries",
        slug="expense-groceries-dup",
    )
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Same name in different group ("Other" exists in all 3; test custom across groups)
    db_session.add(
        Category(
            user_id=u.id,
            group_type="expense",
            name="Education Fund",
            normalized_name="education fund",
            slug="expense-education-fund",
        )
    )
    db_session.add(
        Category(
            user_id=u.id,
            group_type="investment",
            name="Education Fund",
            normalized_name="education fund",
            slug="investment-education-fund",
        )
    )
    db_session.commit()


def test_transfer_requires_distinct_target_account(db_session: Session):
    acc = Account(name="HDFC Savings", account_type="savings", opening_balance_date="2026-01-01")
    db_session.add(acc)
    db_session.flush()

    bad_transfer = Transaction(
        transaction_type="transfer",
        transfer_subtype="account_transfer",
        amount_paise=50000,
        tx_date="2026-12-01",
        occurred_at="2026-12-01T10:00:00+00:00",
        description="Self transfer",
        payment_method="net_banking",
        account_id=acc.id,
        to_account_id=acc.id,
    )
    db_session.add(bad_transfer)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_recurring_duplicate_occurrence_prevented(db_session: Session):
    acc = Account(name="ICICI Bank", account_type="savings", opening_balance_date="2026-01-01")
    db_session.add(acc)
    db_session.flush()

    rule = RecurringTransaction(
        title="House Rent",
        transaction_type="expense",
        amount_paise=2500000,
        account_id=acc.id,
        frequency="monthly",
        start_date="2026-01-05",
        next_due_date="2026-12-05",
    )
    db_session.add(rule)
    db_session.flush()

    tx1 = Transaction(
        transaction_type="expense",
        amount_paise=2500000,
        tx_date="2026-12-05",
        occurred_at="2026-12-05T08:00:00+00:00",
        description="House Rent",
        payment_method="net_banking",
        account_id=acc.id,
        recurring_id=rule.id,
        recurring_occurrence_date="2026-12-05",
    )
    tx2 = Transaction(
        transaction_type="expense",
        amount_paise=2500000,
        tx_date="2026-12-05",
        occurred_at="2026-12-05T09:00:00+00:00",
        description="House Rent duplicate",
        payment_method="net_banking",
        account_id=acc.id,
        recurring_id=rule.id,
        recurring_occurrence_date="2026-12-05",
    )
    db_session.add(tx1)
    db_session.commit()

    db_session.add(tx2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_overall_monthly_budget_unique_per_month(db_session: Session):
    u = User(username="budgettest", password_hash="hash")
    db_session.add(u)
    db_session.commit()
    db_session.add(Budget(user_id=u.id, year=2026, month=12, category_id=None, limit_paise=5000000))
    db_session.commit()

    db_session.add(Budget(user_id=u.id, year=2026, month=12, category_id=None, limit_paise=6000000))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_investment_decimal_units_precision(db_session: Session):
    seed_defaults(db_session)
    sip_cat = db_session.execute(
        select(Category).where(Category.group_type == "investment", Category.name == "SIP")
    ).scalar_one()

    inv = Investment(
        name="Nifty 50 Index Fund",
        category_id=sip_cat.id,
        institution="Kuvera",
        units=Decimal("123.456789"),
        invested_paise=2500000,
        current_value_paise=2850000,
    )
    db_session.add(inv)
    db_session.commit()
    db_session.expire_all()

    loaded = db_session.get(Investment, inv.id)
    assert loaded is not None
    assert loaded.units == Decimal("123.456789")
    assert isinstance(loaded.units, Decimal)
