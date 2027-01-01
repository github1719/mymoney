"""Investments REST API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.database.session import get_db
from app.schemas.investment import (
    InvestmentCreate,
    InvestmentOut,
    InvestmentPortfolioSummary,
    InvestmentTxCreate,
    InvestmentTxOut,
    InvestmentUpdate,
    ValuationUpdate,
)
from app.services import investment_service

router = APIRouter(prefix="/investments", tags=["investments"])


@router.get("/summary", response_model=InvestmentPortfolioSummary)
def get_summary(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> InvestmentPortfolioSummary:
    return investment_service.portfolio_summary(db, auth.user.id)


@router.get("", response_model=list[InvestmentOut])
def get_investments(
    include_archived: bool = Query(default=False),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[InvestmentOut]:
    return investment_service.list_investments(db, user_id=auth.user.id, include_archived=include_archived)


@router.post("", response_model=InvestmentOut, status_code=status.HTTP_201_CREATED)
def create_investment(
    payload: InvestmentCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentOut:
    return investment_service.create_investment(db, auth.user.id, payload)


@router.put("/{inv_id}", response_model=InvestmentOut)
def update_investment(
    inv_id: str,
    payload: InvestmentUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentOut:
    return investment_service.update_investment(db, auth.user.id, inv_id, payload)


@router.patch("/{inv_id}/valuation", response_model=InvestmentOut)
def update_valuation(
    inv_id: str,
    payload: ValuationUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentOut:
    return investment_service.update_valuation(db, auth.user.id, inv_id, payload)


@router.post("/{inv_id}/archive", response_model=InvestmentOut)
def archive_investment(
    inv_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentOut:
    return investment_service.set_archived(db, auth.user.id, inv_id, True)


@router.get("/{inv_id}/transactions", response_model=list[InvestmentTxOut])
def get_investment_txs(
    inv_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[InvestmentTxOut]:
    return investment_service.list_investment_transactions(db, auth.user.id, inv_id)


@router.post("/{inv_id}/transactions", response_model=InvestmentTxOut, status_code=status.HTTP_201_CREATED)
def create_investment_tx(
    inv_id: str,
    payload: InvestmentTxCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentTxOut:
    return investment_service.record_investment_tx(db, auth.user.id, inv_id, payload)


@router.delete("/transactions/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_investment_tx(
    tx_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    investment_service.delete_investment_tx(db, auth.user.id, tx_id)
