"""Backup & restore API: JSON, AES-256-GCM encrypted backup, CSV, PDF, validation, safe restore."""

from __future__ import annotations

import csv
from datetime import datetime
import io
import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__
from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.config import Settings, get_settings
from app.core.crypto import decrypt_json_payload, encrypt_json_payload, sha256_bytes
from app.core.exceptions import AppError
from app.core.money import paise_to_str
from app.database.session import get_db
from app.database.types import utc_now_iso
from app.models.account import Account, CreditCard
from app.models.backup import BackupHistory
from app.models.budget import Budget
from app.models.category import Category, CategoryAlias
from app.models.investment import Investment, InvestmentTransaction
from app.models.net_worth import Asset, Liability, NetWorthSnapshot
from app.models.recurring import RecurringTransaction
from app.models.settings import AppSettings
from app.models.transaction import Transaction, TransactionSplit
from app.services.pdf_service import generate_monthly_pdf_report

BACKUP_FORMAT_VERSION = 1
BACKUP_SCHEMA_VERSION = "e4abf047eec2"

# Ordered safely for foreign key deletion/insertion
EXPORT_TABLES = [
    ("categories", Category),
    ("category_aliases", CategoryAlias),
    ("accounts", Account),
    ("app_settings", AppSettings),
    ("credit_cards", CreditCard),
    ("investments", Investment),
    ("recurring_transactions", RecurringTransaction),
    ("transactions", Transaction),
    ("transaction_splits", TransactionSplit),
    ("investment_transactions", InvestmentTransaction),
    ("budgets", Budget),
    ("assets", Asset),
    ("liabilities", Liability),
    ("net_worth_snapshots", NetWorthSnapshot),
]


def _row_to_dict(obj: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for col in obj.__table__.columns:
        val = getattr(obj, col.name)
        if val is not None and not isinstance(val, (str, int, float, bool)):
            val = str(val)
        out[col.name] = val
    return out


def build_json_snapshot(db: Session, user_id: str) -> dict[str, Any]:
    data: dict[str, list[dict[str, Any]]] = {}
    total_records = 0

    cat_ids = [
        c.id for c in db.execute(select(Category).where(Category.user_id == user_id)).scalars().all()
    ]
    acc_ids = [
        a.id for a in db.execute(select(Account).where(Account.user_id == user_id)).scalars().all()
    ]
    tx_ids = [
        t.id for t in db.execute(select(Transaction).where(Transaction.user_id == user_id)).scalars().all()
    ]
    inv_ids = [
        i.id for i in db.execute(select(Investment).where(Investment.user_id == user_id)).scalars().all()
    ]

    for table_name, model in EXPORT_TABLES:
        if hasattr(model, "user_id"):
            stmt = select(model).where(model.user_id == user_id)
        elif model is CategoryAlias:
            stmt = select(model).where(CategoryAlias.category_id.in_(cat_ids)) if cat_ids else None
        elif model is CreditCard:
            stmt = select(model).where(CreditCard.account_id.in_(acc_ids)) if acc_ids else None
        elif model is TransactionSplit:
            stmt = select(model).where(TransactionSplit.transaction_id.in_(tx_ids)) if tx_ids else None
        elif model is InvestmentTransaction:
            stmt = (
                select(model).where(InvestmentTransaction.investment_id.in_(inv_ids))
                if inv_ids
                else None
            )
        else:
            stmt = select(model)
        rows = [_row_to_dict(r) for r in db.execute(stmt).scalars().all()] if stmt is not None else []
        data[table_name] = rows
        total_records += len(rows)
    return {
        "format": "mymoney_backup",
        "format_version": BACKUP_FORMAT_VERSION,
        "schema_version": BACKUP_SCHEMA_VERSION,
        "app_version": __version__,
        "exported_at": utc_now_iso(),
        "record_count": total_records,
        "data": data,
    }


def _record_backup_history(
    db: Session,
    *,
    user_id: str,
    backup_type: str,
    file_name: str,
    file_path: str | None,
    checksum: str | None,
    is_encrypted: bool,
    record_count: int,
) -> BackupHistory:
    row = BackupHistory(
        user_id=user_id,
        backup_type=backup_type,
        file_name=file_name,
        file_path=file_path,
        schema_version=BACKUP_SCHEMA_VERSION,
        app_version=__version__,
        sha256_checksum=checksum,
        is_encrypted=is_encrypted,
        record_count=record_count,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _write_local_backup(settings: Settings, file_name: str, content: bytes, target_dir: str | None = None) -> Path:
    base_dir = Path(target_dir).resolve() if target_dir else settings.resolved_backup_dir
    base_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file_name).name  # strip any directory traversal components
    dest = (base_dir / safe_name).resolve()
    if not dest.is_relative_to(base_dir):
        raise AppError("invalid_path", "Invalid backup file path.", status.HTTP_400_BAD_REQUEST)
    dest.write_bytes(content)
    return dest


def _parse_and_validate_backup(raw_bytes: bytes, password: str | None) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise AppError("invalid_backup", "File is not valid UTF-8 JSON.", status.HTTP_400_BAD_REQUEST) from exc

    if isinstance(parsed, dict) and parsed.get("format") == "mymoney_encrypted_backup":
        try:
            parsed = decrypt_json_payload(parsed, password or "")
        except ValueError as exc:
            raise AppError("decrypt_failed", str(exc), status.HTTP_400_BAD_REQUEST) from exc

    if not isinstance(parsed, dict) or parsed.get("format") != "mymoney_backup":
        raise AppError("invalid_backup", "Unrecognized backup format.", status.HTTP_400_BAD_REQUEST)
    if "data" not in parsed or not isinstance(parsed["data"], dict):
        raise AppError("invalid_backup", "Backup payload missing 'data' section.", status.HTTP_400_BAD_REQUEST)
    return parsed


def _duplicate_summary(db: Session, user_id: str, backup_data: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    existing_tx_ids = set(
        db.execute(select(Transaction.id).where(Transaction.user_id == user_id)).scalars().all()
    )
    existing_tx_hashes = {
        h
        for h in db.execute(
            select(Transaction.external_hash).where(Transaction.user_id == user_id)
        )
        .scalars()
        .all()
        if h
    }
    tx_rows = backup_data.get("transactions", [])
    dup_by_id = sum(1 for t in tx_rows if t.get("id") in existing_tx_ids)
    dup_by_hash = sum(
        1
        for t in tx_rows
        if t.get("id") not in existing_tx_ids and t.get("external_hash") in existing_tx_hashes
    )
    return {"duplicate_tx_ids": dup_by_id, "duplicate_tx_hashes": dup_by_hash}


class ExportJsonRequest(BaseModel):
    encrypt_password: str | None = Field(default=None)
    save_to_local: bool = False
    target_dir: str | None = None


router = APIRouter(prefix="/backups", tags=["backups"])


@router.get("/history")
def get_backup_history(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.execute(
            select(BackupHistory)
            .where(BackupHistory.user_id == auth.user.id)
            .order_by(BackupHistory.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "backup_type": r.backup_type,
            "file_name": r.file_name,
            "file_path": r.file_path,
            "schema_version": r.schema_version,
            "app_version": r.app_version,
            "sha256_checksum": r.sha256_checksum,
            "is_encrypted": r.is_encrypted,
            "record_count": r.record_count,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/export/json")
def export_json_backup(
    payload: ExportJsonRequest = ExportJsonRequest(),
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    snapshot = build_json_snapshot(db, auth.user.id)
    is_enc = bool(payload.encrypt_password)
    if is_enc:
        try:
            body_obj = encrypt_json_payload(snapshot, payload.encrypt_password or "")
        except ValueError as exc:
            raise AppError("invalid_password", str(exc), status.HTTP_400_BAD_REQUEST) from exc
    else:
        body_obj = snapshot

    raw = json.dumps(body_obj, indent=2, ensure_ascii=False).encode("utf-8")
    stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d_%H%M%S")
    ext = "enc.json" if is_enc else "json"
    file_name = f"mymoney_backup_{stamp}.{ext}"
    saved_path: str | None = None
    if payload.save_to_local:
        dest = _write_local_backup(settings, file_name, raw, payload.target_dir)
        saved_path = str(dest)

    _record_backup_history(
        db,
        user_id=auth.user.id,
        backup_type="json_encrypted" if is_enc else "json",
        file_name=file_name,
        file_path=saved_path,
        checksum=sha256_bytes(raw),
        is_encrypted=is_enc,
        record_count=snapshot["record_count"],
    )
    return Response(
        content=raw,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"',
            "X-Backup-SHA256": sha256_bytes(raw),
        },
    )


@router.post("/export/csv")
def export_csv_transactions(
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    uid = auth.user.id
    cats = {c.id: c.name for c in db.execute(select(Category).where(Category.user_id == uid)).scalars().all()}
    accs = {a.id: a.name for a in db.execute(select(Account).where(Account.user_id == uid)).scalars().all()}
    txs = (
        db.execute(
            select(Transaction)
            .where(Transaction.user_id == uid)
            .order_by(Transaction.tx_date.desc())
        )
        .scalars()
        .all()
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Date", "Type", "Transfer Subtype", "Amount (INR)", "Description", "Category", "Account", "To Account", "Payment Method", "Notes", "Status"]
    )
    for tx in txs:
        writer.writerow(
            [
                tx.tx_date,
                tx.transaction_type,
                tx.transfer_subtype or "",
                paise_to_str(tx.amount_paise),
                tx.description,
                cats.get(tx.category_id or "", "Split" if tx.is_split else ""),
                accs.get(tx.account_id, ""),
                accs.get(tx.to_account_id or "", ""),
                tx.payment_method,
                tx.notes or "",
                tx.status,
            ]
        )
    content = buf.getvalue().encode("utf-8-sig")
    stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d_%H%M%S")
    file_name = f"mymoney_transactions_{stamp}.csv"
    _record_backup_history(
        db,
        user_id=uid,
        backup_type="csv",
        file_name=file_name,
        file_path=None,
        checksum=sha256_bytes(content),
        is_encrypted=False,
        record_count=len(txs),
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.post("/export/pdf")
def export_pdf_report(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    pdf_bytes = generate_monthly_pdf_report(db, year, month, user_id=auth.user.id)
    file_name = f"mymoney_report_{year:04d}_{month:02d}.pdf"
    _record_backup_history(
        db,
        user_id=auth.user.id,
        backup_type="pdf",
        file_name=file_name,
        file_path=None,
        checksum=sha256_bytes(pdf_bytes),
        is_encrypted=False,
        record_count=0,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.post("/validate")
async def validate_backup_file(
    file: UploadFile = File(...),
    password: str | None = Form(default=None),
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    raw = await file.read()
    if len(raw) > 50 * 1024 * 1024:
        raise AppError("file_too_large", "Backup file exceeds 50 MB limit.", status.HTTP_400_BAD_REQUEST)
    parsed = _parse_and_validate_backup(raw, password)
    data_map = parsed["data"]
    counts = {name: len(data_map.get(name, [])) for name, _ in EXPORT_TABLES}
    dups = _duplicate_summary(db, auth.user.id, data_map)
    return {
        "valid": True,
        "format_version": parsed.get("format_version"),
        "schema_version": parsed.get("schema_version"),
        "exported_at": parsed.get("exported_at"),
        "record_count": parsed.get("record_count", sum(counts.values())),
        "table_counts": counts,
        "duplicates": dups,
    }


@router.post("/restore")
async def restore_backup_file(
    file: UploadFile = File(...),
    confirm: bool = Form(default=False),
    password: str | None = Form(default=None),
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not confirm:
        raise AppError(
            "confirmation_required",
            "Explicit confirmation is required before overwriting existing financial data.",
            status.HTTP_400_BAD_REQUEST,
        )
    uid = auth.user.id
    raw = await file.read()
    parsed = _parse_and_validate_backup(raw, password)
    data_map = parsed["data"]

    # Mandatory automatic pre-restore safety backup saved locally BEFORE touching DB
    pre_snap = build_json_snapshot(db, uid)
    pre_bytes = json.dumps(pre_snap, indent=2, ensure_ascii=False).encode("utf-8")
    stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d_%H%M%S")
    pre_file = f"pre_restore_snapshot_{stamp}.json"
    pre_dest = _write_local_backup(settings, pre_file, pre_bytes)
    _record_backup_history(
        db,
        user_id=uid,
        backup_type="pre_restore",
        file_name=pre_file,
        file_path=str(pre_dest),
        checksum=sha256_bytes(pre_bytes),
        is_encrypted=False,
        record_count=pre_snap["record_count"],
    )

    # Atomic replace scoped strictly to current user's rows
    cat_ids = [c.id for c in db.execute(select(Category).where(Category.user_id == uid)).scalars().all()]
    acc_ids = [a.id for a in db.execute(select(Account).where(Account.user_id == uid)).scalars().all()]
    tx_ids = [t.id for t in db.execute(select(Transaction).where(Transaction.user_id == uid)).scalars().all()]
    inv_ids = [i.id for i in db.execute(select(Investment).where(Investment.user_id == uid)).scalars().all()]

    try:
        for _name, model in reversed(EXPORT_TABLES):
            if hasattr(model, "user_id"):
                db.query(model).filter(model.user_id == uid).delete(synchronize_session=False)
            elif model is CategoryAlias and cat_ids:
                db.query(CategoryAlias).filter(CategoryAlias.category_id.in_(cat_ids)).delete(synchronize_session=False)
            elif model is CreditCard and acc_ids:
                db.query(CreditCard).filter(CreditCard.account_id.in_(acc_ids)).delete(synchronize_session=False)
            elif model is TransactionSplit and tx_ids:
                db.query(TransactionSplit).filter(TransactionSplit.transaction_id.in_(tx_ids)).delete(synchronize_session=False)
            elif model is InvestmentTransaction and inv_ids:
                db.query(InvestmentTransaction).filter(InvestmentTransaction.investment_id.in_(inv_ids)).delete(synchronize_session=False)
        db.flush()

        inserted = 0
        for name, model in EXPORT_TABLES:
            allowed_cols = {c.name for c in model.__table__.columns}
            for row_dict in data_map.get(name, []):
                clean = {k: v for k, v in row_dict.items() if k in allowed_cols}
                if hasattr(model, "user_id"):
                    clean["user_id"] = uid
                if model is AppSettings:
                    clean.pop("id", None)
                db.add(model(**clean))
                inserted += 1
            db.flush()
        db.commit()
    except Exception as exc:
        db.rollback()
        raise AppError(
            "restore_failed",
            "Restore failed; existing data was rolled back safely.",
            status.HTTP_400_BAD_REQUEST,
        ) from exc

    return {
        "restored": True,
        "inserted_records": inserted,
        "pre_restore_backup": str(pre_dest),
    }
