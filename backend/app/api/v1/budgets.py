"""Budget management service & schemas (household expenses ONLY)."""

from __future__ import annotations

import calendar
from collections import defaultdict

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.exceptions import AppError
from app.core.money import to_paise
from app.database.session import get_db
from app.models.budget import Budget
from app.models.category import Category
from app.models.transaction import Transaction, TransactionSplit


class BudgetUpsert(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    limit_amount: str
    alert_threshold_pct: int = Field(default=80, ge=1, le=100)
    notes: str | None = Field(default=None, max_length=300)


class BudgetItemOut(BaseModel):
    id: str
    year: int
    month: int
    category_id: str | None
    category_name: str
    category_color: str
    limit_paise: int
    spent_paise: int
    remaining_paise: int
    utilization_pct: float
    alert_threshold_pct: int
    status: str  # ok | warning | exceeded
    notes: str | None


class BudgetsMonthResponse(BaseModel):
    year: int
    month: int
    overall: BudgetItemOut | None
    total_household_spent_paise: int
    categories: list[BudgetItemOut]


class BudgetHistoryPoint(BaseModel):
    year: int
    month: int
    label: str
    limit_paise: int
    spent_paise: int
    utilization_pct: float


def _month_expense_map(db: Session, user_id: str, year: int, month: int) -> tuple[int, dict[str, int]]:
    last_day = calendar.monthrange(year, month)[1]
    start = f"{year:04d}-{month:02d}-01"
    end = f"{year:04d}-{month:02d}-{last_day:02d}"
    txs = list(
        db.execute(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.tx_date >= start,
                Transaction.tx_date <= end,
                Transaction.transaction_type.in_(["expense", "refund", "reimbursement"]),
            )
        )
        .scalars()
        .all()
    )
    split_ids = [t.id for t in txs if t.is_split]
    splits_map: dict[str, list[TransactionSplit]] = defaultdict(list)
    if split_ids:
        for sp in db.execute(
            select(TransactionSplit).where(TransactionSplit.transaction_id.in_(split_ids))
        ).scalars().all():
            splits_map[sp.transaction_id].append(sp)

    total = 0
    by_cat: dict[str, int] = defaultdict(int)
    for tx in txs:
        sign = 1 if tx.transaction_type == "expense" else -1
        total += sign * tx.amount_paise
        if tx.is_split and splits_map.get(tx.id):
            for sp in splits_map[tx.id]:
                by_cat[sp.category_id] += sign * sp.amount_paise
        elif tx.category_id:
            by_cat[tx.category_id] += sign * tx.amount_paise
    return max(0, total), {k: max(0, v) for k, v in by_cat.items()}


def _build_item(b: Budget, spent: int, cat: Category | None) -> BudgetItemOut:
    pct = round((spent / b.limit_paise) * 100.0, 1) if b.limit_paise > 0 else 0.0
    st = "exceeded" if pct >= 100 else ("warning" if pct >= b.alert_threshold_pct else "ok")
    return BudgetItemOut(
        id=b.id,
        year=b.year,
        month=b.month,
        category_id=b.category_id,
        category_name=cat.name if cat else "Overall Monthly Budget",
        category_color=cat.color if cat else "#10b981",
        limit_paise=b.limit_paise,
        spent_paise=spent,
        remaining_paise=b.limit_paise - spent,
        utilization_pct=pct,
        alert_threshold_pct=b.alert_threshold_pct,
        status=st,
        notes=b.notes,
    )


router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.get("", response_model=BudgetsMonthResponse)
def get_budgets(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BudgetsMonthResponse:
    total_spent, by_cat = _month_expense_map(db, auth.user.id, year, month)
    rows = list(
        db.execute(
            select(Budget).where(Budget.user_id == auth.user.id, Budget.year == year, Budget.month == month)
        )
        .scalars()
        .all()
    )
    cats = {
        c.id: c
        for c in db.execute(select(Category).where(Category.user_id == auth.user.id)).scalars().all()
    }
    overall_item = None
    cat_items: list[BudgetItemOut] = []
    for b in rows:
        if b.category_id is None:
            overall_item = _build_item(b, total_spent, None)
        else:
            cat_items.append(_build_item(b, by_cat.get(b.category_id, 0), cats.get(b.category_id)))
    cat_items.sort(key=lambda x: x.utilization_pct, reverse=True)
    return BudgetsMonthResponse(
        year=year,
        month=month,
        overall=overall_item,
        total_household_spent_paise=total_spent,
        categories=cat_items,
    )


@router.put("/overall", response_model=BudgetItemOut)
def upsert_overall_budget(
    payload: BudgetUpsert,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> BudgetItemOut:
    limit_paise = to_paise(payload.limit_amount)
    if limit_paise <= 0:
        raise AppError("invalid_amount", "Budget limit must be greater than zero.", status.HTTP_400_BAD_REQUEST)
    row = db.execute(
        select(Budget).where(
            Budget.user_id == auth.user.id,
            Budget.year == payload.year,
            Budget.month == payload.month,
            Budget.category_id.is_(None),
        )
    ).scalar_one_or_none()
    if row is None:
        row = Budget(
            user_id=auth.user.id,
            year=payload.year,
            month=payload.month,
            category_id=None,
            limit_paise=limit_paise,
            alert_threshold_pct=payload.alert_threshold_pct,
            notes=payload.notes,
        )
        db.add(row)
    else:
        row.limit_paise = limit_paise
        row.alert_threshold_pct = payload.alert_threshold_pct
        row.notes = payload.notes
    db.commit()
    db.refresh(row)
    total_spent, _ = _month_expense_map(db, auth.user.id, payload.year, payload.month)
    return _build_item(row, total_spent, None)


@router.put("/category/{category_id}", response_model=BudgetItemOut)
def upsert_category_budget(
    category_id: str,
    payload: BudgetUpsert,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> BudgetItemOut:
    cat = db.get(Category, category_id)
    if cat is None or cat.user_id != auth.user.id or cat.group_type != "expense":
        raise AppError("invalid_category", "Budgets apply to expense categories only.", status.HTTP_400_BAD_REQUEST)
    limit_paise = to_paise(payload.limit_amount)
    if limit_paise <= 0:
        raise AppError("invalid_amount", "Budget limit must be greater than zero.", status.HTTP_400_BAD_REQUEST)
    row = db.execute(
        select(Budget).where(
            Budget.user_id == auth.user.id,
            Budget.year == payload.year,
            Budget.month == payload.month,
            Budget.category_id == category_id,
        )
    ).scalar_one_or_none()
    if row is None:
        row = Budget(
            user_id=auth.user.id,
            year=payload.year,
            month=payload.month,
            category_id=category_id,
            limit_paise=limit_paise,
            alert_threshold_pct=payload.alert_threshold_pct,
            notes=payload.notes,
        )
        db.add(row)
    else:
        row.limit_paise = limit_paise
        row.alert_threshold_pct = payload.alert_threshold_pct
        row.notes = payload.notes
    db.commit()
    db.refresh(row)
    _, by_cat = _month_expense_map(db, auth.user.id, payload.year, payload.month)
    return _build_item(row, by_cat.get(category_id, 0), cat)


@router.delete("/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    budget_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    row = db.get(Budget, budget_id)
    if row is None or row.user_id != auth.user.id:
        raise AppError("not_found", "Budget not found.", status.HTTP_404_NOT_FOUND)
    db.delete(row)
    db.commit()


@router.get("/history", response_model=list[BudgetHistoryPoint])
def get_budget_history(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    months: int = Query(default=6, ge=1, le=24),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[BudgetHistoryPoint]:
    out: list[BudgetHistoryPoint] = []
    base = year * 12 + (month - 1)
    for offset in range(-(months - 1), 1):
        idx = base + offset
        y, m = idx // 12, (idx % 12) + 1
        row = db.execute(
            select(Budget).where(
                Budget.user_id == auth.user.id,
                Budget.year == y,
                Budget.month == m,
                Budget.category_id.is_(None),
            )
        ).scalar_one_or_none()
        spent, _ = _month_expense_map(db, auth.user.id, y, m)
        limit_p = row.limit_paise if row else 0
        pct = round((spent / limit_p) * 100.0, 1) if limit_p > 0 else 0.0
        out.append(
            BudgetHistoryPoint(
                year=y,
                month=m,
                label=f"{calendar.month_abbr[m]} '{str(y)[2:]}",
                limit_paise=limit_p,
                spent_paise=spent,
                utilization_pct=pct,
            )
        )
    return out
