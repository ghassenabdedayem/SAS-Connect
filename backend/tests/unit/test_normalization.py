"""Normalisation plaque / téléphone et masques — SPECS §9.1, §9.2, §8.5."""

from __future__ import annotations

import pytest

from app.domain.errors import NormalizationError
from app.domain.normalization import mask_phone, mask_plate, normalize_phone, normalize_plate


@pytest.mark.parametrize(
    "raw",
    [
        "123 تونس 4567",
        "123 TU 4567",
        "123tu4567",
        "123-TU-4567",
        "  123 . TU / 4567  ",
        "١٢٣ تونس ٤٥٦٧",  # chiffres arabes-indiens
        "۱۲۳ تونس ۴۵۶۷",  # chiffres arabes-indiens étendus
        "123 TUN 4567",  # [Q-08]
        "123 تـونس 4567",  # tatweel
    ],
)
def test_plate_variants_normalize_identically(raw: str) -> None:
    assert normalize_plate(raw) == "123TU4567"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("RS 123", "RS123"),
        ("rs-123", "RS123"),
        ("RS123", "RS123"),
        ("12", "12"),
        ("ع 123", "ع123"),  # lettre arabe conservée telle quelle
    ],
)
def test_plate_other_series(raw: str, expected: str) -> None:
    assert normalize_plate(raw) == expected


def test_plate_group_order_is_not_normalized() -> None:
    assert normalize_plate("123 TU 4567") != normalize_plate("4567 TU 123")


@pytest.mark.parametrize("raw", ["", "   ", "TU", "ABC", "x" * 21, "---", "١"])
def test_plate_rejected(raw: str) -> None:
    with pytest.raises(NormalizationError) as excinfo:
        normalize_plate(raw)
    assert excinfo.value.field == "plate"
    assert excinfo.value.code == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "raw",
    [
        "20123456",
        "20 123 456",
        "20-123-456",
        "+216 20 123 456",
        "+21620123456",
        "0021620123456",
        "21620123456",
        "٢٠١٢٣٤٥٦",
        "(216) 20.123.456",
    ],
)
def test_phone_variants_normalize_to_e164(raw: str) -> None:
    assert normalize_phone(raw) == "+21620123456"


def test_phone_foreign_number_accepted() -> None:
    assert normalize_phone("+33 6 12 34 56 78") == "+33612345678"
    assert normalize_phone("0033612345678") == "+33612345678"


@pytest.mark.parametrize("raw", ["", "1234567", "+0123456789", "abc", "+216", "123456789012345678"])
def test_phone_rejected(raw: str) -> None:
    with pytest.raises(NormalizationError) as excinfo:
        normalize_phone(raw)
    assert excinfo.value.field == "phone"


def test_masks() -> None:
    assert mask_phone("+21620123456") == "+216*****456"
    assert mask_phone("+33612345678") == "+336*****678"
    assert mask_phone("") == "***"
    assert mask_plate("123 TU 4567") == "12***"
    assert mask_plate("") == "***"
