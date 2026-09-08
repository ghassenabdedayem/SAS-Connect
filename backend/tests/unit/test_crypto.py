"""Primitives cryptographiques — SPECS §9.3, §9.4."""

from __future__ import annotations

import os
import re
from uuid import uuid4

import pytest

from app.domain.crypto import (
    AAD_CUSTOMER_PHONE,
    AAD_VEHICLE_PLATE,
    FieldCipher,
    blind_index,
    generate_otp_code,
    generate_refresh_token,
    hash_otp,
    hash_refresh_token,
    phone_index,
    plate_index,
    verify_otp,
)
from app.domain.errors import PiiDecryptionError

KEY = os.urandom(32)
PEPPER = os.urandom(32)
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def test_cipher_roundtrip_and_format() -> None:
    cipher = FieldCipher(KEY)
    token = cipher.encrypt("+21620123456", AAD_CUSTOMER_PHONE)
    assert token.startswith("v1.")
    assert token.count(".") == 2
    assert "+21620123456" not in token
    assert cipher.decrypt(token, AAD_CUSTOMER_PHONE) == "+21620123456"


def test_cipher_uses_random_nonce() -> None:
    cipher = FieldCipher(KEY)
    a = cipher.encrypt("123 TU 4567", AAD_VEHICLE_PLATE)
    b = cipher.encrypt("123 TU 4567", AAD_VEHICLE_PLATE)
    assert a != b


def test_cipher_rejects_wrong_aad_key_or_tampering() -> None:
    cipher = FieldCipher(KEY)
    token = cipher.encrypt("+21620123456", AAD_CUSTOMER_PHONE)
    with pytest.raises(PiiDecryptionError):
        cipher.decrypt(token, AAD_VEHICLE_PLATE)
    with pytest.raises(PiiDecryptionError):
        FieldCipher(os.urandom(32)).decrypt(token, AAD_CUSTOMER_PHONE)
    version, nonce, body = token.split(".")
    tampered = f"{version}.{nonce}.{body[:-2]}AA"
    with pytest.raises(PiiDecryptionError):
        cipher.decrypt(tampered, AAD_CUSTOMER_PHONE)
    with pytest.raises(PiiDecryptionError):
        cipher.decrypt("v9." + token[3:], AAD_CUSTOMER_PHONE)
    with pytest.raises(PiiDecryptionError):
        cipher.decrypt("garbage", AAD_CUSTOMER_PHONE)


def test_cipher_requires_32_byte_key() -> None:
    with pytest.raises(ValueError):
        FieldCipher(os.urandom(16))


def test_blind_index_is_deterministic_and_domain_separated() -> None:
    a = blind_index(PEPPER, "phone", "+21620123456")
    assert HEX64.match(a)
    assert a == phone_index(PEPPER, "+21620123456")
    assert a != plate_index(PEPPER, "+21620123456")
    assert a != blind_index(os.urandom(32), "phone", "+21620123456")
    with pytest.raises(ValueError):
        blind_index(b"short", "phone", "x")


def test_otp_code_generation() -> None:
    codes = {generate_otp_code(6) for _ in range(50)}
    assert all(len(c) == 6 and c.isdigit() for c in codes)
    assert len(codes) > 1
    with pytest.raises(ValueError):
        generate_otp_code(3)


def test_otp_hash_bound_to_challenge_and_verified_in_constant_time() -> None:
    challenge = uuid4()
    digest = hash_otp(PEPPER, challenge, "123456")
    assert HEX64.match(digest)
    assert "123456" not in digest
    assert verify_otp(PEPPER, challenge, "123456", digest)
    assert not verify_otp(PEPPER, challenge, "123457", digest)
    assert not verify_otp(PEPPER, uuid4(), "123456", digest)
    assert not verify_otp(os.urandom(32), challenge, "123456", digest)


def test_refresh_token_generation_and_hash() -> None:
    token = generate_refresh_token()
    assert len(token) >= 43
    assert HEX64.match(hash_refresh_token(token))
    assert hash_refresh_token(token) != hash_refresh_token(generate_refresh_token())
