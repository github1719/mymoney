"""Pydantic schemas for investments and manual valuation updates."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

InvTxType = Literal["buy", "sip", "sell", "dividend", "valuation_adjustment"]


class InvestmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=140)
    category_id: str
    institution: str | None = Field(default=None, max_length=120)
    account_ref: str | None = Field(default=None, max_length=64)
    units: str | None = None
    invested_amount: str = "0"
    current_value: str | None = None
    investment_date: str | None = None
    funding_account_id: str | None = None
    notes: str | None = Field(default=None, max_length=1000)


class InvestmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=140)
    category_id: str | None = None
    institution: str | None = Field(default=None, max_length=120)
    account_ref: str | None = Field(default=None, max_length=64)
    units: str | None = None
    notes: str | None = Field(default=None, max_length=1000)


class ValuationUpdate(BaseModel):
    current_value: str
    units: str | None = None
    valuation_date: str | None = None
    notes: str | None = Field(default=None, max_length=300)


class InvestmentTxCreate(BaseModel):
    tx_type: InvTxType
    amount: str
    tx_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    units: str | None = None
    nav_or_price: str | None = None
    funding_account_id: str | None = None
    record_account_cashflow: bool = True
    notes: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, max_length=128)


class InvestmentTxOut(BaseModel):
    id: str
    investment_id: str
    linked_transaction_id: str | None
    funding_account_id: str | None
    tx_type: InvTxType
    amount_paise: int
    units: str | None
    nav_or_price: str | None
    tx_date: str
    notes: str | None
    created_at: str


class InvestmentOut(BaseModel):
    id: str
    name: str
    category_id: str
    category_name: str
    category_color: str
    institution: str | None
    account_ref: str | None
    units: str | None
    invested_paise: int
    current_value_paise: int | None
    effective_value_paise: int
    unrealized_gain_paise: int | None
    unrealized_gain_pct: float | None
    last_valued_at: str | None
    is_archived: bool
    notes: str | None


class AllocationSlice(BaseModel):
    category_id: str
    category_name: str
    color: str
    invested_paise: int
    value_paise: int
    percentage: float


class InvestmentPortfolioSummary(BaseModel):
    holdings_count: int
    total_invested_paise: int
    current_value_paise: int
    has_manual_valuation: bool
    unrealized_gain_paise: int | None
    unrealized_gain_pct: float | None
    allocation: list[AllocationSlice]
