"""Account & Credit Card business logic with deterministic balance computation."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.money import to_paise
from app.database.types import utc_now_iso
from app.models.account import Account, CreditCard
from app.models.transaction import Transaction
from app.schemas.account import AccountCreate, AccountOut, AccountUpdate, CreditCardOut, TransferRequest
from app.services.balance_service import compute_account_balances


def _today_ist() -> str:
    return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d")


def _serialize(acc: Account, balance_paise: int) -> AccountOut:
    cc_out = None
    if acc.credit_card is not None:
        cc = acc.credit_card
        cc_out = CreditCardOut(
            credit_limit_paise=cc.credit_limit_paise,
            billing_cycle_day=cc.billing_cycle_day,
            due_day=cc.due_day,
            issuer=cc.issuer,
            network=cc.network,
            last4=cc.last4,
        )
    return AccountOut(
        id=acc.id,
        name=acc.name,
        account_type=acc.account_type,  # type: ignore[arg-type]
        institution=acc.institution,
        account_last4=acc.account_last4,
        opening_balance_paise=acc.opening_balance_paise,
        opening_balance_date=acc.opening_balance_date,
        current_balance_paise=balance_paise,
        is_liability=(acc.account_type == "credit_card"),
        is_archived=acc.is_archived,
        include_in_net_worth=acc.include_in_net_worth,
        icon=acc.icon,
        color=acc.color,
        sort_order=acc.sort_order,
        notes=acc.notes,
        credit_card=cc_out,
    )


def _get_owned_account(db: Session, user_id: str, account_id: str) -> Account:
    acc = db.get(Account, account_id)
    if acc is None or acc.user_id != user_id:
        raise AppError("not_found", "Account not found.", status.HTTP_404_NOT_FOUND)
    return acc


def list_accounts(db: Session, *, user_id: str, include_archived: bool = False) -> list[AccountOut]:
    stmt = (
        select(Account)
        .where(Account.user_id == user_id)
        .order_by(Account.sort_order.asc(), Account.name.asc())
    )
    if not include_archived:
        stmt = stmt.where(Account.is_archived.is_(False))
    accounts = list(db.execute(stmt).scalars().all())
    balances = compute_account_balances(db, user_id=user_id, include_archived=include_archived)
    return [_serialize(a, balances.get(a.id, a.opening_balance_paise)) for a in accounts]


def get_account(db: Session, user_id: str, account_id: str) -> AccountOut:
    acc = _get_owned_account(db, user_id, account_id)
    balances = compute_account_balances(db, user_id=user_id, include_archived=True)
    return _serialize(acc, balances.get(acc.id, acc.opening_balance_paise))


def create_account(db: Session, user_id: str, payload: AccountCreate) -> AccountOut:
    try:
        opening_paise = to_paise(payload.opening_balance)
    except (ValueError, TypeError) as exc:
        raise AppError("invalid_amount", str(exc), status.HTTP_400_BAD_REQUEST) from exc

    max_order = db.execute(
        select(func.coalesce(func.max(Account.sort_order), -1)).where(Account.user_id == user_id)
    ).scalar_one()
    acc = Account(
        user_id=user_id,
        name=payload.name.strip(),
        account_type=payload.account_type,
        institution=payload.institution.strip() if payload.institution else None,
        account_last4=payload.account_last4.strip() if payload.account_last4 else None,
        opening_balance_paise=opening_paise,
        opening_balance_date=payload.opening_balance_date or _today_ist(),
        include_in_net_worth=payload.include_in_net_worth,
        icon="credit-card" if payload.account_type == "credit_card" else payload.icon,
        color=payload.color,
        sort_order=int(max_order) + 1,
        notes=payload.notes,
    )
    db.add(acc)
    db.flush()

    if payload.account_type == "credit_card":
        meta = payload.credit_card
        limit_paise = 0
        if meta and meta.credit_limit:
            try:
                limit_paise = max(0, to_paise(meta.credit_limit))
            except (ValueError, TypeError) as exc:
                raise AppError("invalid_amount", str(exc), status.HTTP_400_BAD_REQUEST) from exc
        db.add(
            CreditCard(
                account_id=acc.id,
                credit_limit_paise=limit_paise,
                billing_cycle_day=meta.billing_cycle_day if meta else None,
                due_day=meta.due_day if meta else None,
                issuer=meta.issuer if meta else payload.institution,
                network=meta.network if meta else None,
                last4=meta.last4 if meta else payload.account_last4,
            )
        )

    db.commit()
    db.refresh(acc)
    return _serialize(acc, opening_paise)


def update_account(db: Session, user_id: str, account_id: str, payload: AccountUpdate) -> AccountOut:
    acc = _get_owned_account(db, user_id, account_id)

    if payload.name is not None:
        acc.name = payload.name.strip()
    if payload.institution is not None:
        acc.institution = payload.institution.strip() or None
    if payload.account_last4 is not None:
        acc.account_last4 = payload.account_last4.strip() or None
    if payload.opening_balance is not None:
        try:
            acc.opening_balance_paise = to_paise(payload.opening_balance)
        except (ValueError, TypeError) as exc:
            raise AppError("invalid_amount", str(exc), status.HTTP_400_BAD_REQUEST) from exc
    if payload.opening_balance_date is not None:
        acc.opening_balance_date = payload.opening_balance_date
    if payload.include_in_net_worth is not None:
        acc.include_in_net_worth = payload.include_in_net_worth
    if payload.icon is not None:
        acc.icon = payload.icon
    if payload.color is not None:
        acc.color = payload.color
    if payload.notes is not None:
        acc.notes = payload.notes

    if payload.credit_card is not None and acc.account_type == "credit_card":
        meta = payload.credit_card
        limit_paise = max(0, to_paise(meta.credit_limit)) if meta.credit_limit else 0
        if acc.credit_card is None:
            db.add(
                CreditCard(
                    account_id=acc.id,
                    credit_limit_paise=limit_paise,
                    billing_cycle_day=meta.billing_cycle_day,
                    due_day=meta.due_day,
                    issuer=meta.issuer,
                    network=meta.network,
                    last4=meta.last4,
                )
            )
        else:
            acc.credit_card.credit_limit_paise = limit_paise
            acc.credit_card.billing_cycle_day = meta.billing_cycle_day
            acc.credit_card.due_day = meta.due_day
            acc.credit_card.issuer = meta.issuer
            acc.credit_card.network = meta.network
            acc.credit_card.last4 = meta.last4

    db.commit()
    return get_account(db, user_id, account_id)


def set_archived(db: Session, user_id: str, account_id: str, archived: bool) -> AccountOut:
    acc = _get_owned_account(db, user_id, account_id)
    acc.is_archived = archived
    db.commit()
    return get_account(db, user_id, account_id)


def create_transfer(db: Session, user_id: str, payload: TransferRequest) -> Transaction:
    if payload.from_account_id == payload.to_account_id:
        raise AppError(
            "same_account_transfer",
            "Source and destination accounts must be different.",
            status.HTTP_400_BAD_REQUEST,
        )
    src = _get_owned_account(db, user_id, payload.from_account_id)
    dst = _get_owned_account(db, user_id, payload.to_account_id)

    try:
        amount_paise = to_paise(payload.amount)
    except (ValueError, TypeError) as exc:
        raise AppError("invalid_amount", str(exc), status.HTTP_400_BAD_REQUEST) from exc
    if amount_paise <= 0:
        raise AppError("invalid_amount", "Transfer amount must be greater than zero.", status.HTTP_400_BAD_REQUEST)

    if payload.idempotency_key:
        existing = db.execute(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    subtype = "cc_payment" if (payload.is_cc_payment or dst.account_type == "credit_card") else "account_transfer"
    tx = Transaction(
        user_id=user_id,
        transaction_type="transfer",
        transfer_subtype=subtype,
        amount_paise=amount_paise,
        tx_date=payload.tx_date,
        occurred_at=utc_now_iso(),
        description=payload.description.strip(),
        notes=payload.notes,
        payment_method=payload.payment_method,
        account_id=src.id,
        to_account_id=dst.id,
        idempotency_key=payload.idempotency_key,
        status="posted",
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx
