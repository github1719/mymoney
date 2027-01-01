"""Pydantic schemas for accounts, credit cards, and transfers."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AccountType = Literal["cash", "savings", "bank", "upi", "credit_card", "other"]


class CreditCardMeta(BaseModel):
    credit_limit: str = "0"
    billing_cycle_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    issuer: str | None = Field(default=None, max_length=80)
    network: str | None = Field(default=None, max_length=32)
    last4: str | None = Field(default=None, max_length=8)


class CreditCardOut(BaseModel):
    credit_limit_paise: int
    billing_cycle_day: int | None
    due_day: int | None
    issuer: str | None
    network: str | None
    last4: str | None


class AccountOut(BaseModel):
    id: str
    name: str
    account_type: AccountType
    institution: str | None
    account_last4: str | None
    opening_balance_paise: int
    opening_balance_date: str
    current_balance_paise: int
    is_liability: bool
    is_archived: bool
    include_in_net_worth: bool
    icon: str
    color: str
    sort_order: int
    notes: str | None
    credit_card: CreditCardOut | None = None


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    account_type: AccountType
    institution: str | None = Field(default=None, max_length=100)
    account_last4: str | None = Field(default=None, max_length=8)
    opening_balance: str = "0"
    opening_balance_date: str | None = None
    include_in_net_worth: bool = True
    icon: str = Field(default="wallet", max_length=48)
    color: str = Field(default="#0ea5e9", pattern=r"^#[0-9a-fA-F]{6}$")
    notes: str | None = Field(default=None, max_length=500)
    credit_card: CreditCardMeta | None = None


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    institution: str | None = Field(default=None, max_length=100)
    account_last4: str | None = Field(default=None, max_length=8)
    opening_balance: str | None = None
    opening_balance_date: str | None = None
    include_in_net_worth: bool | None = None
    icon: str | None = Field(default=None, max_length=48)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    notes: str | None = Field(default=None, max_length=500)
    credit_card: CreditCardMeta | None = None


class TransferRequest(BaseModel):
    from_account_id: str
    to_account_id: str
    amount: str
    tx_date: str
    description: str = Field(default="Account transfer", min_length=1, max_length=200)
    payment_method: Literal["cash", "upi", "debit_card", "credit_card", "net_banking", "auto_debit", "other"] = "net_banking"
    notes: str | None = Field(default=None, max_length=500)
    is_cc_payment: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)
