"""Recurring transaction schedule model."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.types import new_uuid, utc_now_iso


class RecurringTransaction(Base):
    """Scheduled recurring rule (salary, rent, bills, SIP, subscriptions)."""

    __tablename__ = "recurring_transactions"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('expense', 'income', 'transfer', 'investment')",
            name="valid_recurring_tx_type",
        ),
        CheckConstraint(
            "frequency IN ('daily', 'weekly', 'monthly', 'yearly')",
            name="valid_frequency",
        ),
        CheckConstraint("interval >= 1", name="positive_interval"),
        CheckConstraint("amount_paise > 0", name="positive_amount"),
        CheckConstraint(
            "day_of_month IS NULL OR (day_of_month BETWEEN 1 AND 31)",
            name="valid_day_of_month",
        ),
        Index("ix_recurring_user_next_due", "user_id", "is_active", "next_due_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    category_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True
    )
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    to_account_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True
    )
    investment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("investments.id", ondelete="SET NULL"), nullable=True
    )
    payment_method: Mapped[str] = mapped_column(String(24), nullable=False, default="auto_debit")
    frequency: Mapped[str] = mapped_column(String(16), nullable=False)
    interval: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    day_of_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_date: Mapped[str] = mapped_column(String(10), nullable=False)
    end_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    next_due_date: Mapped[str] = mapped_column(String(10), nullable=False)
    last_posted_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    auto_post: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )
