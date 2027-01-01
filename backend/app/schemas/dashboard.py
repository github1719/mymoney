"""Pydantic v2 response schemas for the Dashboard landing page."""

from __future__ import annotations

from pydantic import BaseModel


class PeriodInfo(BaseModel):
    scope: str  # "month" | "year"
    year: int
    month: int | None
    start_date: str
    end_date: str
    label: str
    today_date: str


class DashboardKPIs(BaseModel):
    income_paise: int
    expense_paise: int
    gross_expense_paise: int
    refund_reimbursement_paise: int
    remaining_balance_paise: int
    total_savings_paise: int
    investment_amount_paise: int
    transfer_amount_paise: int
    today_expense_paise: int
    savings_rate_pct: float
    net_savings_paise: int


class BudgetSummary(BaseModel):
    has_budget: bool
    limit_paise: int
    spent_paise: int
    remaining_paise: int
    utilization_pct: float
    alert_threshold_pct: int
    status: str  # "none" | "ok" | "warning" | "exceeded"


class CategorySlice(BaseModel):
    category_id: str | None
    name: str
    color: str
    icon: str
    amount_paise: int
    percentage: float
    is_archived: bool = False


class MonthlyBarPoint(BaseModel):
    period_key: str  # YYYY-MM
    label: str
    income_paise: int
    expense_paise: int
    investment_paise: int


class TrendPoint(BaseModel):
    date_key: str
    label: str
    expense_paise: int


class AccountBalanceItem(BaseModel):
    id: str
    name: str
    account_type: str
    institution: str | None
    icon: str
    color: str
    balance_paise: int
    is_liability: bool
    credit_limit_paise: int | None = None


class InvestmentSummary(BaseModel):
    holdings_count: int
    total_invested_paise: int
    current_value_paise: int
    has_manual_valuation: bool
    unrealized_gain_paise: int | None
    unrealized_gain_pct: float | None
    last_valued_at: str | None


class RecentTransactionItem(BaseModel):
    id: str
    transaction_type: str
    transfer_subtype: str | None
    amount_paise: int
    tx_date: str
    description: str
    payment_method: str
    account_name: str
    to_account_name: str | None
    category_name: str | None
    category_color: str | None
    is_split: bool


class DashboardResponse(BaseModel):
    period: PeriodInfo
    kpis: DashboardKPIs
    budget: BudgetSummary
    expense_breakdown: list[CategorySlice]
    income_vs_expense: list[MonthlyBarPoint]
    spending_trend: list[TrendPoint]
    accounts: list[AccountBalanceItem]
    investment_summary: InvestmentSummary
    recent_transactions: list[RecentTransactionItem]
