"""Propriétés chiffrantes des modèles et contexte PII — SPECS §9.3, §9.4."""

from __future__ import annotations

import os

import pytest

from app.db.models import Customer, Vehicle
from app.db.pii import configure_pii, pii, reset_pii
from app.domain.crypto import FieldCipher
from app.domain.errors import NormalizationError


@pytest.fixture(autouse=True)
def pii_context() -> None:
    configure_pii(FieldCipher(os.urandom(32)), os.urandom(32))
    yield  # type: ignore[misc]
    reset_pii()


def test_customer_phone_property_encrypts_normalized_value_and_hash() -> None:
    customer = Customer(first_name="Amine", last_name="Ben Salah")
    customer.phone = "20 123 456"
    assert customer.phone == "+21620123456"
    assert "20123456" not in customer.phone_encrypted
    assert customer.phone_encrypted.startswith("v1.")
    assert customer.phone_hash == pii().phone_hash_from_raw("+216 20 123 456")
    assert len(customer.phone_hash) == 64


def test_vehicle_plate_property_keeps_original_and_hashes_normalized() -> None:
    vehicle = Vehicle(make="Peugeot", model="208")
    vehicle.plate = "  123 تونس 4567 "
    assert vehicle.plate == "123 تونس 4567"
    assert "4567" not in vehicle.plate_encrypted
    assert vehicle.plate_hash == pii().plate_hash_from_raw("123 TU 4567")


def test_invalid_input_is_rejected_before_encryption() -> None:
    customer = Customer(first_name="A", last_name="B")
    with pytest.raises(NormalizationError):
        customer.phone = "abc"
    vehicle = Vehicle(make="M", model="X")
    with pytest.raises(NormalizationError):
        vehicle.plate = "ABC"


def test_unconfigured_context_is_an_error() -> None:
    reset_pii()
    with pytest.raises(RuntimeError):
        pii()
