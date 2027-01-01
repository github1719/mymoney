"""Net Worth management API (assets, liabilities, exact formula, monthly snapshots)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.exceptions import AppError
from app.core.money import to_paise
from app.database.session import get_db
from app.database.types import utc_now_iso
from app.models.account import Account
from app.models.investment import Investment
from app.models.net_worth import Asset, Liability, NetWorthSnapshot
from app.services.balance_service import compute_account_balances

AssetType = Literal["property", "vehicle", "gold_physical", "receivable", "cash_reserve", "other"]
LiabilityType = Literal["home_loan", "car_loan", "personal_loan", "education_loan", "other"]


class AssetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=140)
    asset_type: AssetType = "other"
    current_value: str
    valuation_date: str | None = None
    notes: str | None = Field(default=None, max_length=500)


class AssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=140)
    asset_type: AssetType | None = None
    current_value: str | None = None
    valuation_date: str | None = None
    is_archived: bool | None = None
    notes: str | None = Field(default=None, max_length=500)


class LiabilityCreate(BaseModel):
    name: str = Field(min_length=1, max_length=140)
    liability_type: LiabilityType = "other"
    principal: str = "0"
    outstanding: str
    interest_rate_pct: str | None = None
    valuation_date: str | None = None
    notes: str | None = Field(default=None, max_length=500)


class LiabilityUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=140)
    liability_type: LiabilityType | None = None
    principal: str | None = None
    outstanding: str | None = None
    interest_rate_pct: str | None = None
    valuation_date: str | None = None
    is_archived: bool | None = None
    notes: str | None = Field(default=None, max_length=500)


def _today() -> str:
    return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d")


def compute_net_worth(db: Session, user_id: str) -> dict:
    """Compute Net Worth = Total Assets - Total Liabilities without double-counting."""
    accounts = list(
        db.execute(
            select(Account).where(
                Account.user_id == user_id,
                Account.is_archived.is_(False),
                Account.include_in_net_worth.is_(True),
            )
        )
        .scalars()
        .all()
    )
    balances = compute_account_balances(db, user_id=user_id, include_archived=False)
    assets_accounts = 0
    liabilities_cc = 0
    for acc in accounts:
        bal = balances.get(acc.id, acc.opening_balance_paise)
        if acc.account_type == "credit_card":
            liabilities_cc += max(0, bal)
            if bal < 0:
                assets_accounts += abs(bal)
        else:
            if bal >= 0:
                assets_accounts += bal
            else:
                liabilities_cc += abs(bal)

    holdings = list(
        db.execute(
            select(Investment).where(Investment.user_id == user_id, Investment.is_archived.is_(False))
        )
        .scalars()
        .all()
    )
    assets_investments = sum(
        (h.current_value_paise if h.current_value_paise is not None else h.invested_paise)
        for h in holdings
    )

    manual_assets = list(
        db.execute(
            select(Asset).where(
                Asset.user_id == user_id,
                Asset.is_archived.is_(False),
                Asset.linked_account_id.is_(None),
            )
        )
        .scalars()
        .all()
    )
    assets_manual = sum(a.current_value_paise for a in manual_assets)

    manual_liabs = list(
        db.execute(
            select(Liability).where(Liability.user_id == user_id, Liability.is_archived.is_(False))
        )
        .scalars()
        .all()
    )
    liabilities_manual = sum(l.outstanding_paise for l in manual_liabs)

    total_assets = assets_accounts + assets_investments + assets_manual
    total_liabilities = liabilities_cc + liabilities_manual
    return {
        "assets_accounts_paise": assets_accounts,
        "assets_investments_paise": assets_investments,
        "assets_manual_paise": assets_manual,
        "total_assets_paise": total_assets,
        "liabilities_cc_paise": liabilities_cc,
        "liabilities_manual_paise": liabilities_manual,
        "total_liabilities_paise": total_liabilities,
        "net_worth_paise": total_assets - total_liabilities,
    }


router = APIRouter(tags=["net-worth"])


@router.get("/net-worth/summary")
def get_net_worth_summary(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    return compute_net_worth(db, auth.user.id)


@router.get("/net-worth/history")
def get_net_worth_history(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.execute(
            select(NetWorthSnapshot)
            .where(NetWorthSnapshot.user_id == auth.user.id)
            .order_by(NetWorthSnapshot.snapshot_month.asc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "snapshot_month": r.snapshot_month,
            "total_assets_paise": r.assets_accounts_paise + r.assets_investments_paise + r.assets_manual_paise,
            "total_liabilities_paise": r.liabilities_cc_paise + r.liabilities_manual_paise,
            "assets_accounts_paise": r.assets_accounts_paise,
            "assets_investments_paise": r.assets_investments_paise,
            "assets_manual_paise": r.assets_manual_paise,
            "liabilities_cc_paise": r.liabilities_cc_paise,
            "liabilities_manual_paise": r.liabilities_manual_paise,
            "net_worth_paise": r.net_worth_paise,
            "captured_at": r.captured_at,
        }
        for r in rows
    ]


@router.post("/net-worth/snapshot")
def capture_snapshot(
    snapshot_month: str | None = None,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    month_key = snapshot_month or _today()[:7]
    nw = compute_net_worth(db, auth.user.id)
    existing = db.execute(
        select(NetWorthSnapshot).where(
            NetWorthSnapshot.user_id == auth.user.id,
            NetWorthSnapshot.snapshot_month == month_key,
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = NetWorthSnapshot(user_id=auth.user.id, snapshot_month=month_key)
        db.add(existing)
    existing.assets_accounts_paise = nw["assets_accounts_paise"]
    existing.assets_investments_paise = nw["assets_investments_paise"]
    existing.assets_manual_paise = nw["assets_manual_paise"]
    existing.liabilities_cc_paise = nw["liabilities_cc_paise"]
    existing.liabilities_manual_paise = nw["liabilities_manual_paise"]
    existing.net_worth_paise = nw["net_worth_paise"]
    existing.captured_at = utc_now_iso()
    db.commit()
    return {"snapshot_month": month_key, **nw}


@router.get("/assets")
def list_assets(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.execute(
        select(Asset).where(Asset.user_id == auth.user.id, Asset.is_archived.is_(False)).order_by(Asset.name.asc())
    ).scalars().all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "asset_type": a.asset_type,
            "current_value_paise": a.current_value_paise,
            "valuation_date": a.valuation_date,
            "notes": a.notes,
        }
        for a in rows
    ]


@router.post("/assets", status_code=status.HTTP_201_CREATED)
def create_asset(
    payload: AssetCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    val = to_paise(payload.current_value)
    if val < 0:
        raise AppError("invalid_amount", "Asset value cannot be negative.", status.HTTP_400_BAD_REQUEST)
    row = Asset(
        user_id=auth.user.id,
        name=payload.name.strip(),
        asset_type=payload.asset_type,
        current_value_paise=val,
        valuation_date=payload.valuation_date or _today(),
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "name": row.name,
        "asset_type": row.asset_type,
        "current_value_paise": row.current_value_paise,
        "valuation_date": row.valuation_date,
        "notes": row.notes,
    }


@router.put("/assets/{asset_id}")
def update_asset(
    asset_id: str,
    payload: AssetUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(Asset, asset_id)
    if row is None or row.user_id != auth.user.id:
        raise AppError("not_found", "Asset not found.", status.HTTP_404_NOT_FOUND)
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.asset_type is not None:
        row.asset_type = payload.asset_type
    if payload.current_value is not None:
        row.current_value_paise = max(0, to_paise(payload.current_value))
    if payload.valuation_date is not None:
        row.valuation_date = payload.valuation_date
    if payload.is_archived is not None:
        row.is_archived = payload.is_archived
    if payload.notes is not None:
        row.notes = payload.notes
    db.commit()
    return {"id": row.id, "name": row.name, "current_value_paise": row.current_value_paise}


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(
    asset_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    row = db.get(Asset, asset_id)
    if row is None or row.user_id != auth.user.id:
        raise AppError("not_found", "Asset not found.", status.HTTP_404_NOT_FOUND)
    db.delete(row)
    db.commit()


@router.get("/liabilities")
def list_liabilities(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.execute(
        select(Liability).where(Liability.user_id == auth.user.id, Liability.is_archived.is_(False)).order_by(Liability.name.asc())
    ).scalars().all()
    return [
        {
            "id": l.id,
            "name": l.name,
            "liability_type": l.liability_type,
            "principal_paise": l.principal_paise,
            "outstanding_paise": l.outstanding_paise,
            "interest_rate_bps": l.interest_rate_bps,
            "valuation_date": l.valuation_date,
            "notes": l.notes,
        }
        for l in rows
    ]


@router.post("/liabilities", status_code=status.HTTP_201_CREATED)
def create_liability(
    payload: LiabilityCreate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    principal = max(0, to_paise(payload.principal)) if payload.principal else 0
    outstanding = to_paise(payload.outstanding)
    if outstanding < 0:
        raise AppError("invalid_amount", "Outstanding balance cannot be negative.", status.HTTP_400_BAD_REQUEST)
    bps = to_paise(payload.interest_rate_pct) if payload.interest_rate_pct else None
    row = Liability(
        user_id=auth.user.id,
        name=payload.name.strip(),
        liability_type=payload.liability_type,
        principal_paise=principal,
        outstanding_paise=outstanding,
        interest_rate_bps=bps,
        valuation_date=payload.valuation_date or _today(),
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "name": row.name,
        "liability_type": row.liability_type,
        "principal_paise": row.principal_paise,
        "outstanding_paise": row.outstanding_paise,
        "interest_rate_bps": row.interest_rate_bps,
        "valuation_date": row.valuation_date,
        "notes": row.notes,
    }


@router.put("/liabilities/{liability_id}")
def update_liability(
    liability_id: str,
    payload: LiabilityUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(Liability, liability_id)
    if row is None or row.user_id != auth.user.id:
        raise AppError("not_found", "Liability not found.", status.HTTP_404_NOT_FOUND)
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.liability_type is not None:
        row.liability_type = payload.liability_type
    if payload.principal is not None:
        row.principal_paise = max(0, to_paise(payload.principal))
    if payload.outstanding is not None:
        row.outstanding_paise = max(0, to_paise(payload.outstanding))
    if payload.interest_rate_pct is not None:
        row.interest_rate_bps = to_paise(payload.interest_rate_pct) if payload.interest_rate_pct else None
    if payload.valuation_date is not None:
        row.valuation_date = payload.valuation_date
    if payload.is_archived is not None:
        row.is_archived = payload.is_archived
    if payload.notes is not None:
        row.notes = payload.notes
    db.commit()
    return {"id": row.id, "name": row.name, "outstanding_paise": row.outstanding_paise}


@router.delete("/liabilities/{liability_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_liability(
    liability_id: str,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    row = db.get(Liability, liability_id)
    if row is None or row.user_id != auth.user.id:
        raise AppError("not_found", "Liability not found.", status.HTTP_404_NOT_FOUND)
    db.delete(row)
    db.commit()
