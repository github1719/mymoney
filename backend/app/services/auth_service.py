"""Authentication and server-side session lifecycle service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import (
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_pin,
    hash_session_token,
    verify_password,
    verify_pin,
)
from app.database.seed import seed_defaults
from app.database.types import utc_now, utc_now_iso
from app.models.settings import AppSettings
from app.models.user import User, UserSession

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 5


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _get_session_timeouts(
    db: Session, settings: Settings, is_remote: bool, user_id: str | None = None
) -> tuple[int, int]:
    app_settings = (
        db.execute(select(AppSettings).where(AppSettings.user_id == user_id)).scalar_one_or_none()
        if user_id
        else None
    )
    if app_settings is not None:
        idle = (
            app_settings.remote_session_idle_minutes
            if is_remote
            else app_settings.session_idle_minutes
        )
        max_hours = app_settings.session_max_hours
    else:
        idle = settings.remote_session_idle_minutes if is_remote else settings.session_idle_minutes
        max_hours = settings.session_max_hours
    return max(5, idle), max(1, max_hours)


def is_initialized(db: Session) -> bool:
    """Return True if an owner account has been created."""
    count = db.execute(select(func.count(User.id))).scalar_one()
    return count > 0


def get_primary_user(db: Session) -> User | None:
    """Return the owner user record if initialized."""
    return db.execute(select(User).order_by(User.created_at.asc())).scalars().first()


def _check_not_locked(user: User) -> None:
    locked_until = _parse_iso(user.locked_until)
    now = utc_now()
    if locked_until and locked_until > now:
        remaining = max(1, int((locked_until - now).total_seconds()))
        raise AppError(
            code="account_locked",
            message=f"Too many failed attempts. Try again in {remaining} seconds.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": remaining},
        )


def _record_failed_attempt(db: Session, user: User) -> None:
    user.failed_attempts += 1
    if user.failed_attempts >= MAX_FAILED_ATTEMPTS:
        user.locked_until = (utc_now() + timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
    db.commit()


def _reset_failed_attempts(user: User) -> None:
    user.failed_attempts = 0
    user.locked_until = None


def create_session(
    db: Session,
    user: User,
    settings: Settings,
    *,
    device_label: str | None,
    ip_address: str,
    is_remote: bool,
) -> tuple[UserSession, str]:
    """Create a persisted session row and return (session_row, raw_cookie_token)."""
    raw_token = generate_session_token()
    token_hash = hash_session_token(raw_token)
    csrf_token = generate_csrf_token()
    now = utc_now()
    _idle_minutes, max_hours = _get_session_timeouts(db, settings, is_remote, user_id=user.id)
    expires_at = (now + timedelta(hours=max_hours)).isoformat()

    session_row = UserSession(
        user_id=user.id,
        token_hash=token_hash,
        csrf_token=csrf_token,
        device_label=(device_label or ("Remote Browser" if is_remote else "Local Browser"))[:120],
        ip_address=ip_address[:64],
        is_remote=is_remote,
        created_at=now.isoformat(),
        last_seen_at=now.isoformat(),
        expires_at=expires_at,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return session_row, raw_token


def register_user(
    db: Session,
    settings: Settings,
    *,
    username: str,
    display_name: str,
    password: str,
    pin: str | None,
    device_label: str | None,
    ip_address: str,
    is_remote: bool,
) -> tuple[User, UserSession, str]:
    """Register a new user with isolated default categories/settings and start a session."""
    norm_username = username.strip().lower()
    existing = db.execute(select(User).where(User.username == norm_username)).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            code="duplicate_username",
            message="That username is already taken.",
            status_code=status.HTTP_409_CONFLICT,
        )

    user = User(
        username=norm_username,
        display_name=display_name.strip(),
        password_hash=hash_password(password),
        pin_hash=hash_pin(pin) if pin else None,
        pin_enabled=bool(pin),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    seed_defaults(db, user_id=user.id)

    session_row, raw_token = create_session(
        db,
        user,
        settings,
        device_label=device_label,
        ip_address=ip_address,
        is_remote=is_remote,
    )
    return user, session_row, raw_token


def setup_owner(
    db: Session,
    settings: Settings,
    *,
    username: str,
    display_name: str,
    password: str,
    pin: str | None,
    device_label: str | None,
    ip_address: str,
    is_remote: bool,
) -> tuple[User, UserSession, str]:
    """Perform first-run owner account setup and start an authenticated session."""
    if is_initialized(db):
        raise AppError(
            code="already_initialized",
            message="MyMoney is already configured. Please sign in or sign up.",
            status_code=status.HTTP_409_CONFLICT,
        )

    return register_user(
        db,
        settings,
        username=username,
        display_name=display_name,
        password=password,
        pin=pin,
        device_label=device_label,
        ip_address=ip_address,
        is_remote=is_remote,
    )


def authenticate_with_password(
    db: Session,
    settings: Settings,
    *,
    username: str,
    password: str,
    device_label: str | None,
    ip_address: str,
    is_remote: bool,
) -> tuple[User, UserSession, str]:
    """Verify username/password with lockout tracking and issue a session."""
    normalized_username = username.strip().lower()
    user = db.execute(
        select(User).where(User.username == normalized_username)
    ).scalar_one_or_none()

    if user is None:
        # Constant-feeling dummy check would be extra polish; keep response generic.
        raise AppError(
            code="invalid_credentials",
            message="Invalid username or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    _check_not_locked(user)

    is_valid, needs_rehash = verify_password(user.password_hash, password)
    if not is_valid:
        _record_failed_attempt(db, user)
        raise AppError(
            code="invalid_credentials",
            message="Invalid username or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    _reset_failed_attempts(user)
    if needs_rehash:
        user.password_hash = hash_password(password)
    db.commit()

    session_row, raw_token = create_session(
        db,
        user,
        settings,
        device_label=device_label,
        ip_address=ip_address,
        is_remote=is_remote,
    )
    return user, session_row, raw_token


def authenticate_with_pin(
    db: Session,
    settings: Settings,
    *,
    pin: str,
    username: str | None = None,
    device_label: str | None,
    ip_address: str,
    is_remote: bool,
) -> tuple[User, UserSession, str]:
    """Verify user PIN when enabled and issue a session."""
    if username and username.strip():
        user = db.execute(
            select(User).where(User.username == username.strip().lower())
        ).scalar_one_or_none()
    else:
        pin_users = list(
            db.execute(select(User).where(User.pin_enabled.is_(True), User.pin_hash.is_not(None)))
            .scalars()
            .all()
        )
        if len(pin_users) > 1:
            raise AppError(
                code="username_required",
                message="Please enter your username to unlock with PIN.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        user = pin_users[0] if pin_users else None

    if user is None or not user.pin_enabled or not user.pin_hash:
        raise AppError(
            code="pin_not_enabled",
            message="Quick PIN login is not enabled for this account.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    _check_not_locked(user)

    if not verify_pin(user.pin_hash, pin):
        _record_failed_attempt(db, user)
        raise AppError(
            code="invalid_pin",
            message="Incorrect PIN.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    _reset_failed_attempts(user)
    db.commit()

    session_row, raw_token = create_session(
        db,
        user,
        settings,
        device_label=device_label,
        ip_address=ip_address,
        is_remote=is_remote,
    )
    return user, session_row, raw_token


def resolve_active_session(
    db: Session, settings: Settings, raw_token: str | None
) -> tuple[UserSession, User] | None:
    """Validate opaque cookie token against DB, enforcing idle and absolute expiration."""
    if not raw_token:
        return None

    token_hash = hash_session_token(raw_token)
    session_row = db.execute(
        select(UserSession).where(
            UserSession.token_hash == token_hash,
            UserSession.revoked_at.is_(None),
        )
    ).scalar_one_or_none()
    if session_row is None:
        return None

    now = utc_now()
    expires_at = _parse_iso(session_row.expires_at)
    last_seen = _parse_iso(session_row.last_seen_at)
    idle_minutes, _max_hours = _get_session_timeouts(
        db, settings, session_row.is_remote, user_id=session_row.user_id
    )

    if expires_at and now >= expires_at:
        session_row.revoked_at = now.isoformat()
        db.commit()
        return None

    if last_seen and now >= last_seen + timedelta(minutes=idle_minutes):
        session_row.revoked_at = now.isoformat()
        db.commit()
        return None

    user = db.get(User, session_row.user_id)
    if user is None:
        return None

    # Refresh sliding idle timestamp at most once per 30 seconds to minimize SQLite writes.
    if last_seen is None or (now - last_seen).total_seconds() >= 30:
        session_row.last_seen_at = now.isoformat()
        db.commit()

    return session_row, user


def revoke_session(db: Session, session_row: UserSession) -> None:
    session_row.revoked_at = utc_now_iso()
    db.commit()


def revoke_all_sessions(
    db: Session, user_id: str, *, except_session_id: str | None = None
) -> int:
    now_iso = utc_now_iso()
    rows = (
        db.execute(
            select(UserSession).where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    revoked = 0
    for row in rows:
        if except_session_id and row.id == except_session_id:
            continue
        row.revoked_at = now_iso
        revoked += 1
    db.commit()
    return revoked


def list_active_sessions(db: Session, user_id: str) -> list[UserSession]:
    now_iso = utc_now_iso()
    return list(
        db.execute(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now_iso,
            )
            .order_by(UserSession.last_seen_at.desc())
        )
        .scalars()
        .all()
    )


def change_password(
    db: Session,
    user: User,
    current_session_id: str,
    *,
    current_password: str,
    new_password: str,
) -> int:
    is_valid, _ = verify_password(user.password_hash, current_password)
    if not is_valid:
        raise AppError(
            code="invalid_password",
            message="Current password is incorrect.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if current_password == new_password:
        raise AppError(
            code="password_unchanged",
            message="New password must be different from the current password.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    user.password_hash = hash_password(new_password)
    _reset_failed_attempts(user)
    db.commit()
    return revoke_all_sessions(db, user.id, except_session_id=current_session_id)


def configure_pin(
    db: Session,
    user: User,
    *,
    current_password: str,
    enabled: bool,
    pin: str | None,
) -> None:
    is_valid, _ = verify_password(user.password_hash, current_password)
    if not is_valid:
        raise AppError(
            code="invalid_password",
            message="Current password is incorrect.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if enabled:
        if not pin:
            raise AppError(
                code="pin_required",
                message="Please provide a 4 to 6 digit PIN.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        user.pin_hash = hash_pin(pin)
        user.pin_enabled = True
    else:
        user.pin_hash = None
        user.pin_enabled = False
    db.commit()
