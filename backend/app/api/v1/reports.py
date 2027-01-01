"""Reports and analytics endpoints (daily, weekly, monthly, yearly, comparisons, accounts)."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.database.session import get_db
from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction, TransactionSplit
from app.services.balance_service import compute_account_balances, compute_monthly_tx_deltas
from app.services.investment_service import portfolio_summary

router = APIRouter(prefix="/reports", tags=["reports"])


def _fetch_txs(db: Session, user_id: str, start_date: str, end_date: str) -> list[Transaction]:
    return list(
        db.execute(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.tx_date >= start_date,
                Transaction.tx_date <= end_date,
            )
        )
        .scalars()
        .all()
    )


@router.get("/overview")
def get_reports_overview(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    """Comprehensive period analytics payload powering all Reports tabs."""
    uid = auth.user.id
    last_day = calendar.monthrange(year, month)[1]
    m_start = f"{year:04d}-{month:02d}-01"
    m_end = f"{year:04d}-{month:02d}-{last_day:02d}"
    y_start = f"{year:04d}-01-01"
    y_end = f"{year:04d}-12-31"

    year_txs = _fetch_txs(db, uid, y_start, y_end)
    month_txs = [t for t in year_txs if m_start <= t.tx_date <= m_end]

    # Daily spending for selected month
    daily_map: dict[str, list[Transaction]] = defaultdict(list)
    for t in month_txs:
        daily_map[t.tx_date].append(t)
    daily_spending = [
        {
            "date": f"{year:04d}-{month:02d}-{d:02d}",
            "label": str(d),
            "expense_paise": compute_monthly_tx_deltas(
                daily_map.get(f"{year:04d}-{month:02d}-{d:02d}", [])
            )["expense_paise"],
        }
        for d in range(1, last_day + 1)
    ]

    # Weekly spending (last 8 weeks ending month_end)
    end_dt = date.fromisoformat(m_end)
    w_start_dt = end_dt - timedelta(days=55)
    week_txs = _fetch_txs(db, uid, w_start_dt.isoformat(), end_dt.isoformat())
    weekly_buckets: dict[int, list[Transaction]] = defaultdict(list)
    for t in week_txs:
        td = date.fromisoformat(t.tx_date)
        idx = (td - w_start_dt).days // 7
        weekly_buckets[idx].append(t)
    weekly_spending = []
    for i in range(8):
        ws = w_start_dt + timedelta(days=i * 7)
        weekly_spending.append(
            {
                "label": ws.strftime("%d %b"),
                "expense_paise": compute_monthly_tx_deltas(weekly_buckets.get(i, []))["expense_paise"],
                "income_paise": compute_monthly_tx_deltas(weekly_buckets.get(i, []))["income_paise"],
            }
        )

    # Monthly series for full year (income, expense, investment, savings, savings_rate)
    by_month: dict[int, list[Transaction]] = defaultdict(list)
    for t in year_txs:
        by_month[int(t.tx_date[5:7])].append(t)
    monthly_series = []
    for m in range(1, 13):
        d = compute_monthly_tx_deltas(by_month.get(m, []))
        inc = d["income_paise"]
        exp = d["expense_paise"]
        rate = round(((inc - exp) / inc) * 100.0, 1) if inc > 0 else 0.0
        monthly_series.append(
            {
                "month": m,
                "label": calendar.month_abbr[m],
                "income_paise": inc,
                "expense_paise": exp,
                "investment_paise": d["investment_paise"],
                "savings_paise": d["net_savings_paise"],
                "savings_rate_pct": rate,
            }
        )

    # Category-wise spending (month + year, split-aware)
    cats = {
        c.id: c
        for c in db.execute(select(Category).where(Category.user_id == uid)).scalars().all()
    }
    split_ids = [t.id for t in year_txs if t.is_split]
    splits_map: dict[str, list[TransactionSplit]] = defaultdict(list)
    if split_ids:
        for sp in db.execute(
            select(TransactionSplit).where(TransactionSplit.transaction_id.in_(split_ids))
        ).scalars().all():
            splits_map[sp.transaction_id].append(sp)

    def _cat_breakdown(txs_list: list[Transaction]) -> list[dict]:
        totals: dict[str | None, int] = defaultdict(int)
        for t in txs_list:
            if t.transaction_type not in {"expense", "refund", "reimbursement"}:
                continue
            sign = 1 if t.transaction_type == "expense" else -1
            if t.is_split and splits_map.get(t.id):
                for sp in splits_map[t.id]:
                    totals[sp.category_id] += sign * sp.amount_paise
            else:
                totals[t.category_id] += sign * t.amount_paise
        pos = {k: v for k, v in totals.items() if v > 0}
        grand = sum(pos.values())
        return [
            {
                "category_id": cid,
                "name": cats[cid].name if (cid and cid in cats) else "Uncategorized",
                "color": cats[cid].color if (cid and cid in cats) else "#64748b",
                "is_archived": bool(cats[cid].is_archived) if (cid and cid in cats) else False,
                "amount_paise": amt,
                "percentage": round((amt / grand) * 100.0, 1) if grand > 0 else 0.0,
            }
            for cid, amt in sorted(pos.items(), key=lambda kv: kv[1], reverse=True)
        ]

    # Previous month comparison
    prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    p_last = calendar.monthrange(prev_y, prev_m)[1]
    prev_txs = _fetch_txs(
        db, uid, f"{prev_y:04d}-{prev_m:02d}-01", f"{prev_y:04d}-{prev_m:02d}-{p_last:02d}"
    )
    cur_d = compute_monthly_tx_deltas(month_txs)
    prev_d = compute_monthly_tx_deltas(prev_txs)

    # Account summary
    balances = compute_account_balances(db, user_id=uid, include_archived=True)
    accounts = list(
        db.execute(select(Account).where(Account.user_id == uid).order_by(Account.sort_order.asc()))
        .scalars()
        .all()
    )
    tx_count_by_acc: dict[str, int] = defaultdict(int)
    for t in year_txs:
        tx_count_by_acc[t.account_id] += 1
        if t.to_account_id:
            tx_count_by_acc[t.to_account_id] += 1
    account_summary = [
        {
            "id": a.id,
            "name": a.name,
            "account_type": a.account_type,
            "balance_paise": balances.get(a.id, a.opening_balance_paise),
            "is_liability": a.account_type == "credit_card",
            "tx_count_year": tx_count_by_acc.get(a.id, 0),
        }
        for a in accounts
    ]

    return {
        "year": year,
        "month": month,
        "month_totals": cur_d,
        "prev_month_totals": prev_d,
        "prev_label": f"{calendar.month_abbr[prev_m]} {prev_y}",
        "year_totals": compute_monthly_tx_deltas(year_txs),
        "daily_spending": daily_spending,
        "weekly_spending": weekly_spending,
        "monthly_series": monthly_series,
        "category_breakdown_month": _cat_breakdown(month_txs),
        "category_breakdown_year": _cat_breakdown(year_txs),
        "accounts": account_summary,
        "investments": portfolio_summary(db, uid).model_dump(),
    }
