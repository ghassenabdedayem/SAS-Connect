"""``KEY_PROVIDER=env`` : clés lues dans la configuration (base64 standard)."""

from __future__ import annotations

import base64
import binascii

from pydantic import SecretStr

from app.core.config import ConfigurationError, Settings
from app.ports.key_provider import KeyPurpose

_SETTING_NAMES: dict[KeyPurpose, str] = {
    KeyPurpose.PII_ENCRYPTION: "PII_ENCRYPTION_KEY",
    KeyPurpose.LOOKUP_PEPPER: "LOOKUP_HASH_PEPPER",
    KeyPurpose.OTP_PEPPER: "OTP_HASH_PEPPER",
    KeyPurpose.JWT_SIGNING: "JWT_SIGNING_KEY",
}
_EXACT_LENGTH: dict[KeyPurpose, int] = {KeyPurpose.PII_ENCRYPTION: 32}
_MIN_LENGTH = 32


class EnvKeyProvider:
    def __init__(self, settings: Settings) -> None:
        self._raw: dict[KeyPurpose, SecretStr | None] = {
            KeyPurpose.PII_ENCRYPTION: settings.pii_encryption_key,
            KeyPurpose.LOOKUP_PEPPER: settings.lookup_hash_pepper,
            KeyPurpose.OTP_PEPPER: settings.otp_hash_pepper,
            KeyPurpose.JWT_SIGNING: settings.jwt_signing_key,
        }

    def get_key(self, purpose: KeyPurpose) -> bytes:
        name = _SETTING_NAMES[purpose]
        raw = self._raw[purpose]
        if raw is None:
            raise ConfigurationError(f"{name} is missing")
        try:
            key = base64.b64decode(raw.get_secret_value(), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ConfigurationError(f"{name} is not valid base64") from exc
        exact = _EXACT_LENGTH.get(purpose)
        if exact is not None and len(key) != exact:
            raise ConfigurationError(f"{name} must decode to exactly {exact} bytes")
        if exact is None and len(key) < _MIN_LENGTH:
            raise ConfigurationError(f"{name} must decode to at least {_MIN_LENGTH} bytes")
        return key
