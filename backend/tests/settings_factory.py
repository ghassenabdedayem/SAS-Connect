"""Fabrique de `Settings` pour les tests : aucune lecture de `.env`, valeurs explicites."""

from __future__ import annotations

import base64
import secrets
from typing import Any

from app.core.config import Settings

DEMO_PII = "ZGVtby1waWkta2V5LW5vdC1mb3ItcHJvZHVjdGlvbiE="
DEMO_LOOKUP = "ZGVtby1sb29rdXAtcGVwcGVyLW5vdC1mb3ItcHJvZCE="
DEMO_OTP = "ZGVtby1vdHAtcGVwcGVyLW5vdC1mb3ItcHJvZHVjdCE="
DEMO_JWT = "ZGVtby1qd3Qtc2lnbmluZy1rZXktbm90LWZvci1wciE="

UNREACHABLE_DB = "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/nowhere"


def random_key() -> str:
    return base64.b64encode(secrets.token_bytes(32)).decode()


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "app_env": "local",
        "database_url": UNREACHABLE_DB,
        "migration_database_url": UNREACHABLE_DB,
        "pii_encryption_key": DEMO_PII,
        "lookup_hash_pepper": DEMO_LOOKUP,
        "otp_hash_pepper": DEMO_OTP,
        "jwt_signing_key": DEMO_JWT,
        "sms_provider": "log",
        "push_provider": "log",
        "dev_otp_exposure_enabled": False,
        "cookie_secure": False,
        "log_level": "INFO",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)
