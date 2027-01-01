"""Pydantic schemas for transactions, splits, filters, and quick suggestions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TxType = Literal["expense", "income", "transfer", "refund", "reimbursement", "investment"]
TransferSubtype = Literal["account_transfer", "cc_payment"]
PaymentMethod = Literal["cash", "upi", "debit_card", "credit_card", "net_banking", "auto_debit", "other"]


class SplitInput(BaseModel):
    category_id: str
    amount: str
    notes: str | None = Field(default=None, max_length=200)


class SplitOut(BaseModel):
    id: str
    category_id: str
    category_name: str
    category_color: str
    amount_paise: int
    notes: str | None


class TransactionCreate(BaseModel):
    transaction_type: TxType
    transfer_subtype: TransferSubtype | None = None
    amount: str
    tx_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    occurred_at: str | None = None
    description: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=1000)
    payment_method: PaymentMethod = "upi"
    account_id: str
    to_account_id: str | None = None
    category_id: str | None = None
    original_transaction_id: str | None = None
    splits: list[SplitInput] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=128)


class TransactionUpdate(BaseModel):
    transaction_type: TxType | None = None
    transfer_subtype: TransferSubtype | None = None
    amount: str | None = None
    tx_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    occurred_at: str | None = None
    description: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=1000)
    payment_method: PaymentMethod | None = None
    account_id: str | None = None
    to_account_id: str | None = None
    category_id: str | None = None
    original_transaction_id: str | None = None
    splits: list[SplitInput] | None = None


class TransactionOut(BaseModel):
    id: str
    transaction_type: TxType
    transfer_subtype: str | None
    amount_paise: int
    amount_str: str
    tx_date: str
    occurred_at: str
    description: str
    notes: str | None
    payment_method: str
    account_id: str
    account_name: str
    to_account_id: str | None
    to_account_name: str | None
    category_id: str | None
    category_name: str | None
    category_color: str | None
    category_icon: str | None
    is_split: bool
    splits: list[SplitOut] = []
    original_transaction_id: str | None
    recurring_id: str | None
    status: str
    created_at: str
    updated_at: str


class TransactionListResponse(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int
    summary_income_paise: int
    summary_expense_paise: int
    summary_investment_paise: int
    summary_transfer_paise: int


class QuickSuggestRequest(BaseModel):
    description: str = Field(default="", max_length=200)
    transaction_type: TxType = "expense"


class QuickSuggestResponse(BaseModel):
    suggested_category_id: str | None
    suggested_category_name: str | None
    matched_alias: str | None
    last_used_account_id: str | None
    last_used_payment_method: str | None
    top_categories: list[dict[str, str]]
