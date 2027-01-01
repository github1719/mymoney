"""Category and alias REST API endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.database.session import get_db
from app.schemas.category import (
    CategoryAliasCreate,
    CategoryAliasOut,
    CategoryCreate,
    CategoryDeleteRequest,
    CategoryOut,
    CategoryReorderRequest,
    CategoryUpdate,
)
from app.services import category_service

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryOut])
def get_categories(
    group: Literal["expense", "income", "investment"] | None = Query(default=None),
    include_archived: bool = Query(default=False),
    include_inactive: bool = Query(default=True),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[CategoryOut]:
    return category_service.list_categories(
        db,
        user_id=auth.user.id,
        group_type=group,
        include_archived=include_archived,
        include_inactive=include_inactive,
    )


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CategoryOut:
    return category_service.create_category(db, auth.user.id, payload)


@router.patch("/reorder", response_model=list[CategoryOut])
def reorder_categories(
    payload: CategoryReorderRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> list[CategoryOut]:
    return category_service.reorder_categories(db, auth.user.id, payload.group_type, payload.ordered_ids)


@router.put("/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: str,
    payload: CategoryUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CategoryOut:
    return category_service.update_category(db, auth.user.id, category_id, payload)


@router.post("/{category_id}/archive", response_model=CategoryOut)
def archive_category(
    category_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CategoryOut:
    return category_service.set_archived(db, auth.user.id, category_id, True)


@router.post("/{category_id}/restore", response_model=CategoryOut)
def restore_category(
    category_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CategoryOut:
    return category_service.set_archived(db, auth.user.id, category_id, False)


@router.delete("/{category_id}")
def delete_category(
    category_id: str,
    reassign_to_category_id: str | None = Query(default=None),
    payload: CategoryDeleteRequest | None = None,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    target = reassign_to_category_id or (payload.reassign_to_category_id if payload else None)
    return category_service.delete_category(db, auth.user.id, category_id, reassign_to_category_id=target)


@router.post("/{category_id}/aliases", response_model=CategoryAliasOut, status_code=status.HTTP_201_CREATED)
def add_alias(
    category_id: str,
    payload: CategoryAliasCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> CategoryAliasOut:
    return category_service.add_alias(db, auth.user.id, category_id, payload.alias)


@router.delete("/{category_id}/aliases/{alias_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_alias(
    category_id: str,
    alias_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    category_service.remove_alias(db, auth.user.id, category_id, alias_id)
