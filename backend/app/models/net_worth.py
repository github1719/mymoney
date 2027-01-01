"""Manual assets, manual liabilities, and monthly net worth snapshots."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.types import new_uuid, utc_now_iso


class Asset(Base):
    """Manually tracked non-account, non-investment asset."""

    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('property', 'vehicle', 'gold_physical', 'receivable', 'cash_reserve', 'other')",
            name="valid_asset_type",
        ),
        CheckConstraint("current_value_paise >= 0", name="non_negative_value"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(24), nullable=False, default="other")
    current_value_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valuation_date: Mapped[str] = mapped_column(String(10), nullable=False)
    linked_account_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )


class Liability(Base):
    """Manually tracked non-credit-card liability (loans, payables)."""

    __tablename__ = "liabilities"
    __table_args__ = (
        CheckConstraint(
            "liability_type IN ('home_loan', 'car_loan', 'personal_loan', 'education_loan', 'other')",
            name="valid_liability_type",
        ),
        CheckConstraint("principal_paise >= 0", name="non_negative_principal"),
        CheckConstraint("outstanding_paise >= 0", name="non_negative_outstanding"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    liability_type: Mapped[str] = mapped_column(String(24), nullable=False, default="other")
    principal_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outstanding_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    interest_rate_bps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    valuation_date: Mapped[str] = mapped_column(String(10), nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )


class NetWorthSnapshot(Base):
    """Historical monthly snapshot of assets, liabilities, and net worth."""

    __tablename__ = "net_worth_snapshots"
    __table_args__ = (
        Index("uq_net_worth_user_month", "user_id", "snapshot_month", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    snapshot_month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    assets_accounts_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assets_investments_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assets_manual_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    liabilities_cc_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    liabilities_manual_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    net_worth_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    captured_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
