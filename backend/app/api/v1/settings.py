"""App settings and read-only LAN / Tailscale network info endpoints."""

from __future__ import annotations

import socket

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.settings import AppSettings

router = APIRouter(prefix="/settings", tags=["settings"])


class AppSettingsUpdate(BaseModel):
    theme: str | None = Field(default=None, pattern=r"^(system|light|dark)$")
    session_idle_minutes: int | None = Field(default=None, ge=5, le=240)
    remote_session_idle_minutes: int | None = Field(default=None, ge=5, le=120)
    session_max_hours: int | None = Field(default=None, ge=1, le=72)
    auto_backup_enabled: bool | None = None
    default_backup_dir: str | None = Field(default=None, max_length=512)


def _detect_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = str(info[4][0])
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.2)
        # No packet is sent for UDP connect; reads preferred local interface IP
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        sock.close()
        if not ip.startswith("127.") and ip not in ips:
            ips.insert(0, ip)
    except Exception:
        pass
    return ips


@router.get("")
def get_app_settings(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    row = db.execute(
        select(AppSettings).where(AppSettings.user_id == auth.user.id)
    ).scalar_one_or_none()
    if row is None:
        return {"currency_code": "INR", "currency_symbol": "₹", "timezone": "Asia/Kolkata", "theme": "system"}
    return {
        "currency_code": row.currency_code,
        "currency_symbol": row.currency_symbol,
        "timezone": row.timezone,
        "theme": row.theme,
        "session_idle_minutes": row.session_idle_minutes,
        "remote_session_idle_minutes": row.remote_session_idle_minutes,
        "session_max_hours": row.session_max_hours,
        "last_used_account_id": row.last_used_account_id,
        "last_used_payment_method": row.last_used_payment_method,
        "auto_backup_enabled": row.auto_backup_enabled,
        "default_backup_dir": row.default_backup_dir,
    }


@router.put("")
def update_app_settings(
    payload: AppSettingsUpdate,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    row = db.execute(
        select(AppSettings).where(AppSettings.user_id == auth.user.id)
    ).scalar_one_or_none()
    if row is None:
        row = AppSettings(user_id=auth.user.id)
        db.add(row)
    for field_name in [
        "theme",
        "session_idle_minutes",
        "remote_session_idle_minutes",
        "session_max_hours",
        "auto_backup_enabled",
        "default_backup_dir",
    ]:
        val = getattr(payload, field_name)
        if val is not None:
            setattr(row, field_name, val)
    db.commit()
    return get_app_settings(auth, db)


@router.get("/network-info")
def get_network_info(
    _auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> dict:
    lan_ips = _detect_lan_ips()
    return {
        "local_url": f"http://127.0.0.1:{settings.port}",
        "lan_ips": lan_ips,
        "lan_urls": [f"http://{ip}:{settings.port}" for ip in lan_ips],
        "tailscale_command": f"tailscale serve --bg http://127.0.0.1:{settings.port}",
        "lan_start_command": "scripts\\start.bat --lan",
    }
