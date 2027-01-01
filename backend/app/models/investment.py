"""Investment holding and investment transaction models."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.types import DecimalText, new_uuid, utc_now_iso


class Investment(Base):
    """Offline-tracked investment holding with manual current valuation."""

    __tablename__ = "investments"
    __table_args__ = (
        CheckConstraint("invested_paise >= 0", name="non_negative_invested"),
        CheckConstraint(
            "current_value_paise IS NULL OR current_value_paise >= 0",
            name="non_negative_valuation",
        ),
        Index("ix_investments_user_category", "user_id", "category_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    institution: Mapped[str | None] = mapped_column(String(120), nullable=True)
    account_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    units: Mapped[Decimal | None] = mapped_column(DecimalText, nullable=True)
    invested_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_value_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_valued_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )

    transactions: Mapped[list[InvestmentTransaction]] = relationship(
        back_populates="investment", order_by="InvestmentTransaction.tx_date.desc()"
    )


class InvestmentTransaction(Base):
    """Individual investment event (buy, SIP, sell, dividend, manual valuation update)."""

    __tablename__ = "investment_transactions"
    __table_args__ = (
        CheckConstraint(
            "tx_type IN ('buy', 'sip', 'sell', 'dividend', 'valuation_adjustment')",
            name="valid_inv_tx_type",
        ),
        CheckConstraint("amount_paise >= 0", name="non_negative_amount"),
        Index("ix_investment_txs_inv_date", "investment_id", "tx_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    investment_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("investments.id", ondelete="RESTRICT"), nullable=False
    )
    linked_transaction_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    funding_account_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    tx_type: Mapped[str] = mapped_column(String(24), nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    units: Mapped[Decimal | None] = mapped_column(DecimalText, nullable=True)
    nav_or_price: Mapped[Decimal | None] = mapped_column(DecimalText, nullable=True)
    tx_date: Mapped[str] = mapped_column(String(10), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)

    investment: Mapped[Investment] = relationship(back_populates="transactions")
