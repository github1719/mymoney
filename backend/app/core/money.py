"""Decimal-safe INR monetary conversion helpers.

All monetary values are persisted in SQLite as exact integer paise (1 INR = 100 paise)
to avoid IEEE-754 floating-point drift while allowing fast exact SQL SUM() aggregation.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

PAISE_FACTOR = Decimal("100")
QUANTIZE_TWO = Decimal("0.01")


def to_paise(value: Decimal | int | str) -> int:
    """Convert an INR amount (Decimal, int, or numeric string) into exact integer paise.

    Rejects binary floats intentionally to prevent silent rounding bugs.
    """
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid monetary amount")
    if isinstance(value, float):
        raise TypeError("Use Decimal, str, or int instead of float for money values")

    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid monetary amount: {value!r}") from exc

    if not dec.is_finite():
        raise ValueError(f"Monetary amount must be finite: {value!r}")

    rounded = dec.quantize(QUANTIZE_TWO, rounding=ROUND_HALF_UP)
    return int((rounded * PAISE_FACTOR).to_integral_exact())


def paise_to_decimal(paise: int) -> Decimal:
    """Convert integer paise back to a quantized 2-decimal-place Decimal INR amount."""
    if isinstance(paise, bool) or not isinstance(paise, int):
        raise TypeError("paise must be an int")
    return (Decimal(paise) / PAISE_FACTOR).quantize(QUANTIZE_TWO, rounding=ROUND_HALF_UP)


def paise_to_str(paise: int) -> str:
    """Format integer paise as an exact decimal string (e.g., 30050 -> '300.50')."""
    return f"{paise_to_decimal(paise):.2f}"


def normalize_decimal(value: Decimal | str | int, max_places: int = 6) -> Decimal:
    """Normalize fractional quantities (e.g., mutual fund units/NAV) safely."""
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid decimal value")
    if isinstance(value, float):
        raise TypeError("Use Decimal, str, or int instead of float for decimal values")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Decimal value must be finite: {value!r}")
    quantizer = Decimal(10) ** (-max_places)
    return dec.quantize(quantizer, rounding=ROUND_HALF_UP)


def format_inr(paise: int, symbol: str = "₹") -> str:
    """Format integer paise using Indian numbering system (e.g., ₹1,23,456.78)."""
    negative = paise < 0
    abs_str = paise_to_str(abs(paise))
    whole, frac = abs_str.split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        whole_formatted = ",".join(groups) + "," + last3
    else:
        whole_formatted = whole
    sign = "-" if negative else ""
    return f"{sign}{symbol}{whole_formatted}.{frac}"
