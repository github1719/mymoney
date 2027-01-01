"""Account and CreditCard models."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.types import new_uuid, utc_now_iso


class Account(Base):
    """Financial account (cash, bank, UPI, credit card, other).

    Current balances are computed deterministically from opening_balance_paise
    plus posted ledger transactions to prevent silent balance drift.
    """

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "account_type IN ('cash', 'savings', 'bank', 'upi', 'credit_card', 'other')",
            name="valid_account_type",
        ),
        Index("ix_accounts_user_type_archived", "user_id", "account_type", "is_archived"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    account_type: Mapped[str] = mapped_column(String(24), nullable=False)
    institution: Mapped[str | None] = mapped_column(String(100), nullable=True)
    account_last4: Mapped[str | None] = mapped_column(String(8), nullable=True)
    opening_balance_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    opening_balance_date: Mapped[str] = mapped_column(String(10), nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    include_in_net_worth: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    icon: Mapped[str] = mapped_column(String(48), nullable=False, default="wallet")
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#0ea5e9")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )

    credit_card: Mapped[CreditCard | None] = relationship(
        back_populates="account", uselist=False, cascade="all, delete-orphan"
    )


class CreditCard(Base):
    """Extended credit card metadata linked 1:1 to a credit_card Account."""

    __tablename__ = "credit_cards"
    __table_args__ = (
        CheckConstraint("credit_limit_paise >= 0", name="non_negative_limit"),
        CheckConstraint(
            "billing_cycle_day IS NULL OR (billing_cycle_day BETWEEN 1 AND 31)",
            name="valid_billing_day",
        ),
        CheckConstraint(
            "due_day IS NULL OR (due_day BETWEEN 1 AND 31)",
            name="valid_due_day",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    credit_limit_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    billing_cycle_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    due_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    issuer: Mapped[str | None] = mapped_column(String(80), nullable=True)
    network: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last4: Mapped[str | None] = mapped_column(String(8), nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )

    account: Mapped[Account] = relationship(back_populates="credit_card")
