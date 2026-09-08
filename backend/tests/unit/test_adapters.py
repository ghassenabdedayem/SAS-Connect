"""Ports et implémentations locales — SPECS §10.1, §10.2, §10.3, §10.4."""

from __future__ import annotations

import base64
import logging
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.adapters.dev_otp_store import DevOtpStore
from app.adapters.env_key_provider import EnvKeyProvider
from app.adapters.log_push_sender import LogPushSender
from app.adapters.log_sms_sender import LogSmsSender
from app.core.config import ConfigurationError
from app.core.container import build_container
from app.core.logging import MaskingFilter
from app.i18n import render
from app.ports.key_provider import KeyPurpose
from app.ports.push_sender import PushMessage
from app.ports.sms_sender import SmsMessage
from tests.settings_factory import make_settings, random_key


def test_env_key_provider_decodes_valid_keys() -> None:
    provider = EnvKeyProvider(make_settings())
    for purpose in KeyPurpose:
        assert len(provider.get_key(purpose)) == 32


def test_env_key_provider_rejects_missing_invalid_or_short_keys() -> None:
    with pytest.raises(ConfigurationError, match="JWT_SIGNING_KEY is missing"):
        EnvKeyProvider(make_settings(jwt_signing_key=None)).get_key(KeyPurpose.JWT_SIGNING)
    with pytest.raises(ConfigurationError, match="not valid base64"):
        EnvKeyProvider(make_settings(otp_hash_pepper="not*base64")).get_key(KeyPurpose.OTP_PEPPER)
    short = base64.b64encode(os.urandom(16)).decode()
    with pytest.raises(ConfigurationError, match="exactly 32 bytes"):
        EnvKeyProvider(make_settings(pii_encryption_key=short)).get_key(KeyPurpose.PII_ENCRYPTION)
    with pytest.raises(ConfigurationError, match="at least 32 bytes"):
        EnvKeyProvider(make_settings(lookup_hash_pepper=short)).get_key(KeyPurpose.LOOKUP_PEPPER)
    long_key = base64.b64encode(os.urandom(48)).decode()
    with pytest.raises(ConfigurationError, match="exactly 32 bytes"):
        EnvKeyProvider(make_settings(pii_encryption_key=long_key)).get_key(
            KeyPurpose.PII_ENCRYPTION
        )
    assert (
        len(EnvKeyProvider(make_settings(jwt_signing_key=long_key)).get_key(KeyPurpose.JWT_SIGNING))
        == 48
    )


def test_dev_otp_store_expiry_and_capacity() -> None:
    store = DevOtpStore(capacity=2)
    now = datetime.now(UTC)
    store.put("+21620000001", "111111", now, now + timedelta(minutes=5))
    store.put("+21620000002", "222222", now, now + timedelta(minutes=5))
    store.put("+21620000003", "333333", now, now + timedelta(minutes=5))
    assert store.get("+21620000001") is None  # évincé
    assert store.get("+21620000003") is not None
    assert len(store) == 2
    assert store.get("+21620000002", now=now + timedelta(minutes=6)) is None
    assert "2222" not in repr(store)


async def test_log_sms_sender_never_logs_the_body(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    caplog.handler.addFilter(MaskingFilter())
    store = DevOtpStore()
    sender = LogSmsSender(store, otp_ttl_seconds=300)
    message = SmsMessage(
        to_e164="+21620123456",
        template_key="OTP_CODE",
        body="SAS Auto : votre code de connexion est 482913.",
        variables={"code": "482913", "ttl_minutes": "5"},
        notification_log_id=uuid4(),
    )
    result = await sender.send(message)
    assert result.status == "SENT"
    assert sender.provider_name == "LOG"
    # Ni le code ni le numéro en clair, nulle part dans les enregistrements de log.
    everything = "\n".join(
        f"{key}={value}" for record in caplog.records for key, value in record.__dict__.items()
    )
    assert "482913" not in everything
    assert "+21620123456" not in everything
    assert caplog.records[0].to_masked == "+216*****456"  # type: ignore[attr-defined]
    entry = store.get("+21620123456")
    assert entry is not None and entry.code == "482913"


async def test_log_sms_sender_without_dev_store_keeps_nothing() -> None:
    sender = LogSmsSender(None)
    message = SmsMessage(
        to_e164="+21620123456", template_key="OTP_CODE", body="x", variables={"code": "1"}
    )
    assert (await sender.send(message)).status == "SENT"


async def test_log_push_sender() -> None:
    sender = LogPushSender()
    device = uuid4()
    results = await sender.send_batch(
        [PushMessage(device_id=device, push_token="ExponentPushToken[x]", title="t", body="b")]
    )
    assert results[0].status == "SENT" and results[0].device_id == device
    assert await sender.check_receipts(["x"]) == {}


def test_i18n_render_and_fallback(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    message = render("OTP_CODE", "fr", code="123456", ttl_minutes="5")
    assert "123456" in message.body and "5 minutes" in message.body
    assert message.title == ""
    push = render("ORDER_READY", "ar", plate="123 TU 4567")
    assert push.title == "SAS Auto · 123 TU 4567"
    assert "i18n.language_fallback" in caplog.text


def test_container_wires_local_adapters_and_dev_store_only_when_active() -> None:
    inactive = build_container(make_settings(dev_otp_exposure_enabled=False))
    assert inactive.dev_otp_store is None
    assert inactive.sms_sender.provider_name == "LOG"
    assert inactive.push_sender.provider_name == "LOG"
    assert len(inactive.jwt_key) == 32 and len(inactive.otp_pepper) == 32

    active = build_container(make_settings(dev_otp_exposure_enabled=True))
    assert active.dev_otp_store is not None

    with pytest.raises(ConfigurationError, match="spec_BE_08"):
        build_container(make_settings(push_provider="expo"))
    real = make_settings(
        pii_encryption_key=random_key(),
        lookup_hash_pepper=random_key(),
        otp_hash_pepper=random_key(),
        jwt_signing_key=random_key(),
    )
    assert build_container(real).pii is not None
