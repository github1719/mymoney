"""Pydantic schemas for category and alias management."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

CategoryGroup = Literal["expense", "income", "investment"]


class CategoryAliasOut(BaseModel):
    id: str
    alias: str


class CategoryOut(BaseModel):
    id: str
    group_type: CategoryGroup
    name: str
    slug: str
    icon: str
    color: str
    description: str | None
    sort_order: int
    is_active: bool
    is_archived: bool
    is_system: bool
    usage_count: int = 0
    aliases: list[CategoryAliasOut] = []


class CategoryCreate(BaseModel):
    group_type: CategoryGroup
    name: str = Field(min_length=1, max_length=80)
    icon: str = Field(default="tag", min_length=1, max_length=48)
    color: str = Field(default="#6366f1", pattern=r"^#[0-9a-fA-F]{6}$")
    description: str | None = Field(default=None, max_length=300)
    is_active: bool = True
    aliases: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty.")
        return cleaned


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    icon: str | None = Field(default=None, min_length=1, max_length=48)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    description: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)


class CategoryReorderRequest(BaseModel):
    group_type: CategoryGroup
    ordered_ids: list[str] = Field(min_length=1)


class CategoryAliasCreate(BaseModel):
    alias: str = Field(min_length=1, max_length=80)


class CategoryDeleteRequest(BaseModel):
    reassign_to_category_id: str | None = None
