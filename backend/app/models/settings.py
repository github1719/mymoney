"""Application-wide singleton settings model."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.types import utc_now_iso


class AppSettings(Base):
    """Persistent per-user preferences and app settings."""

    __tablename__ = "app_settings"
    __table_args__ = (
        CheckConstraint("theme IN ('system', 'light', 'dark')", name="valid_theme"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, unique=True
    )
    currency_code: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    currency_symbol: Mapped[str] = mapped_column(String(8), nullable=False, default="₹")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    theme: Mapped[str] = mapped_column(String(16), nullable=False, default="system")
    session_idle_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    session_max_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    remote_session_idle_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    last_used_account_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    last_used_payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    auto_backup_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_backup_dir: Mapped[str | None] = mapped_column(String(512), nullable=True)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )
