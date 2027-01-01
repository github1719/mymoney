"""Dashboard aggregation service (exact integer paise, zero double-counting)."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.account import Account, CreditCard
from app.models.budget import Budget
from app.models.category import Category
from app.models.investment import Investment
from app.models.settings import AppSettings
from app.models.transaction import Transaction, TransactionSplit
from app.schemas.dashboard import (
    AccountBalanceItem,
    BudgetSummary,
    CategorySlice,
    DashboardKPIs,
    DashboardResponse,
    InvestmentSummary,
    MonthlyBarPoint,
    PeriodInfo,
    RecentTransactionItem,
    TrendPoint,
)
from app.services.balance_service import (
    compute_account_balances,
    compute_monthly_tx_deltas,
)


def _get_app_tz(db: Session, user_id: str) -> ZoneInfo:
    app_settings = db.execute(
        select(AppSettings).where(AppSettings.user_id == user_id)
    ).scalar_one_or_none()
    tz_name = app_settings.timezone if app_settings else get_settings().default_timezone
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo("Asia/Kolkata")


def _month_bounds(year: int, month: int) -> tuple[str, str, int]:
    last_day = calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}", last_day


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


def build_dashboard(
    db: Session,
    *,
    user_id: str,
    scope: str = "month",
    year: int | None = None,
    month: int | None = None,
) -> DashboardResponse:
    """Aggregate all Dashboard KPIs, charts, balances, and recent entries for a user."""
    tz = _get_app_tz(db, user_id)
    now_local = datetime.now(tz)
    today_str = now_local.strftime("%Y-%m-%d")

    target_year = year or now_local.year
    if scope == "year":
        target_month: int | None = None
        start_date = f"{target_year:04d}-01-01"
        end_date = f"{target_year:04d}-12-31"
        label = f"{target_year}"
        last_day = 31
    else:
        scope = "month"
        target_month = month or now_local.month
        start_date, end_date, last_day = _month_bounds(target_year, target_month)
        label = f"{calendar.month_name[target_month]} {target_year}"

    # Fetch user-scoped lookup maps
    categories = {
        c.id: c
        for c in db.execute(select(Category).where(Category.user_id == user_id)).scalars().all()
    }
    accounts_list = list(
        db.execute(
            select(Account)
            .where(Account.user_id == user_id, Account.is_archived.is_(False))
            .order_by(Account.sort_order.asc(), Account.name.asc())
        )
        .scalars()
        .all()
    )
    all_accounts_map = {
        a.id: a
        for a in db.execute(select(Account).where(Account.user_id == user_id)).scalars().all()
    }
    cc_map = {
        cc.account_id: cc
        for cc in db.execute(
            select(CreditCard).join(Account, CreditCard.account_id == Account.id).where(Account.user_id == user_id)
        )
        .scalars()
        .all()
    }

    # Period posted transactions
    period_txs = list(
        db.execute(
            select(Transaction)
            .where(
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.tx_date >= start_date,
                Transaction.tx_date <= end_date,
            )
            .order_by(Transaction.tx_date.desc(), Transaction.occurred_at.desc())
        )
        .scalars()
        .all()
    )

    deltas = compute_monthly_tx_deltas(period_txs)

    # Today's expenses (strictly household consumption, net of today's refunds)
    today_txs = list(
        db.execute(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.tx_date == today_str,
                Transaction.transaction_type.in_(["expense", "refund", "reimbursement"]),
            )
        )
        .scalars()
        .all()
    )
    today_expense = compute_monthly_tx_deltas(today_txs)["expense_paise"]

    # Account balances (asset sum vs credit card liabilities)
    balances_map = compute_account_balances(db, user_id=user_id, include_archived=False)
    account_items: list[AccountBalanceItem] = []
    liquid_savings_paise = 0
    for acc in accounts_list:
        bal = balances_map.get(acc.id, acc.opening_balance_paise)
        is_cc = acc.account_type == "credit_card"
        if not is_cc and acc.include_in_net_worth:
            liquid_savings_paise += bal
        cc_meta = cc_map.get(acc.id)
        account_items.append(
            AccountBalanceItem(
                id=acc.id,
                name=acc.name,
                account_type=acc.account_type,
                institution=acc.institution,
                icon=acc.icon,
                color=acc.color,
                balance_paise=bal,
                is_liability=is_cc,
                credit_limit_paise=cc_meta.credit_limit_paise if cc_meta else None,
            )
        )

    # Savings rate based on income vs household consumption expenses
    income_p = deltas["income_paise"]
    expense_p = deltas["expense_paise"]
    savings_rate_pct = (
        round(((income_p - expense_p) / income_p) * 100.0, 1) if income_p > 0 else 0.0
    )

    # Budget utilization (overall monthly budget or sum of year's monthly overall budgets)
    if scope == "month" and target_month is not None:
        overall_budget = db.execute(
            select(Budget).where(
                Budget.user_id == user_id,
                Budget.year == target_year,
                Budget.month == target_month,
                Budget.category_id.is_(None),
            )
        ).scalar_one_or_none()
        if overall_budget is not None:
            limit_p = overall_budget.limit_paise
            threshold = overall_budget.alert_threshold_pct
            util_pct = round((expense_p / limit_p) * 100.0, 1) if limit_p > 0 else 0.0
            b_status = (
                "exceeded"
                if util_pct >= 100
                else ("warning" if util_pct >= threshold else "ok")
            )
            budget_summary = BudgetSummary(
                has_budget=True,
                limit_paise=limit_p,
                spent_paise=expense_p,
                remaining_paise=limit_p - expense_p,
                utilization_pct=util_pct,
                alert_threshold_pct=threshold,
                status=b_status,
            )
        else:
            budget_summary = BudgetSummary(
                has_budget=False,
                limit_paise=0,
                spent_paise=expense_p,
                remaining_paise=0,
                utilization_pct=0.0,
                alert_threshold_pct=80,
                status="none",
            )
    else:
        year_budgets = list(
            db.execute(
                select(Budget).where(
                    Budget.user_id == user_id,
                    Budget.year == target_year,
                    Budget.category_id.is_(None),
                )
            )
            .scalars()
            .all()
        )
        if year_budgets:
            limit_p = sum(b.limit_paise for b in year_budgets)
            util_pct = round((expense_p / limit_p) * 100.0, 1) if limit_p > 0 else 0.0
            b_status = (
                "exceeded" if util_pct >= 100 else ("warning" if util_pct >= 80 else "ok")
            )
            budget_summary = BudgetSummary(
                has_budget=True,
                limit_paise=limit_p,
                spent_paise=expense_p,
                remaining_paise=limit_p - expense_p,
                utilization_pct=util_pct,
                alert_threshold_pct=80,
                status=b_status,
            )
        else:
            budget_summary = BudgetSummary(
                has_budget=False,
                limit_paise=0,
                spent_paise=expense_p,
                remaining_paise=0,
                utilization_pct=0.0,
                alert_threshold_pct=80,
                status="none",
            )

    # Expense category breakdown (expanding split lines cleanly!)
    split_tx_ids = [t.id for t in period_txs if t.is_split]
    splits_by_tx: dict[str, list[TransactionSplit]] = defaultdict(list)
    if split_tx_ids:
        all_splits = (
            db.execute(
                select(TransactionSplit).where(
                    TransactionSplit.transaction_id.in_(split_tx_ids)
                )
            )
            .scalars()
            .all()
        )
        for sp in all_splits:
            splits_by_tx[sp.transaction_id].append(sp)

    cat_totals: dict[str | None, int] = defaultdict(int)
    for tx in period_txs:
        if tx.transaction_type not in {"expense", "refund", "reimbursement"}:
            continue
        sign = 1 if tx.transaction_type == "expense" else -1
        if tx.is_split and splits_by_tx.get(tx.id):
            for sp in splits_by_tx[tx.id]:
                cat_totals[sp.category_id] += sign * sp.amount_paise
        else:
            cat_totals[tx.category_id] += sign * tx.amount_paise

    positive_cat_totals = {cid: amt for cid, amt in cat_totals.items() if amt > 0}
    total_cat_exp = sum(positive_cat_totals.values())
    expense_breakdown: list[CategorySlice] = []
    for cid, amt in sorted(positive_cat_totals.items(), key=lambda kv: kv[1], reverse=True):
        cat = categories.get(cid) if cid else None
        expense_breakdown.append(
            CategorySlice(
                category_id=cid,
                name=cat.name if cat else "Uncategorized",
                color=cat.color if cat else "#64748b",
                icon=cat.icon if cat else "tag",
                amount_paise=amt,
                percentage=round((amt / total_cat_exp) * 100.0, 1) if total_cat_exp > 0 else 0.0,
                is_archived=bool(cat.is_archived) if cat else False,
            )
        )

    # Income vs Expense bar chart (6 months ending selected month, or 12 months for year view)
    if scope == "year":
        bar_months = [(target_year, m) for m in range(1, 13)]
    else:
        assert target_month is not None
        bar_months = [_shift_month(target_year, target_month, offset) for offset in range(-5, 1)]

    range_start = f"{bar_months[0][0]:04d}-{bar_months[0][1]:02d}-01"
    end_last_day = calendar.monthrange(bar_months[-1][0], bar_months[-1][1])[1]
    range_end = f"{bar_months[-1][0]:04d}-{bar_months[-1][1]:02d}-{end_last_day:02d}"

    bar_txs = list(
        db.execute(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.tx_date >= range_start,
                Transaction.tx_date <= range_end,
            )
        )
        .scalars()
        .all()
    )
    bar_by_month: dict[str, list[Transaction]] = defaultdict(list)
    for tx in bar_txs:
        bar_by_month[tx.tx_date[:7]].append(tx)

    income_vs_expense: list[MonthlyBarPoint] = []
    for y, m in bar_months:
        key = f"{y:04d}-{m:02d}"
        m_deltas = compute_monthly_tx_deltas(bar_by_month.get(key, []))
        short_lbl = f"{calendar.month_abbr[m]}" + (f" '{str(y)[2:]}" if scope == "month" else "")
        income_vs_expense.append(
            MonthlyBarPoint(
                period_key=key,
                label=short_lbl,
                income_paise=m_deltas["income_paise"],
                expense_paise=m_deltas["expense_paise"],
                investment_paise=m_deltas["investment_paise"],
            )
        )

    # Spending trend (daily for month view; monthly for year view)
    spending_trend: list[TrendPoint] = []
    if scope == "month" and target_month is not None:
        daily_map: dict[str, list[Transaction]] = defaultdict(list)
        for tx in period_txs:
            daily_map[tx.tx_date].append(tx)
        for day in range(1, last_day + 1):
            d_key = f"{target_year:04d}-{target_month:02d}-{day:02d}"
            d_exp = compute_monthly_tx_deltas(daily_map.get(d_key, []))["expense_paise"]
            spending_trend.append(TrendPoint(date_key=d_key, label=str(day), expense_paise=d_exp))
    else:
        for bar in income_vs_expense:
            spending_trend.append(
                TrendPoint(
                    date_key=bar.period_key,
                    label=bar.label,
                    expense_paise=bar.expense_paise,
                )
            )

    # Investment summary (active holdings; manual valuation only — never fabricated)
    holdings = list(
        db.execute(
            select(Investment).where(Investment.user_id == user_id, Investment.is_archived.is_(False))
        )
        .scalars()
        .all()
    )
    total_invested = sum(h.invested_paise for h in holdings)
    has_manual_val = any(h.current_value_paise is not None for h in holdings)
    current_val_sum = sum(
        (h.current_value_paise if h.current_value_paise is not None else h.invested_paise)
        for h in holdings
    )
    last_valued_dates = [h.last_valued_at for h in holdings if h.last_valued_at]
    latest_val_at = max(last_valued_dates) if last_valued_dates else None
    if has_manual_val and total_invested > 0:
        gain = current_val_sum - total_invested
        gain_pct = round((gain / total_invested) * 100.0, 1)
    elif has_manual_val:
        gain = current_val_sum - total_invested
        gain_pct = 0.0
    else:
        gain = None
        gain_pct = None

    inv_summary = InvestmentSummary(
        holdings_count=len(holdings),
        total_invested_paise=total_invested,
        current_value_paise=current_val_sum,
        has_manual_valuation=has_manual_val,
        unrealized_gain_paise=gain,
        unrealized_gain_pct=gain_pct,
        last_valued_at=latest_val_at,
    )

    # Recent transactions (up to 10 in selected period)
    recent_items: list[RecentTransactionItem] = []
    for tx in period_txs[:10]:
        src = all_accounts_map.get(tx.account_id)
        dst = all_accounts_map.get(tx.to_account_id) if tx.to_account_id else None
        cat = categories.get(tx.category_id) if tx.category_id else None
        recent_items.append(
            RecentTransactionItem(
                id=tx.id,
                transaction_type=tx.transaction_type,
                transfer_subtype=tx.transfer_subtype,
                amount_paise=tx.amount_paise,
                tx_date=tx.tx_date,
                description=tx.description,
                payment_method=tx.payment_method,
                account_name=src.name if src else "Unknown",
                to_account_name=dst.name if dst else None,
                category_name=(
                    "Split" if tx.is_split else (cat.name if cat else None)
                ),
                category_color=cat.color if cat else None,
                is_split=tx.is_split,
            )
        )

    return DashboardResponse(
        period=PeriodInfo(
            scope=scope,
            year=target_year,
            month=target_month,
            start_date=start_date,
            end_date=end_date,
            label=label,
            today_date=today_str,
        ),
        kpis=DashboardKPIs(
            income_paise=income_p,
            expense_paise=expense_p,
            gross_expense_paise=deltas["gross_expense_paise"],
            refund_reimbursement_paise=deltas["refund_reimbursement_paise"],
            remaining_balance_paise=deltas["remaining_balance_paise"],
            total_savings_paise=liquid_savings_paise,
            investment_amount_paise=deltas["investment_paise"],
            transfer_amount_paise=deltas["transfer_paise"],
            today_expense_paise=today_expense,
            savings_rate_pct=savings_rate_pct,
            net_savings_paise=deltas["net_savings_paise"],
        ),
        budget=budget_summary,
        expense_breakdown=expense_breakdown,
        income_vs_expense=income_vs_expense,
        spending_trend=spending_trend,
        accounts=account_items,
        investment_summary=inv_summary,
        recent_transactions=recent_items,
    )
