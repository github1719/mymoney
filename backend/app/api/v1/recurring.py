"""Recurring transactions & financial calendar API (duplicate-safe posting)."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.exceptions import AppError
from app.core.money import to_paise
from app.database.session import get_db
from app.database.types import utc_now_iso
from app.models.account import Account
from app.models.category import Category
from app.models.recurring import RecurringTransaction
from app.models.transaction import Transaction
from app.services import transaction_service


Frequency = Literal["daily", "weekly", "monthly", "yearly"]
RecurringTxType = Literal["expense", "income", "transfer", "investment"]


class RecurringCreate(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    transaction_type: RecurringTxType
    amount: str
    category_id: str | None = None
    account_id: str
    to_account_id: str | None = None
    payment_method: Literal["cash", "upi", "debit_card", "credit_card", "net_banking", "auto_debit", "other"] = "auto_debit"
    frequency: Frequency
    interval: int = Field(default=1, ge=1, le=36)
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    notes: str | None = Field(default=None, max_length=500)


class RecurringUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=140)
    amount: str | None = None
    category_id: str | None = None
    account_id: str | None = None
    is_active: bool | None = None
    end_date: str | None = None
    notes: str | None = None


def advance_date(d: date, frequency: str, interval: int = 1, anchor_day: int | None = None) -> date:
    if frequency == "daily":
        return d + timedelta(days=interval)
    if frequency == "weekly":
        return d + timedelta(weeks=interval)
    if frequency == "monthly":
        total = d.year * 12 + (d.month - 1) + interval
        y, m = total // 12, (total % 12) + 1
        target_day = anchor_day or d.day
        max_day = calendar.monthrange(y, m)[1]
        return date(y, m, min(target_day, max_day))
    # yearly
    y = d.year + interval
    max_day = calendar.monthrange(y, d.month)[1]
    return date(y, d.month, min(anchor_day or d.day, max_day))


def _serialize(r: RecurringTransaction, accounts: dict[str, Account], cats: dict[str, Category]) -> dict:
    return {
        "id": r.id,
        "title": r.title,
        "transaction_type": r.transaction_type,
        "amount_paise": r.amount_paise,
        "category_id": r.category_id,
        "category_name": cats[r.category_id].name if (r.category_id and r.category_id in cats) else None,
        "category_color": cats[r.category_id].color if (r.category_id and r.category_id in cats) else None,
        "account_id": r.account_id,
        "account_name": accounts[r.account_id].name if r.account_id in accounts else "Unknown",
        "to_account_id": r.to_account_id,
        "payment_method": r.payment_method,
        "frequency": r.frequency,
        "interval": r.interval,
        "start_date": r.start_date,
        "end_date": r.end_date,
        "next_due_date": r.next_due_date,
        "last_posted_date": r.last_posted_date,
        "is_active": r.is_active,
        "notes": r.notes,
    }


router = APIRouter(tags=["recurring"])


@router.get("/recurring")
def list_recurring(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.execute(
        select(RecurringTransaction)
        .where(RecurringTransaction.user_id == auth.user.id)
        .order_by(RecurringTransaction.is_active.desc(), RecurringTransaction.next_due_date.asc())
    ).scalars().all()
    accounts = {a.id: a for a in db.execute(select(Account).where(Account.user_id == auth.user.id)).scalars().all()}
    cats = {c.id: c for c in db.execute(select(Category).where(Category.user_id == auth.user.id)).scalars().all()}
    return [_serialize(r, accounts, cats) for r in rows]


@router.post("/recurring", status_code=status.HTTP_201_CREATED)
def create_recurring(
    payload: RecurringCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    amount_paise = to_paise(payload.amount)
    if amount_paise <= 0:
        raise AppError("invalid_amount", "Amount must be greater than zero.", status.HTTP_400_BAD_REQUEST)
    acc = db.get(Account, payload.account_id)
    if acc is None or acc.user_id != auth.user.id:
        raise AppError("not_found", "Account not found.", status.HTTP_404_NOT_FOUND)
    if payload.transaction_type == "transfer" and (not payload.to_account_id or payload.to_account_id == payload.account_id):
        raise AppError("invalid_transfer", "Transfers require a distinct target account.", status.HTTP_400_BAD_REQUEST)

    start_dt = date.fromisoformat(payload.start_date)
    rule = RecurringTransaction(
        user_id=auth.user.id,
        title=payload.title.strip(),
        transaction_type=payload.transaction_type,
        amount_paise=amount_paise,
        category_id=payload.category_id,
        account_id=payload.account_id,
        to_account_id=payload.to_account_id if payload.transaction_type == "transfer" else None,
        payment_method=payload.payment_method,
        frequency=payload.frequency,
        interval=payload.interval,
        day_of_month=start_dt.day if payload.frequency in {"monthly", "yearly"} else None,
        start_date=payload.start_date,
        end_date=payload.end_date,
        next_due_date=payload.start_date,
        is_active=True,
        auto_post=False,
        notes=payload.notes,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    accounts = {a.id: a for a in db.execute(select(Account).where(Account.user_id == auth.user.id)).scalars().all()}
    cats = {c.id: c for c in db.execute(select(Category).where(Category.user_id == auth.user.id)).scalars().all()}
    return _serialize(rule, accounts, cats)


@router.put("/recurring/{rule_id}")
def update_recurring(
    rule_id: str,
    payload: RecurringUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    rule = db.get(RecurringTransaction, rule_id)
    if rule is None or rule.user_id != auth.user.id:
        raise AppError("not_found", "Recurring rule not found.", status.HTTP_404_NOT_FOUND)
    if payload.title is not None:
        rule.title = payload.title.strip()
    if payload.amount is not None:
        amt = to_paise(payload.amount)
        if amt <= 0:
            raise AppError("invalid_amount", "Amount must be greater than zero.", status.HTTP_400_BAD_REQUEST)
        rule.amount_paise = amt
    if payload.category_id is not None:
        rule.category_id = payload.category_id or None
    if payload.account_id is not None:
        rule.account_id = payload.account_id
    if payload.is_active is not None:
        rule.is_active = payload.is_active
    if payload.end_date is not None:
        rule.end_date = payload.end_date or None
    if payload.notes is not None:
        rule.notes = payload.notes
    db.commit()
    accounts = {a.id: a for a in db.execute(select(Account).where(Account.user_id == auth.user.id)).scalars().all()}
    cats = {c.id: c for c in db.execute(select(Category).where(Category.user_id == auth.user.id)).scalars().all()}
    return _serialize(rule, accounts, cats)


@router.delete("/recurring/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recurring(
    rule_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    rule = db.get(RecurringTransaction, rule_id)
    if rule is None or rule.user_id != auth.user.id:
        raise AppError("not_found", "Recurring rule not found.", status.HTTP_404_NOT_FOUND)
    db.delete(rule)
    db.commit()


@router.post("/recurring/{rule_id}/post")
def post_recurring_occurrence(
    rule_id: str,
    occurrence_date: str | None = None,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    """Convert a scheduled recurring occurrence into a posted transaction (duplicate-safe!)."""
    rule = db.get(RecurringTransaction, rule_id)
    if rule is None or rule.user_id != auth.user.id:
        raise AppError("not_found", "Recurring rule not found.", status.HTTP_404_NOT_FOUND)
    occ_str = occurrence_date or rule.next_due_date

    existing = db.execute(
        select(Transaction).where(
            Transaction.recurring_id == rule.id,
            Transaction.recurring_occurrence_date == occ_str,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            "duplicate_occurrence",
            f"Occurrence for {occ_str} has already been posted.",
            status.HTTP_409_CONFLICT,
        )

    dst_acc = db.get(Account, rule.to_account_id) if rule.to_account_id else None
    subtype = None
    if rule.transaction_type == "transfer" and dst_acc is not None:
        subtype = "cc_payment" if dst_acc.account_type == "credit_card" else "account_transfer"

    tx = Transaction(
        user_id=auth.user.id,
        transaction_type=rule.transaction_type,
        transfer_subtype=subtype,
        amount_paise=rule.amount_paise,
        tx_date=occ_str,
        occurred_at=utc_now_iso(),
        description=rule.title,
        notes=rule.notes,
        payment_method=rule.payment_method,
        account_id=rule.account_id,
        to_account_id=rule.to_account_id,
        category_id=rule.category_id if rule.transaction_type != "transfer" else None,
        recurring_id=rule.id,
        recurring_occurrence_date=occ_str,
        status="posted",
    )
    db.add(tx)
    rule.last_posted_date = occ_str
    next_dt = advance_date(date.fromisoformat(occ_str), rule.frequency, rule.interval, rule.day_of_month)
    if rule.end_date and next_dt.isoformat() > rule.end_date:
        rule.is_active = False
    else:
        rule.next_due_date = next_dt.isoformat()
    db.commit()
    db.refresh(tx)
    return {
        "transaction": transaction_service.serialize_transactions(db, [tx])[0].model_dump(),
        "next_due_date": rule.next_due_date,
        "is_active": rule.is_active,
    }


@router.post("/recurring/{rule_id}/skip")
def skip_recurring_occurrence(
    rule_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    rule = db.get(RecurringTransaction, rule_id)
    if rule is None or rule.user_id != auth.user.id:
        raise AppError("not_found", "Recurring rule not found.", status.HTTP_404_NOT_FOUND)
    next_dt = advance_date(
        date.fromisoformat(rule.next_due_date), rule.frequency, rule.interval, rule.day_of_month
    )
    if rule.end_date and next_dt.isoformat() > rule.end_date:
        rule.is_active = False
    else:
        rule.next_due_date = next_dt.isoformat()
    db.commit()
    return {"id": rule.id, "next_due_date": rule.next_due_date, "is_active": rule.is_active}


@router.get("/calendar")
def get_financial_calendar(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    """Financial calendar grouped by date showing completed vs scheduled entries."""
    last_day = calendar.monthrange(year, month)[1]
    start_str = f"{year:04d}-{month:02d}-01"
    end_str = f"{year:04d}-{month:02d}-{last_day:02d}"
    start_dt = date.fromisoformat(start_str)
    end_dt = date.fromisoformat(end_str)

    txs = list(
        db.execute(
            select(Transaction)
            .where(
                Transaction.user_id == auth.user.id,
                Transaction.status == "posted",
                Transaction.tx_date >= start_str,
                Transaction.tx_date <= end_str,
            )
            .order_by(Transaction.tx_date.asc(), Transaction.occurred_at.asc())
        )
        .scalars()
        .all()
    )
    serialized = transaction_service.serialize_transactions(db, txs)
    posted_keys = {
        (t.recurring_id, t.recurring_occurrence_date)
        for t in txs
        if t.recurring_id and t.recurring_occurrence_date
    }

    days: dict[str, dict] = defaultdict(lambda: {"date": "", "posted": [], "scheduled": []})
    for s in serialized:
        days[s.tx_date]["date"] = s.tx_date
        days[s.tx_date]["posted"].append(s.model_dump())

    # Project scheduled recurring occurrences in this month (skip already-posted ones!)
    rules = list(
        db.execute(
            select(RecurringTransaction).where(
                RecurringTransaction.user_id == auth.user.id,
                RecurringTransaction.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )
    for r in rules:
        cursor = date.fromisoformat(r.next_due_date)
        rule_end = date.fromisoformat(r.end_date) if r.end_date else None
        safety = 0
        while cursor <= end_dt and safety < 40:
            safety += 1
            if rule_end and cursor > rule_end:
                break
            d_str = cursor.isoformat()
            if cursor >= start_dt and (r.id, d_str) not in posted_keys:
                days[d_str]["date"] = d_str
                days[d_str]["scheduled"].append(
                    {
                        "recurring_id": r.id,
                        "title": r.title,
                        "transaction_type": r.transaction_type,
                        "amount_paise": r.amount_paise,
                        "occurrence_date": d_str,
                        "frequency": r.frequency,
                    }
                )
            cursor = advance_date(cursor, r.frequency, r.interval, r.day_of_month)

    ordered = [days[k] for k in sorted(days.keys())]
    return {"year": year, "month": month, "days": ordered}
