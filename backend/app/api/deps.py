"""Shared FastAPI dependencies for authentication and CSRF verification."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import CSRF_HEADER_NAME, SESSION_COOKIE_NAME, verify_csrf_token
from app.database.session import get_db
from app.models.user import User, UserSession
from app.services.auth_service import resolve_active_session


@dataclass(frozen=True)
class AuthContext:
    session: UserSession
    user: User


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Require an active authenticated session cookie."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    resolved = resolve_active_session(db, settings, raw_token)
    if resolved is None:
        raise AppError(
            code="unauthorized",
            message="Authentication required. Please sign in.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    session_row, user = resolved
    return AuthContext(session=session_row, user=user)


def require_csrf(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
) -> AuthContext:
    """Require both an active session and a valid X-CSRF-Token header."""
    provided = request.headers.get(CSRF_HEADER_NAME)
    if not verify_csrf_token(auth.session.csrf_token, provided):
        raise AppError(
            code="csrf_invalid",
            message="Invalid or missing CSRF token.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return auth
