"""Public health endpoint (no sensitive financial data exposed)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.core.config import get_settings
from app.database.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Verify server liveness and SQLite database connectivity."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1")).scalar_one()
        db_status = "ok"
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "degraded",
                "app": settings.app_name,
                "version": __version__,
                "database": "error",
            },
        )

    return {
        "status": "ok",
        "app": settings.app_name,
        "version": __version__,
        "database": db_status,
        "currency": settings.default_currency,
    }
