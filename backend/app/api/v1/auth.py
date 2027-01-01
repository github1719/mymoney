"""Authentication, PIN unlock, password change, and session management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app import __version__
from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import (
    SESSION_COOKIE_NAME,
    get_client_ip,
    is_remote_request,
    login_rate_limiter,
    should_use_secure_cookie,
)
from app.database.session import get_db
from app.models.user import UserSession
from app.schemas.auth import (
    AuthMeResponse,
    AuthStatusResponse,
    AuthUserInfo,
    ChangePasswordRequest,
    ConfigurePinRequest,
    LoginRequest,
    MessageResponse,
    PinLoginRequest,
    SessionInfo,
    SetupRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(
    response: Response,
    request: Request,
    settings: Settings,
    raw_token: str,
) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        secure=should_use_secure_cookie(request, settings),
        path="/",
        max_age=settings.session_max_hours * 3600,
    )


def _clear_session_cookie(response: Response, request: Request, settings: Settings) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        secure=should_use_secure_cookie(request, settings),
        path="/",
    )


def _serialize_session(row: UserSession, current_id: str | None = None) -> SessionInfo:
    return SessionInfo(
        id=row.id,
        device_label=row.device_label,
        ip_address=row.ip_address,
        is_remote=row.is_remote,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
        expires_at=row.expires_at,
        is_current=(row.id == current_id),
    )


def _serialize_me(session_row: UserSession, user) -> AuthMeResponse:
    return AuthMeResponse(
        user=AuthUserInfo(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            pin_enabled=user.pin_enabled,
            created_at=user.created_at,
        ),
        csrf_token=session_row.csrf_token,
        session=_serialize_session(session_row, current_id=session_row.id),
    )


def _enforce_rate_limit(request: Request, settings: Settings, scope: str) -> None:
    ip = get_client_ip(request, settings)
    allowed, retry_after = login_rate_limiter.check_and_record(f"{scope}:{ip}")
    if not allowed:
        raise AppError(
            code="rate_limited",
            message=f"Too many attempts. Please wait {retry_after} seconds.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": retry_after},
        )


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthStatusResponse:
    initialized = auth_service.is_initialized(db)
    pin_users_count = 0
    if initialized:
        from sqlalchemy import func, select
        from app.models.user import User

        pin_users_count = db.execute(
            select(func.count(User.id)).where(User.pin_enabled.is_(True), User.pin_hash.is_not(None))
        ).scalar_one()
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    active = auth_service.resolve_active_session(db, settings, raw_token)
    return AuthStatusResponse(
        initialized=initialized,
        authenticated=active is not None,
        allow_registration=settings.allow_registration,
        pin_enabled=pin_users_count > 0,
        is_remote=is_remote_request(request, settings),
        app_name=settings.app_name,
        version=__version__,
    )


@router.post("/register", response_model=AuthMeResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: SetupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    if not settings.allow_registration:
        raise AppError(
            code="registration_disabled",
            message="New user sign-ups are currently disabled.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _enforce_rate_limit(request, settings, "register")
    user, session_row, raw_token = auth_service.register_user(
        db,
        settings,
        username=payload.username,
        display_name=payload.display_name,
        password=payload.password,
        pin=payload.pin,
        device_label=request.headers.get("user-agent", "")[:100] or None,
        ip_address=get_client_ip(request, settings),
        is_remote=is_remote_request(request, settings),
    )
    _set_session_cookie(response, request, settings, raw_token)
    return _serialize_me(session_row, user)


@router.post("/setup", response_model=AuthMeResponse, status_code=status.HTTP_201_CREATED)
def setup(
    payload: SetupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    _enforce_rate_limit(request, settings, "setup")
    user, session_row, raw_token = auth_service.setup_owner(
        db,
        settings,
        username=payload.username,
        display_name=payload.display_name,
        password=payload.password,
        pin=payload.pin,
        device_label=request.headers.get("user-agent", "")[:100] or None,
        ip_address=get_client_ip(request, settings),
        is_remote=is_remote_request(request, settings),
    )
    _set_session_cookie(response, request, settings, raw_token)
    return _serialize_me(session_row, user)


@router.post("/login", response_model=AuthMeResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    _enforce_rate_limit(request, settings, "login")
    user, session_row, raw_token = auth_service.authenticate_with_password(
        db,
        settings,
        username=payload.username,
        password=payload.password,
        device_label=payload.device_label or (request.headers.get("user-agent", "")[:100] or None),
        ip_address=get_client_ip(request, settings),
        is_remote=is_remote_request(request, settings),
    )
    _set_session_cookie(response, request, settings, raw_token)
    return _serialize_me(session_row, user)


@router.post("/login/pin", response_model=AuthMeResponse)
def login_pin(
    payload: PinLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    _enforce_rate_limit(request, settings, "pin")
    user, session_row, raw_token = auth_service.authenticate_with_pin(
        db,
        settings,
        pin=payload.pin,
        username=payload.username,
        device_label=payload.device_label or (request.headers.get("user-agent", "")[:100] or None),
        ip_address=get_client_ip(request, settings),
        is_remote=is_remote_request(request, settings),
    )
    _set_session_cookie(response, request, settings, raw_token)
    return _serialize_me(session_row, user)


@router.get("/me", response_model=AuthMeResponse)
def get_me(auth: AuthContext = Depends(get_auth_context)) -> AuthMeResponse:
    return _serialize_me(auth.session, auth.user)


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    auth_service.revoke_session(db, auth.session)
    _clear_session_cookie(response, request, settings)
    return MessageResponse(message="Signed out successfully.")


@router.post("/logout-all", response_model=MessageResponse)
def logout_all(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    count = auth_service.revoke_all_sessions(db, auth.user.id)
    _clear_session_cookie(response, request, settings)
    return MessageResponse(message=f"Signed out of {count} session(s).")


@router.put("/password", response_model=MessageResponse)
def update_password(
    payload: ChangePasswordRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MessageResponse:
    revoked = auth_service.change_password(
        db,
        auth.user,
        auth.session.id,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return MessageResponse(
        message=f"Password updated. {revoked} other session(s) signed out."
    )


@router.put("/pin", response_model=AuthUserInfo)
def update_pin(
    payload: ConfigurePinRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AuthUserInfo:
    auth_service.configure_pin(
        db,
        auth.user,
        current_password=payload.current_password,
        enabled=payload.enabled,
        pin=payload.pin,
    )
    return AuthUserInfo(
        id=auth.user.id,
        username=auth.user.username,
        display_name=auth.user.display_name,
        pin_enabled=auth.user.pin_enabled,
        created_at=auth.user.created_at,
    )


@router.get("/sessions", response_model=list[SessionInfo])
def list_sessions(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[SessionInfo]:
    rows = auth_service.list_active_sessions(db, auth.user.id)
    return [_serialize_session(row, current_id=auth.session.id) for row in rows]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def revoke_session_by_id(
    session_id: str,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    target = db.get(UserSession, session_id)
    if target is None or target.user_id != auth.user.id or target.revoked_at is not None:
        raise AppError(
            code="not_found",
            message="Active session not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    auth_service.revoke_session(db, target)
    if target.id == auth.session.id:
        _clear_session_cookie(response, request, settings)
    return MessageResponse(message="Session revoked.")
