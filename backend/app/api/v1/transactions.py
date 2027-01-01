"""Transactions REST API endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.exceptions import AppError
from app.core.money import to_paise
from app.database.session import get_db
from app.models.transaction import Transaction
from app.schemas.transaction import (
    QuickSuggestRequest,
    QuickSuggestResponse,
    TransactionCreate,
    TransactionListResponse,
    TransactionOut,
    TransactionUpdate,
)
from app.services import transaction_service

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionListResponse)
def list_transactions(
    search: str | None = Query(default=None),
    transaction_type: Literal["expense", "income", "transfer", "refund", "reimbursement", "investment"] | None = Query(default=None),
    category_id: str | None = Query(default=None),
    account_id: str | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    min_amount: str | None = Query(default=None),
    max_amount: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TransactionListResponse:
    min_p = to_paise(min_amount) if min_amount else None
    max_p = to_paise(max_amount) if max_amount else None
    return transaction_service.list_transactions(
        db,
        user_id=auth.user.id,
        search=search,
        transaction_type=transaction_type,
        category_id=category_id,
        account_id=account_id,
        payment_method=payment_method,
        start_date=start_date,
        end_date=end_date,
        min_amount_paise=min_p,
        max_amount_paise=max_p,
        page=page,
        page_size=page_size,
    )


@router.post("/quick-suggest", response_model=QuickSuggestResponse)
def quick_suggest(
    payload: QuickSuggestRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> QuickSuggestResponse:
    return transaction_service.quick_suggest(
        db, auth.user.id, payload.description, payload.transaction_type
    )


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TransactionOut:
    return transaction_service.create_transaction(db, auth.user.id, payload)


@router.get("/{tx_id}", response_model=TransactionOut)
def get_transaction(
    tx_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TransactionOut:
    tx = db.get(Transaction, tx_id)
    if tx is None or tx.user_id != auth.user.id:
        raise AppError("not_found", "Transaction not found.", status.HTTP_404_NOT_FOUND)
    return transaction_service.serialize_transactions(db, [tx])[0]


@router.put("/{tx_id}", response_model=TransactionOut)
def update_transaction(
    tx_id: str,
    payload: TransactionUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TransactionOut:
    return transaction_service.update_transaction(db, auth.user.id, tx_id, payload)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    tx_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    transaction_service.delete_transaction(db, auth.user.id, tx_id)
