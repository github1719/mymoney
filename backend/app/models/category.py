"""Category and alias models supporting Expense, Income, and Investment groups."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.types import new_uuid, utc_now_iso


class Category(Base):
    """User-manageable categories scoped to expense, income, or investment group."""

    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint(
            "group_type IN ('expense', 'income', 'investment')",
            name="valid_group_type",
        ),
        UniqueConstraint("user_id", "group_type", "normalized_name", name="user_group_normalized_name"),
        Index("ix_categories_user_group_sort", "user_id", "group_type", "sort_order"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    group_type: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    icon: Mapped[str] = mapped_column(String(48), nullable=False, default="tag")
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#6366f1")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utc_now_iso, onupdate=utc_now_iso
    )

    aliases: Mapped[list[CategoryAlias]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )


class CategoryAlias(Base):
    """Keywords/aliases mapped to a category for fast manual-entry suggestion."""

    __tablename__ = "category_aliases"
    __table_args__ = (
        UniqueConstraint("category_id", "normalized_alias", name="category_normalized_alias"),
        Index("ix_category_aliases_normalized", "normalized_alias"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    category_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )
    alias: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)

    category: Mapped[Category] = relationship(back_populates="aliases")
