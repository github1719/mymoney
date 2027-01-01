"""Investments portfolio service (strictly offline manual valuations, isolated from expenses)."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.money import normalize_decimal, to_paise
from app.database.types import utc_now_iso
from app.models.account import Account
from app.models.category import Category
from app.models.investment import Investment, InvestmentTransaction
from app.models.transaction import Transaction
from app.schemas.investment import (
    AllocationSlice,
    InvestmentCreate,
    InvestmentOut,
    InvestmentPortfolioSummary,
    InvestmentTxCreate,
    InvestmentTxOut,
    InvestmentUpdate,
    ValuationUpdate,
)


def _serialize_inv(inv: Investment, cat: Category | None) -> InvestmentOut:
    eff = inv.current_value_paise if inv.current_value_paise is not None else inv.invested_paise
    gain: int | None = None
    gain_pct: float | None = None
    if inv.current_value_paise is not None:
        gain = inv.current_value_paise - inv.invested_paise
        gain_pct = round((gain / inv.invested_paise) * 100.0, 1) if inv.invested_paise > 0 else 0.0
    return InvestmentOut(
        id=inv.id,
        name=inv.name,
        category_id=inv.category_id,
        category_name=cat.name if cat else "Investment",
        category_color=cat.color if cat else "#6366f1",
        institution=inv.institution,
        account_ref=inv.account_ref,
        units=str(inv.units) if inv.units is not None else None,
        invested_paise=inv.invested_paise,
        current_value_paise=inv.current_value_paise,
        effective_value_paise=eff,
        unrealized_gain_paise=gain,
        unrealized_gain_pct=gain_pct,
        last_valued_at=inv.last_valued_at,
        is_archived=inv.is_archived,
        notes=inv.notes,
    )


def _serialize_tx(row: InvestmentTransaction) -> InvestmentTxOut:
    return InvestmentTxOut(
        id=row.id,
        investment_id=row.investment_id,
        linked_transaction_id=row.linked_transaction_id,
        funding_account_id=row.funding_account_id,
        tx_type=row.tx_type,  # type: ignore[arg-type]
        amount_paise=row.amount_paise,
        units=str(row.units) if row.units is not None else None,
        nav_or_price=str(row.nav_or_price) if row.nav_or_price is not None else None,
        tx_date=row.tx_date,
        notes=row.notes,
        created_at=row.created_at,
    )


def _get_owned_investment(db: Session, user_id: str, inv_id: str) -> Investment:
    inv = db.get(Investment, inv_id)
    if inv is None or inv.user_id != user_id:
        raise AppError("not_found", "Investment not found.", status.HTTP_404_NOT_FOUND)
    return inv


def list_investments(db: Session, *, user_id: str, include_archived: bool = False) -> list[InvestmentOut]:
    stmt = select(Investment).where(Investment.user_id == user_id).order_by(Investment.name.asc())
    if not include_archived:
        stmt = stmt.where(Investment.is_archived.is_(False))
    rows = list(db.execute(stmt).scalars().all())
    cats = {
        c.id: c
        for c in db.execute(select(Category).where(Category.user_id == user_id)).scalars().all()
    }
    return [_serialize_inv(r, cats.get(r.category_id)) for r in rows]


def create_investment(db: Session, user_id: str, payload: InvestmentCreate) -> InvestmentOut:
    cat = db.get(Category, payload.category_id)
    if cat is None or cat.user_id != user_id or cat.group_type != "investment":
        raise AppError("invalid_category", "Select a valid investment category.", status.HTTP_400_BAD_REQUEST)

    invested_paise = max(0, to_paise(payload.invested_amount)) if payload.invested_amount else 0
    current_paise = to_paise(payload.current_value) if payload.current_value not in (None, "") else None
    units = normalize_decimal(payload.units) if payload.units not in (None, "") else None

    now_iso = utc_now_iso()
    inv = Investment(
        user_id=user_id,
        name=payload.name.strip(),
        category_id=cat.id,
        institution=payload.institution.strip() if payload.institution else None,
        account_ref=payload.account_ref.strip() if payload.account_ref else None,
        units=units,
        invested_paise=invested_paise,
        current_value_paise=current_paise,
        last_valued_at=now_iso if current_paise is not None else None,
        notes=payload.notes,
    )
    db.add(inv)
    db.flush()

    if invested_paise > 0 and payload.investment_date:
        linked_tx_id = None
        if payload.funding_account_id:
            acc = db.get(Account, payload.funding_account_id)
            if acc is None or acc.user_id != user_id:
                raise AppError("not_found", "Funding account not found.", status.HTTP_404_NOT_FOUND)
            ledger = Transaction(
                user_id=user_id,
                transaction_type="investment",
                amount_paise=invested_paise,
                tx_date=payload.investment_date,
                occurred_at=now_iso,
                description=f"Investment: {inv.name}",
                payment_method="net_banking",
                account_id=acc.id,
                category_id=cat.id,
                notes=payload.notes,
                status="posted",
            )
            db.add(ledger)
            db.flush()
            linked_tx_id = ledger.id
        db.add(
            InvestmentTransaction(
                investment_id=inv.id,
                linked_transaction_id=linked_tx_id,
                funding_account_id=payload.funding_account_id,
                tx_type="buy",
                amount_paise=invested_paise,
                units=units,
                tx_date=payload.investment_date,
                notes="Initial holding entry",
            )
        )

    db.commit()
    db.refresh(inv)
    return _serialize_inv(inv, cat)


def update_investment(db: Session, user_id: str, inv_id: str, payload: InvestmentUpdate) -> InvestmentOut:
    inv = _get_owned_investment(db, user_id, inv_id)
    if payload.name is not None:
        inv.name = payload.name.strip()
    if payload.category_id is not None:
        cat = db.get(Category, payload.category_id)
        if cat is None or cat.user_id != user_id or cat.group_type != "investment":
            raise AppError("invalid_category", "Select a valid investment category.", status.HTTP_400_BAD_REQUEST)
        inv.category_id = cat.id
    if payload.institution is not None:
        inv.institution = payload.institution.strip() or None
    if payload.account_ref is not None:
        inv.account_ref = payload.account_ref.strip() or None
    if payload.units is not None:
        inv.units = normalize_decimal(payload.units) if payload.units != "" else None
    if payload.notes is not None:
        inv.notes = payload.notes
    db.commit()
    db.refresh(inv)
    return _serialize_inv(inv, db.get(Category, inv.category_id))


def update_valuation(db: Session, user_id: str, inv_id: str, payload: ValuationUpdate) -> InvestmentOut:
    inv = _get_owned_investment(db, user_id, inv_id)
    val_paise = to_paise(payload.current_value)
    if val_paise < 0:
        raise AppError("invalid_amount", "Valuation cannot be negative.", status.HTTP_400_BAD_REQUEST)
    inv.current_value_paise = val_paise
    if payload.units not in (None, ""):
        inv.units = normalize_decimal(payload.units)
    inv.last_valued_at = payload.valuation_date or utc_now_iso()
    db.add(
        InvestmentTransaction(
            investment_id=inv.id,
            tx_type="valuation_adjustment",
            amount_paise=val_paise,
            units=inv.units,
            tx_date=(payload.valuation_date[:10] if payload.valuation_date else utc_now_iso()[:10]),
            notes=payload.notes or "Manual valuation update",
        )
    )
    db.commit()
    db.refresh(inv)
    return _serialize_inv(inv, db.get(Category, inv.category_id))


def set_archived(db: Session, user_id: str, inv_id: str, archived: bool) -> InvestmentOut:
    inv = _get_owned_investment(db, user_id, inv_id)
    inv.is_archived = archived
    db.commit()
    db.refresh(inv)
    return _serialize_inv(inv, db.get(Category, inv.category_id))


def record_investment_tx(db: Session, user_id: str, inv_id: str, payload: InvestmentTxCreate) -> InvestmentTxOut:
    inv = _get_owned_investment(db, user_id, inv_id)
    if payload.idempotency_key:
        existing = db.execute(
            select(InvestmentTransaction).where(
                InvestmentTransaction.idempotency_key == payload.idempotency_key
            )
        ).scalar_one_or_none()
        if existing is not None:
            return _serialize_tx(existing)

    amount_paise = to_paise(payload.amount)
    if amount_paise < 0 or (payload.tx_type != "valuation_adjustment" and amount_paise == 0):
        raise AppError("invalid_amount", "Amount must be greater than zero.", status.HTTP_400_BAD_REQUEST)
    units_dec = normalize_decimal(payload.units) if payload.units not in (None, "") else None
    nav_dec = normalize_decimal(payload.nav_or_price) if payload.nav_or_price not in (None, "") else None

    linked_tx_id: str | None = None
    if payload.record_account_cashflow and payload.funding_account_id and payload.tx_type in {"buy", "sip", "sell", "dividend"}:
        acc = db.get(Account, payload.funding_account_id)
        if acc is None or acc.user_id != user_id:
            raise AppError("not_found", "Funding account not found.", status.HTTP_404_NOT_FOUND)
        if payload.tx_type in {"buy", "sip"}:
            ledger_type = "investment"
            ledger_desc = f"{payload.tx_type.upper()}: {inv.name}"
        else:
            ledger_type = "income"
            ledger_desc = f"{payload.tx_type.title()}: {inv.name}"
        ledger = Transaction(
            user_id=user_id,
            transaction_type=ledger_type,
            amount_paise=amount_paise,
            tx_date=payload.tx_date,
            occurred_at=utc_now_iso(),
            description=ledger_desc,
            payment_method="auto_debit" if payload.tx_type == "sip" else "net_banking",
            account_id=acc.id,
            category_id=inv.category_id,
            notes=payload.notes,
            status="posted",
        )
        db.add(ledger)
        db.flush()
        linked_tx_id = ledger.id

    row = InvestmentTransaction(
        investment_id=inv.id,
        linked_transaction_id=linked_tx_id,
        funding_account_id=payload.funding_account_id,
        tx_type=payload.tx_type,
        amount_paise=amount_paise,
        units=units_dec,
        nav_or_price=nav_dec,
        tx_date=payload.tx_date,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
    )
    db.add(row)

    if payload.tx_type in {"buy", "sip"}:
        inv.invested_paise += amount_paise
        if units_dec is not None:
            inv.units = (inv.units or Decimal("0")) + units_dec
    elif payload.tx_type == "sell":
        inv.invested_paise = max(0, inv.invested_paise - amount_paise)
        if units_dec is not None:
            inv.units = max(Decimal("0"), (inv.units or Decimal("0")) - units_dec)
    elif payload.tx_type == "valuation_adjustment":
        inv.current_value_paise = amount_paise
        inv.last_valued_at = payload.tx_date

    db.commit()
    db.refresh(row)
    return _serialize_tx(row)


def list_investment_transactions(db: Session, user_id: str, inv_id: str) -> list[InvestmentTxOut]:
    _get_owned_investment(db, user_id, inv_id)
    rows = (
        db.execute(
            select(InvestmentTransaction)
            .where(InvestmentTransaction.investment_id == inv_id)
            .order_by(InvestmentTransaction.tx_date.desc(), InvestmentTransaction.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [_serialize_tx(r) for r in rows]


def delete_investment_tx(db: Session, user_id: str, tx_id: str) -> None:
    row = db.get(InvestmentTransaction, tx_id)
    if row is None:
        raise AppError("not_found", "Investment transaction not found.", status.HTTP_404_NOT_FOUND)
    inv = _get_owned_investment(db, user_id, row.investment_id)
    if inv is not None:
        if row.tx_type in {"buy", "sip"}:
            inv.invested_paise = max(0, inv.invested_paise - row.amount_paise)
            if row.units is not None and inv.units is not None:
                inv.units = max(Decimal("0"), inv.units - row.units)
        elif row.tx_type == "sell":
            inv.invested_paise += row.amount_paise
            if row.units is not None:
                inv.units = (inv.units or Decimal("0")) + row.units
    if row.linked_transaction_id:
        linked = db.get(Transaction, row.linked_transaction_id)
        if linked is not None:
            db.delete(linked)
    db.delete(row)
    db.commit()


def portfolio_summary(db: Session, user_id: str) -> InvestmentPortfolioSummary:
    holdings = list(
        db.execute(
            select(Investment).where(Investment.user_id == user_id, Investment.is_archived.is_(False))
        )
        .scalars()
        .all()
    )
    cats = {
        c.id: c
        for c in db.execute(select(Category).where(Category.user_id == user_id)).scalars().all()
    }
    total_inv = sum(h.invested_paise for h in holdings)
    has_val = any(h.current_value_paise is not None for h in holdings)
    eff_total = sum(
        (h.current_value_paise if h.current_value_paise is not None else h.invested_paise)
        for h in holdings
    )
    gain = (eff_total - total_inv) if has_val else None
    gain_pct = (
        round((gain / total_inv) * 100.0, 1)
        if (gain is not None and total_inv > 0)
        else (0.0 if gain is not None else None)
    )

    by_cat_inv: dict[str, int] = defaultdict(int)
    by_cat_val: dict[str, int] = defaultdict(int)
    for h in holdings:
        by_cat_inv[h.category_id] += h.invested_paise
        by_cat_val[h.category_id] += (
            h.current_value_paise if h.current_value_paise is not None else h.invested_paise
        )

    denom = eff_total if eff_total > 0 else total_inv
    allocation: list[AllocationSlice] = []
    for cid, val in sorted(by_cat_val.items(), key=lambda kv: kv[1], reverse=True):
        c = cats.get(cid)
        allocation.append(
            AllocationSlice(
                category_id=cid,
                category_name=c.name if c else "Other",
                color=c.color if c else "#64748b",
                invested_paise=by_cat_inv[cid],
                value_paise=val,
                percentage=round((val / denom) * 100.0, 1) if denom > 0 else 0.0,
            )
        )

    return InvestmentPortfolioSummary(
        holdings_count=len(holdings),
        total_invested_paise=total_inv,
        current_value_paise=eff_total,
        has_manual_valuation=has_val,
        unrealized_gain_paise=gain,
        unrealized_gain_pct=gain_pct,
        allocation=allocation,
    )
