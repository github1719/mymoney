"""Reusable SQLAlchemy column types and timestamp/ID helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import String
from sqlalchemy.types import TypeDecorator


def new_uuid() -> str:
    """Generate a UUIDv4 string primary key."""
    return str(uuid.uuid4())


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return ISO-8601 UTC timestamp string."""
    return utc_now().isoformat()


def normalize_text(value: str) -> str:
    """Normalize names/aliases for case-insensitive uniqueness checks."""
    return " ".join(value.strip().lower().split())


class DecimalText(TypeDecorator[Decimal]):
    """Store exact Decimal values as normalized TEXT in SQLite (no float drift).

    Used for fractional investment units and NAV/unit prices.
    """

    impl = String(64)
    cache_ok = True

    def process_bind_param(self, value: Decimal | str | int | None, dialect) -> str | None:
        if value is None:
            return None
        if isinstance(value, float):
            raise TypeError("DecimalText does not accept float; pass Decimal or str")
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
        if not dec.is_finite():
            raise ValueError(f"Non-finite decimal value: {value!r}")
        text = format(dec.normalize(), "f")
        return "0" if text in {"-0", "-0.0"} else text

    def process_result_value(self, value: str | None, dialect) -> Decimal | None:
        if value is None:
            return None
        return Decimal(value)
