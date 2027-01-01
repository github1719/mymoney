"""Category and alias business logic preserving historical integrity."""

from __future__ import annotations

import re

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.types import normalize_text
from app.models.budget import Budget
from app.models.category import Category, CategoryAlias
from app.models.investment import Investment
from app.models.recurring import RecurringTransaction
from app.models.transaction import Transaction, TransactionSplit
from app.schemas.category import CategoryAliasOut, CategoryCreate, CategoryOut, CategoryUpdate


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "category"


def _usage_counts(db: Session) -> dict[str, int]:
    counts: dict[str, int] = {}
    for model, col in [
        (Transaction, Transaction.category_id),
        (TransactionSplit, TransactionSplit.category_id),
        (Budget, Budget.category_id),
        (Investment, Investment.category_id),
        (RecurringTransaction, RecurringTransaction.category_id),
    ]:
        rows = db.execute(
            select(col, func.count()).where(col.is_not(None)).group_by(col)
        ).all()
        for cid, cnt in rows:
            if cid:
                counts[cid] = counts.get(cid, 0) + int(cnt)
    return counts


def _serialize(cat: Category, usage_count: int) -> CategoryOut:
    return CategoryOut(
        id=cat.id,
        group_type=cat.group_type,  # type: ignore[arg-type]
        name=cat.name,
        slug=cat.slug,
        icon=cat.icon,
        color=cat.color,
        description=cat.description,
        sort_order=cat.sort_order,
        is_active=cat.is_active,
        is_archived=cat.is_archived,
        is_system=cat.is_system,
        usage_count=usage_count,
        aliases=[CategoryAliasOut(id=a.id, alias=a.alias) for a in cat.aliases],
    )


def list_categories(
    db: Session,
    *,
    group_type: str | None = None,
    include_archived: bool = False,
    include_inactive: bool = True,
) -> list[CategoryOut]:
    stmt = select(Category).order_by(Category.group_type.asc(), Category.sort_order.asc(), Category.name.asc())
    if group_type:
        stmt = stmt.where(Category.group_type == group_type)
    if not include_archived:
        stmt = stmt.where(Category.is_archived.is_(False))
    if not include_inactive:
        stmt = stmt.where(Category.is_active.is_(True))
    rows = list(db.execute(stmt).scalars().all())
    counts = _usage_counts(db)
    return [_serialize(c, counts.get(c.id, 0)) for c in rows]


def _ensure_unique_name(
    db: Session, group_type: str, norm_name: str, exclude_id: str | None = None
) -> None:
    stmt = select(Category).where(
        Category.group_type == group_type,
        Category.normalized_name == norm_name,
    )
    if exclude_id:
        stmt = stmt.where(Category.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise AppError(
            code="duplicate_category",
            message=f"A category with that name already exists in '{group_type}'.",
            status_code=status.HTTP_409_CONFLICT,
        )


def create_category(db: Session, payload: CategoryCreate) -> CategoryOut:
    norm = normalize_text(payload.name)
    _ensure_unique_name(db, payload.group_type, norm)

    max_order = db.execute(
        select(func.coalesce(func.max(Category.sort_order), -1)).where(
            Category.group_type == payload.group_type
        )
    ).scalar_one()

    cat = Category(
        group_type=payload.group_type,
        name=payload.name.strip(),
        normalized_name=norm,
        slug=_slugify(f"{payload.group_type}-{payload.name}"),
        icon=payload.icon,
        color=payload.color,
        description=payload.description,
        sort_order=int(max_order) + 1,
        is_active=payload.is_active,
        is_archived=False,
        is_system=False,
    )
    db.add(cat)
    db.flush()

    seen_aliases: set[str] = set()
    for raw in payload.aliases:
        alias = raw.strip()
        na = normalize_text(alias)
        if na and na not in seen_aliases:
            seen_aliases.add(na)
            db.add(CategoryAlias(category_id=cat.id, alias=alias, normalized_alias=na))

    db.commit()
    db.refresh(cat)
    return _serialize(cat, 0)


def update_category(db: Session, category_id: str, payload: CategoryUpdate) -> CategoryOut:
    cat = db.get(Category, category_id)
    if cat is None:
        raise AppError("not_found", "Category not found.", status.HTTP_404_NOT_FOUND)

    if payload.name is not None:
        norm = normalize_text(payload.name)
        _ensure_unique_name(db, cat.group_type, norm, exclude_id=cat.id)
        cat.name = payload.name.strip()
        cat.normalized_name = norm
        cat.slug = _slugify(f"{cat.group_type}-{cat.name}")
    if payload.icon is not None:
        cat.icon = payload.icon
    if payload.color is not None:
        cat.color = payload.color
    if payload.description is not None:
        cat.description = payload.description
    if payload.is_active is not None:
        cat.is_active = payload.is_active
    if payload.sort_order is not None:
        cat.sort_order = payload.sort_order

    db.commit()
    db.refresh(cat)
    return _serialize(cat, _usage_counts(db).get(cat.id, 0))


def reorder_categories(db: Session, group_type: str, ordered_ids: list[str]) -> list[CategoryOut]:
    rows = list(
        db.execute(select(Category).where(Category.group_type == group_type)).scalars().all()
    )
    by_id = {c.id: c for c in rows}
    pos = 0
    for cid in ordered_ids:
        if cid in by_id:
            by_id[cid].sort_order = pos
            pos += 1
    for c in rows:
        if c.id not in ordered_ids:
            c.sort_order = pos
            pos += 1
    db.commit()
    return list_categories(db, group_type=group_type, include_archived=True)


def set_archived(db: Session, category_id: str, archived: bool) -> CategoryOut:
    cat = db.get(Category, category_id)
    if cat is None:
        raise AppError("not_found", "Category not found.", status.HTTP_404_NOT_FOUND)
    cat.is_archived = archived
    if archived:
        cat.is_active = False
    else:
        cat.is_active = True
    db.commit()
    db.refresh(cat)
    return _serialize(cat, _usage_counts(db).get(cat.id, 0))


def delete_category(
    db: Session, category_id: str, *, reassign_to_category_id: str | None = None
) -> dict[str, str]:
    cat = db.get(Category, category_id)
    if cat is None:
        raise AppError("not_found", "Category not found.", status.HTTP_404_NOT_FOUND)

    usage = _usage_counts(db).get(cat.id, 0)
    if usage > 0:
        if not reassign_to_category_id:
            raise AppError(
                code="category_in_use",
                message=(
                    f"'{cat.name}' is used by {usage} record(s). "
                    "Archive it instead or provide a replacement category to reassign."
                ),
                status_code=status.HTTP_409_CONFLICT,
                details={"usage_count": usage},
            )
        if reassign_to_category_id == category_id:
            raise AppError(
                "invalid_reassign",
                "Cannot reassign a category to itself.",
                status.HTTP_400_BAD_REQUEST,
            )
        target = db.get(Category, reassign_to_category_id)
        if target is None or target.group_type != cat.group_type:
            raise AppError(
                "invalid_reassign",
                "Replacement category must exist in the same group.",
                status.HTTP_400_BAD_REQUEST,
            )
        # Reassign all references safely
        for tx in db.execute(select(Transaction).where(Transaction.category_id == cat.id)).scalars().all():
            tx.category_id = target.id
        for sp in db.execute(select(TransactionSplit).where(TransactionSplit.category_id == cat.id)).scalars().all():
            sp.category_id = target.id
        for inv in db.execute(select(Investment).where(Investment.category_id == cat.id)).scalars().all():
            inv.category_id = target.id
        for rec in db.execute(select(RecurringTransaction).where(RecurringTransaction.category_id == cat.id)).scalars().all():
            rec.category_id = target.id
        for b in db.execute(select(Budget).where(Budget.category_id == cat.id)).scalars().all():
            existing = db.execute(
                select(Budget).where(
                    Budget.year == b.year,
                    Budget.month == b.month,
                    Budget.category_id == target.id,
                )
            ).scalar_one_or_none()
            if existing is None:
                b.category_id = target.id
            else:
                db.delete(b)

    db.delete(cat)
    db.commit()
    return {"message": f"Category '{cat.name}' deleted."}


def add_alias(db: Session, category_id: str, alias_raw: str) -> CategoryAliasOut:
    cat = db.get(Category, category_id)
    if cat is None:
        raise AppError("not_found", "Category not found.", status.HTTP_404_NOT_FOUND)
    alias = alias_raw.strip()
    norm = normalize_text(alias)
    if not norm:
        raise AppError("invalid_alias", "Alias cannot be empty.", status.HTTP_400_BAD_REQUEST)
    dup = db.execute(
        select(CategoryAlias).where(
            CategoryAlias.category_id == category_id,
            CategoryAlias.normalized_alias == norm,
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise AppError("duplicate_alias", "Alias already exists for this category.", status.HTTP_409_CONFLICT)
    row = CategoryAlias(category_id=category_id, alias=alias, normalized_alias=norm)
    db.add(row)
    db.commit()
    db.refresh(row)
    return CategoryAliasOut(id=row.id, alias=row.alias)


def remove_alias(db: Session, category_id: str, alias_id: str) -> None:
    row = db.get(CategoryAlias, alias_id)
    if row is None or row.category_id != category_id:
        raise AppError("not_found", "Alias not found.", status.HTTP_404_NOT_FOUND)
    db.delete(row)
    db.commit()
