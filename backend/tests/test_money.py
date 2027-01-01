"""Tests for Decimal-safe INR monetary conversion helpers."""

from decimal import Decimal

import pytest

from app.core.money import format_inr, normalize_decimal, paise_to_decimal, paise_to_str, to_paise


def test_to_paise_exact_values():
    assert to_paise("0") == 0
    assert to_paise("300") == 30000
    assert to_paise("300.50") == 30050
    assert to_paise(Decimal("1234.56")) == 123456
    assert to_paise(95000) == 9500000
    assert to_paise("-42.25") == -4225


def test_to_paise_rounding_half_up():
    assert to_paise("10.005") == 1001
    assert to_paise("10.004") == 1000


def test_to_paise_rejects_float_and_invalid():
    with pytest.raises(TypeError):
        to_paise(10.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        to_paise(True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        to_paise("NaN")
    with pytest.raises(ValueError):
        to_paise("abc")


def test_paise_conversions_and_indian_formatting():
    assert paise_to_decimal(30050) == Decimal("300.50")
    assert paise_to_str(9500000) == "95000.00"
    assert format_inr(30000) == "₹300.00"
    assert format_inr(9500000) == "₹95,000.00"
    assert format_inr(123456789) == "₹12,34,567.89"
    assert format_inr(-50025) == "-₹500.25"


def test_normalize_decimal_for_investment_units():
    assert normalize_decimal("12.3456789", max_places=4) == Decimal("12.3457")
    with pytest.raises(TypeError):
        normalize_decimal(12.34)  # type: ignore[arg-type]
