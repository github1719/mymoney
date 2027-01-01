"""Transaction and split transaction models."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.types import new_uuid, utc_now_iso


class Transaction(Base):
    """Core ledger entry supporting expense, income, transfer, refund, reimbursement, investment."""

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('expense', 'income', 'transfer', 'refund', 'reimbursement', 'investment')",
            name="valid_tx_type",
        ),
        CheckConstraint(
            "transfer_subtype IS NULL OR transfer_subtype IN ('account_transfer', 'cc_payment')",
            name="valid_transfer_subtype",
        ),
        CheckConstraint(
            "payment_method IN ('cash', 'upi', 'debit_card', 'credit_card', 'net_banking', 'auto_debit', 'other')",
            name="valid_payment_method",
        ),
        CheckConstraint("status IN ('posted', 'voided')", name="valid_status"),
        CheckConstraint("amount_paise > 0", name="positive_amount"),
        CheckConstraint(
            "transaction_type != 'transfer' OR (to_account_id IS NOT NULL AND to_account_id != account_id)",
            name="transfer_requires_distinct_target",
        ),
        Index("ix_transactions_user_date_type", "user_id", "tx_date", "transaction_type"),
        Index("ix_transactions_account_date", "account_id", "tx_date"),
        Index("ix_transactions_to_account_date", "to_account_id", "tx_date"),
        Index("ix_transactions_category_date", "category_id", "tx_date"),
        Index("ix_transactions_external_hash", "external_hash"),
        Index(
            "uq_transactions_recurring_occurrence",
            "recurring_id",
            "recurring_occurrence_date",
            unique=True,
            sqlite_where=text(
                "recurring_id IS NOT NULL AND recurring_occurrence_date IS NOT NULL"
            ),
            postgresql_where=text(
                "recurring_id IS NOT NULL AND recurring_occurrence_date IS NOT NULL"
            ),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    transfer_subtype: Mapped[str | None] = mapped_column(String(24), nullable=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tx_date: Mapped[str] = mapped_column(String(10), nullable=False)  # YYYY-MM-DD in app tz
    occurred_at: Mapped[str] = mapped_column(String(64), nullable=False)  # ISO UTC
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_method: Mapped[str] = mapped_column(String(24), nullable=False, default="upi")

    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    to_account_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True
    )
    category_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True
    )
    is_split: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    original_transaction_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    recurring_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("recurring_transactions.id", ondelete="SET NULL"), nullable=True
    )
    recurring_occurrence_date: Mapped[str | None] = mapped_column(String(10), nullable=True)

    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    external_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="posted")

    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )

    splits: Mapped[list[TransactionSplit]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
        order_by="TransactionSplit.sort_order",
    )


class TransactionSplit(Base):
    """Per-category split line belonging to a parent Transaction."""

    __tablename__ = "transaction_splits"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="positive_split_amount"),
        Index("ix_transaction_splits_tx_id", "transaction_id"),
        Index("ix_transaction_splits_category_id", "category_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    transaction_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    transaction: Mapped[Transaction] = relationship(back_populates="splits")
