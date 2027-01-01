"""Accounts, credit cards, and transfers REST API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.database.session import get_db
from app.schemas.account import AccountCreate, AccountOut, AccountUpdate, TransferRequest
from app.schemas.transaction import TransactionListResponse, TransactionOut
from app.services import account_service, transaction_service

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
def get_accounts(
    include_archived: bool = Query(default=False),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[AccountOut]:
    return account_service.list_accounts(db, user_id=auth.user.id, include_archived=include_archived)


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AccountOut:
    return account_service.create_account(db, auth.user.id, payload)


@router.post("/transfer", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def transfer_funds(
    payload: TransferRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TransactionOut:
    tx = account_service.create_transfer(db, auth.user.id, payload)
    return transaction_service.serialize_transactions(db, [tx])[0]


@router.get("/{account_id}", response_model=AccountOut)
def get_account(
    account_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AccountOut:
    return account_service.get_account(db, auth.user.id, account_id)


@router.put("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: str,
    payload: AccountUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AccountOut:
    return account_service.update_account(db, auth.user.id, account_id, payload)


@router.post("/{account_id}/archive", response_model=AccountOut)
def archive_account(
    account_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AccountOut:
    return account_service.set_archived(db, auth.user.id, account_id, True)


@router.post("/{account_id}/restore", response_model=AccountOut)
def restore_account(
    account_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AccountOut:
    return account_service.set_archived(db, auth.user.id, account_id, False)


@router.get("/{account_id}/transactions", response_model=TransactionListResponse)
def get_account_transactions(
    account_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TransactionListResponse:
    account_service.get_account(db, auth.user.id, account_id)
    return transaction_service.list_transactions(
        db, user_id=auth.user.id, account_id=account_id, page=page, page_size=page_size
    )
