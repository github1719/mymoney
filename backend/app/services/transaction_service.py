"""Transactions CRUD, split validation, search/filter, and alias quick-suggest service."""

from __future__ import annotations

from collections import defaultdict
import hashlib

from fastapi import status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.money import paise_to_str, to_paise
from app.database.types import normalize_text, utc_now_iso
from app.models.account import Account
from app.models.category import Category, CategoryAlias
from app.models.settings import AppSettings
from app.models.transaction import Transaction, TransactionSplit
from app.schemas.transaction import (
    QuickSuggestResponse,
    SplitInput,
    SplitOut,
    TransactionCreate,
    TransactionListResponse,
    TransactionOut,
    TransactionUpdate,
)
from app.services.balance_service import compute_monthly_tx_deltas


def compute_external_hash(
    tx_date: str, amount_paise: int, tx_type: str, description: str, account_id: str
) -> str:
    raw = f"{tx_date}|{amount_paise}|{tx_type}|{normalize_text(description)}|{account_id}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _parse_positive_paise(raw: str) -> int:
    try:
        paise = to_paise(raw)
    except (ValueError, TypeError) as exc:
        raise AppError("invalid_amount", str(exc), status.HTTP_400_BAD_REQUEST) from exc
    if paise <= 0:
        raise AppError("invalid_amount", "Amount must be greater than zero.", status.HTTP_400_BAD_REQUEST)
    return paise


def _validate_splits(
    db: Session, user_id: str, splits: list[SplitInput], total_paise: int
) -> list[tuple[Category, int, str | None]]:
    if len(splits) < 2:
        raise AppError(
            "invalid_splits",
            "Split transactions require at least 2 category lines.",
            status.HTTP_400_BAD_REQUEST,
        )
    resolved: list[tuple[Category, int, str | None]] = []
    running = 0
    for item in splits:
        cat = db.get(Category, item.category_id)
        if cat is None or cat.user_id != user_id:
            raise AppError("not_found", "Split category not found.", status.HTTP_404_NOT_FOUND)
        amt = _parse_positive_paise(item.amount)
        running += amt
        resolved.append((cat, amt, item.notes))
    if running != total_paise:
        raise AppError(
            "split_sum_mismatch",
            f"Split amounts ({paise_to_str(running)}) must equal transaction total ({paise_to_str(total_paise)}).",
            status.HTTP_400_BAD_REQUEST,
        )
    return resolved


def serialize_transactions(db: Session, txs: list[Transaction]) -> list[TransactionOut]:
    if not txs:
        return []
    accounts = {a.id: a for a in db.execute(select(Account)).scalars().all()}
    categories = {c.id: c for c in db.execute(select(Category)).scalars().all()}
    tx_ids = [t.id for t in txs if t.is_split]
    splits_map: dict[str, list[TransactionSplit]] = defaultdict(list)
    if tx_ids:
        rows = (
            db.execute(
                select(TransactionSplit)
                .where(TransactionSplit.transaction_id.in_(tx_ids))
                .order_by(TransactionSplit.sort_order.asc())
            )
            .scalars()
            .all()
        )
        for sp in rows:
            splits_map[sp.transaction_id].append(sp)

    out: list[TransactionOut] = []
    for tx in txs:
        src = accounts.get(tx.account_id)
        dst = accounts.get(tx.to_account_id) if tx.to_account_id else None
        cat = categories.get(tx.category_id) if tx.category_id else None
        sp_out: list[SplitOut] = []
        if tx.is_split:
            for sp in splits_map.get(tx.id, []):
                sc = categories.get(sp.category_id)
                sp_out.append(
                    SplitOut(
                        id=sp.id,
                        category_id=sp.category_id,
                        category_name=sc.name if sc else "Unknown",
                        category_color=sc.color if sc else "#64748b",
                        amount_paise=sp.amount_paise,
                        notes=sp.notes,
                    )
                )
        out.append(
            TransactionOut(
                id=tx.id,
                transaction_type=tx.transaction_type,  # type: ignore[arg-type]
                transfer_subtype=tx.transfer_subtype,
                amount_paise=tx.amount_paise,
                amount_str=paise_to_str(tx.amount_paise),
                tx_date=tx.tx_date,
                occurred_at=tx.occurred_at,
                description=tx.description,
                notes=tx.notes,
                payment_method=tx.payment_method,
                account_id=tx.account_id,
                account_name=src.name if src else "Unknown",
                to_account_id=tx.to_account_id,
                to_account_name=dst.name if dst else None,
                category_id=tx.category_id,
                category_name="Split" if tx.is_split else (cat.name if cat else None),
                category_color=cat.color if cat else None,
                category_icon=cat.icon if cat else None,
                is_split=tx.is_split,
                splits=sp_out,
                original_transaction_id=tx.original_transaction_id,
                recurring_id=tx.recurring_id,
                status=tx.status,
                created_at=tx.created_at,
                updated_at=tx.updated_at,
            )
        )
    return out


def create_transaction(db: Session, user_id: str, payload: TransactionCreate) -> TransactionOut:
    if payload.idempotency_key:
        existing = db.execute(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return serialize_transactions(db, [existing])[0]

    amount_paise = _parse_positive_paise(payload.amount)
    src = db.get(Account, payload.account_id)
    if src is None or src.user_id != user_id:
        raise AppError("not_found", "Account not found.", status.HTTP_404_NOT_FOUND)

    dst = None
    subtype = payload.transfer_subtype
    if payload.transaction_type == "transfer":
        if not payload.to_account_id or payload.to_account_id == payload.account_id:
            raise AppError(
                "invalid_transfer",
                "Transfers require a different destination account.",
                status.HTTP_400_BAD_REQUEST,
            )
        dst = db.get(Account, payload.to_account_id)
        if dst is None or dst.user_id != user_id:
            raise AppError("not_found", "Destination account not found.", status.HTTP_404_NOT_FOUND)
        subtype = subtype or ("cc_payment" if dst.account_type == "credit_card" else "account_transfer")
    else:
        subtype = None

    is_split = bool(payload.splits)
    resolved_splits = _validate_splits(db, user_id, payload.splits, amount_paise) if is_split else []

    cat_id = None
    if not is_split and payload.transaction_type != "transfer":
        if payload.category_id:
            cat = db.get(Category, payload.category_id)
            if cat is None or cat.user_id != user_id:
                raise AppError("not_found", "Category not found.", status.HTTP_404_NOT_FOUND)
            cat_id = cat.id

    tx = Transaction(
        user_id=user_id,
        transaction_type=payload.transaction_type,
        transfer_subtype=subtype,
        amount_paise=amount_paise,
        tx_date=payload.tx_date,
        occurred_at=payload.occurred_at or utc_now_iso(),
        description=payload.description.strip(),
        notes=payload.notes,
        payment_method=payload.payment_method,
        account_id=src.id,
        to_account_id=dst.id if dst else None,
        category_id=cat_id,
        is_split=is_split,
        original_transaction_id=payload.original_transaction_id,
        idempotency_key=payload.idempotency_key,
        external_hash=compute_external_hash(
            payload.tx_date, amount_paise, payload.transaction_type, payload.description, src.id
        ),
        status="posted",
    )
    db.add(tx)
    db.flush()

    for idx, (cat, sp_amt, sp_note) in enumerate(resolved_splits):
        db.add(
            TransactionSplit(
                transaction_id=tx.id,
                category_id=cat.id,
                amount_paise=sp_amt,
                notes=sp_note,
                sort_order=idx,
            )
        )

    # Remember last-used account and payment method for fast manual entry
    app_settings = db.execute(
        select(AppSettings).where(AppSettings.user_id == user_id)
    ).scalar_one_or_none()
    if app_settings is not None:
        app_settings.last_used_account_id = src.id
        app_settings.last_used_payment_method = payload.payment_method

    db.commit()
    db.refresh(tx)
    return serialize_transactions(db, [tx])[0]


def update_transaction(db: Session, user_id: str, tx_id: str, payload: TransactionUpdate) -> TransactionOut:
    tx = db.get(Transaction, tx_id)
    if tx is None or tx.user_id != user_id:
        raise AppError("not_found", "Transaction not found.", status.HTTP_404_NOT_FOUND)

    next_type = payload.transaction_type or tx.transaction_type
    next_amount = _parse_positive_paise(payload.amount) if payload.amount is not None else tx.amount_paise
    next_account_id = payload.account_id or tx.account_id
    next_to_account_id = payload.to_account_id if payload.to_account_id is not None else tx.to_account_id

    src = db.get(Account, next_account_id)
    if src is None or src.user_id != user_id:
        raise AppError("not_found", "Account not found.", status.HTTP_404_NOT_FOUND)

    if next_type == "transfer":
        if not next_to_account_id or next_to_account_id == next_account_id:
            raise AppError(
                "invalid_transfer",
                "Transfers require a different destination account.",
                status.HTTP_400_BAD_REQUEST,
            )
        dst = db.get(Account, next_to_account_id)
        if dst is None or dst.user_id != user_id:
            raise AppError("not_found", "Destination account not found.", status.HTTP_404_NOT_FOUND)
        tx.transfer_subtype = payload.transfer_subtype or (
            "cc_payment" if dst.account_type == "credit_card" else "account_transfer"
        )
        tx.to_account_id = dst.id
        tx.category_id = None
        tx.is_split = False
    else:
        tx.to_account_id = None
        tx.transfer_subtype = None

    tx.transaction_type = next_type
    tx.amount_paise = next_amount
    tx.account_id = next_account_id
    if payload.tx_date is not None:
        tx.tx_date = payload.tx_date
    if payload.occurred_at is not None:
        tx.occurred_at = payload.occurred_at
    if payload.description is not None:
        tx.description = payload.description.strip()
    if payload.notes is not None:
        tx.notes = payload.notes
    if payload.payment_method is not None:
        tx.payment_method = payload.payment_method
    if payload.original_transaction_id is not None:
        tx.original_transaction_id = payload.original_transaction_id or None

    if payload.splits is not None and next_type != "transfer":
        for existing_sp in list(tx.splits):
            db.delete(existing_sp)
        db.flush()
        if payload.splits:
            resolved = _validate_splits(db, user_id, payload.splits, next_amount)
            tx.is_split = True
            tx.category_id = None
            for idx, (cat, sp_amt, sp_note) in enumerate(resolved):
                db.add(
                    TransactionSplit(
                        transaction_id=tx.id,
                        category_id=cat.id,
                        amount_paise=sp_amt,
                        notes=sp_note,
                        sort_order=idx,
                    )
                )
        else:
            tx.is_split = False
            tx.category_id = payload.category_id
    elif payload.category_id is not None and next_type != "transfer" and not tx.is_split:
        cat = db.get(Category, payload.category_id)
        if cat is None or cat.user_id != user_id:
            raise AppError("not_found", "Category not found.", status.HTTP_404_NOT_FOUND)
        tx.category_id = cat.id

    tx.external_hash = compute_external_hash(
        tx.tx_date, tx.amount_paise, tx.transaction_type, tx.description, tx.account_id
    )
    db.commit()
    db.refresh(tx)
    return serialize_transactions(db, [tx])[0]


def delete_transaction(db: Session, user_id: str, tx_id: str) -> None:
    tx = db.get(Transaction, tx_id)
    if tx is None or tx.user_id != user_id:
        raise AppError("not_found", "Transaction not found.", status.HTTP_404_NOT_FOUND)
    db.delete(tx)
    db.commit()


def list_transactions(
    db: Session,
    *,
    user_id: str,
    search: str | None = None,
    transaction_type: str | None = None,
    category_id: str | None = None,
    account_id: str | None = None,
    payment_method: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    min_amount_paise: int | None = None,
    max_amount_paise: int | None = None,
    page: int = 1,
    page_size: int = 50,
) -> TransactionListResponse:
    stmt = select(Transaction).where(Transaction.user_id == user_id, Transaction.status == "posted")

    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Transaction.description.ilike(like), Transaction.notes.ilike(like)))
    if transaction_type:
        stmt = stmt.where(Transaction.transaction_type == transaction_type)
    if category_id:
        split_tx_ids = select(TransactionSplit.transaction_id).where(
            TransactionSplit.category_id == category_id
        )
        stmt = stmt.where(or_(Transaction.category_id == category_id, Transaction.id.in_(split_tx_ids)))
    if account_id:
        stmt = stmt.where(
            or_(Transaction.account_id == account_id, Transaction.to_account_id == account_id)
        )
    if payment_method:
        stmt = stmt.where(Transaction.payment_method == payment_method)
    if start_date:
        stmt = stmt.where(Transaction.tx_date >= start_date)
    if end_date:
        stmt = stmt.where(Transaction.tx_date <= end_date)
    if min_amount_paise is not None:
        stmt = stmt.where(Transaction.amount_paise >= min_amount_paise)
    if max_amount_paise is not None:
        stmt = stmt.where(Transaction.amount_paise <= max_amount_paise)

    all_matching = list(
        db.execute(stmt.order_by(desc(Transaction.tx_date), desc(Transaction.occurred_at)))
        .scalars()
        .all()
    )
    deltas = compute_monthly_tx_deltas(all_matching)
    total = len(all_matching)
    offset = max(0, (page - 1) * page_size)
    page_rows = all_matching[offset : offset + page_size]

    return TransactionListResponse(
        items=serialize_transactions(db, page_rows),
        total=total,
        page=page,
        page_size=page_size,
        summary_income_paise=deltas["income_paise"],
        summary_expense_paise=deltas["expense_paise"],
        summary_investment_paise=deltas["investment_paise"],
        summary_transfer_paise=deltas["transfer_paise"],
    )


def quick_suggest(
    db: Session, user_id: str, description: str, transaction_type: str
) -> QuickSuggestResponse:
    """Offline keyword/alias suggestion engine + remembered last-used account/payment method."""
    group = "income" if transaction_type == "income" else (
        "investment" if transaction_type == "investment" else "expense"
    )
    norm_desc = normalize_text(description)
    categories = list(
        db.execute(
            select(Category).where(
                Category.user_id == user_id,
                Category.group_type == group,
                Category.is_archived.is_(False),
                Category.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )
    cat_by_id = {c.id: c for c in categories}

    matched_cat: Category | None = None
    matched_alias: str | None = None

    if norm_desc:
        aliases = list(db.execute(select(CategoryAlias)).scalars().all())
        # Prefer exact match, then longest substring match
        best_score = 0
        for al in aliases:
            cat = cat_by_id.get(al.category_id)
            if cat is None:
                continue
            na = al.normalized_alias
            if na == norm_desc:
                matched_cat, matched_alias, best_score = cat, al.alias, 10_000
                break
            if na in norm_desc and len(na) > best_score:
                matched_cat, matched_alias, best_score = cat, al.alias, len(na)

        if matched_cat is None:
            for cat in categories:
                if cat.normalized_name in norm_desc or norm_desc in cat.normalized_name:
                    matched_cat = cat
                    matched_alias = cat.name
                    break

    # Top used categories in this group
    top_rows = db.execute(
        select(Transaction.category_id, func.count(Transaction.id).label("cnt"))
        .where(Transaction.user_id == user_id, Transaction.category_id.is_not(None))
        .group_by(Transaction.category_id)
        .order_by(desc("cnt"))
        .limit(10)
    ).all()
    top_cats: list[dict[str, str]] = []
    for cid, _cnt in top_rows:
        c = cat_by_id.get(cid)
        if c:
            top_cats.append({"id": c.id, "name": c.name, "color": c.color})
        if len(top_cats) >= 5:
            break

    app_settings = db.execute(
        select(AppSettings).where(AppSettings.user_id == user_id)
    ).scalar_one_or_none()
    return QuickSuggestResponse(
        suggested_category_id=matched_cat.id if matched_cat else None,
        suggested_category_name=matched_cat.name if matched_cat else None,
        matched_alias=matched_alias,
        last_used_account_id=app_settings.last_used_account_id if app_settings else None,
        last_used_payment_method=app_settings.last_used_payment_method if app_settings else None,
        top_categories=top_cats,
    )
