"""Montants — SPECS §4.1 (trois décimales, jamais de virgule flottante)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.money import format_money, to_money


def test_quantizes_to_three_places_half_up() -> None:
    assert to_money("12.3456") == Decimal("12.346")
    assert to_money("12.3454") == Decimal("12.345")
    assert to_money(5) == Decimal("5.000")
    assert to_money(Decimal("0.0005")) == Decimal("0.001")
    assert to_money("1").as_tuple().exponent == -3


def test_rejects_floating_point_and_invalid_values() -> None:
    with pytest.raises(TypeError):
        to_money(12.345)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        to_money(True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        to_money("abc")
    with pytest.raises(ValueError):
        to_money("NaN")
    with pytest.raises(ValueError):
        to_money("1000000000")


def test_format() -> None:
    assert format_money(Decimal("7.5")) == "7.500"
