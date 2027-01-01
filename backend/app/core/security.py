"""Cryptographic password/PIN hashing, session tokens, CSRF, and rate limiting."""

from __future__ import annotations

from collections import defaultdict, deque
import hashlib
import hmac
import secrets
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from starlette.requests import Request

from app.core.config import Settings

SESSION_COOKIE_NAME = "mymoney_session"
CSRF_HEADER_NAME = "X-CSRF-Token"

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
)

# Lighter Argon2id parameters for short PINs (still memory-hard & protected by lockout)
_pin_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=32768,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """Hash a password with Argon2id and a unique random salt."""
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> tuple[bool, bool]:
    """Verify password against Argon2id hash.

    Returns (is_valid, needs_rehash).
    """
    try:
        _password_hasher.verify(password_hash, password)
        return True, _password_hasher.check_needs_rehash(password_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False


def hash_pin(pin: str) -> str:
    """Hash a 4-6 digit PIN with Argon2id."""
    return _pin_hasher.hash(pin)


def verify_pin(pin_hash: str, pin: str) -> bool:
    """Verify a PIN against its Argon2id hash."""
    try:
        _pin_hasher.verify(pin_hash, pin)
        return True
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_session_token() -> str:
    """Generate a 256-bit cryptographically random opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Return SHA-256 hex digest of an opaque session token for DB lookup."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a cryptographically random CSRF synchronizer token."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(expected: str, provided: str | None) -> bool:
    """Constant-time CSRF token comparison."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(expected, provided)


def get_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP address safely."""
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def is_remote_request(request: Request, settings: Settings) -> bool:
    """Return True when the request originates outside loopback (LAN or Tailscale)."""
    ip = get_client_ip(request, settings).lower()
    if ip in {"127.0.0.1", "::1", "localhost", "testclient"}:
        # Behind tailscale serve, forwarded-host or x-forwarded-proto may signal remote HTTPS.
        if settings.trust_proxy_headers and request.headers.get("x-forwarded-for"):
            return True
        return False
    return True


def should_use_secure_cookie(request: Request, settings: Settings) -> bool:
    """Determine whether session cookie must include the Secure flag."""
    if settings.cookie_secure == "true":
        return True
    if settings.cookie_secure == "false":
        return False
    if request.url.scheme == "https":
        return True
    if settings.trust_proxy_headers:
        proto = request.headers.get("x-forwarded-proto", "").lower()
        return proto == "https"
    return False


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for auth endpoints."""

    def __init__(self, max_attempts: int = 12, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(self, key: str) -> tuple[bool, int]:
        """Record an attempt for key. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.max_attempts:
                retry_after = max(1, int(dq[0] + self.window_seconds - now))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


login_rate_limiter = SlidingWindowRateLimiter(max_attempts=12, window_seconds=60)
