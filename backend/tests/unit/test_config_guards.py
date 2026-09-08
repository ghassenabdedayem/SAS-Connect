"""Gardes-fous de démarrage — SPECS §10.4."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import DEMO_SECRETS, ConfigurationError, check_startup_guards
from tests.settings_factory import make_settings, random_key

REAL_KEYS = {
    "pii_encryption_key": random_key(),
    "lookup_hash_pepper": random_key(),
    "otp_hash_pepper": random_key(),
    "jwt_signing_key": random_key(),
}


def test_local_with_dev_otp_exposure_is_accepted() -> None:
    settings = make_settings(app_env="local", dev_otp_exposure_enabled=True)
    assert check_startup_guards(settings) == []
    assert settings.dev_otp_exposure_active is True


@pytest.mark.parametrize("env", ["production", "staging", "test"])
def test_dev_otp_exposure_refused_outside_local(env: str) -> None:
    settings = make_settings(
        app_env=env, dev_otp_exposure_enabled=True, cookie_secure=True, **REAL_KEYS
    )
    with pytest.raises(ConfigurationError, match="DEV_OTP_EXPOSURE_ENABLED"):
        check_startup_guards(settings)


def test_production_refuses_log_sms_provider() -> None:
    settings = make_settings(app_env="production", cookie_secure=True, **REAL_KEYS)
    with pytest.raises(ConfigurationError, match="SMS_PROVIDER=log"):
        check_startup_guards(settings)


def test_production_refuses_insecure_cookie() -> None:
    settings = make_settings(app_env="production", cookie_secure=False, **REAL_KEYS)
    # SMS_PROVIDER=log est vérifié avant ; on ne peut pas configurer autre chose en v1.
    with pytest.raises(ConfigurationError):
        check_startup_guards(settings)


def test_production_refuses_demo_keys() -> None:
    settings = make_settings(app_env="production", cookie_secure=True)
    with pytest.raises(ConfigurationError):
        check_startup_guards(settings)


def test_missing_key_material_is_fatal_everywhere() -> None:
    settings = make_settings(app_env="local", jwt_signing_key=None)
    with pytest.raises(ConfigurationError, match="JWT_SIGNING_KEY"):
        check_startup_guards(settings)


def test_kms_provider_not_implemented() -> None:
    settings = make_settings(app_env="local", key_provider="kms")
    with pytest.raises(ConfigurationError, match="kms"):
        check_startup_guards(settings)


def test_env_example_uses_exactly_the_demo_secrets() -> None:
    """Le garde-fou « clé de démo » doit rester aligné sur `.env.example`."""
    root = Path(__file__).resolve().parents[3]
    example = (root / ".env.example").read_text(encoding="utf-8")
    found = {
        line.split("=", 1)[1].strip()
        for line in example.splitlines()
        if line.split("=", 1)[0]
        in {"PII_ENCRYPTION_KEY", "LOOKUP_HASH_PEPPER", "OTP_HASH_PEPPER", "JWT_SIGNING_KEY"}
    }
    assert found == set(DEMO_SECRETS)
