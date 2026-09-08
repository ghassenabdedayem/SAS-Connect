"""Assemblage des dépendances au démarrage, selon la configuration (SPECS §10).

Seul endroit du code qui connaît les implémentations concrètes des ports.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.dev_otp_store import DevOtpStore
from app.adapters.env_key_provider import EnvKeyProvider
from app.adapters.expo_push_sender import ExpoPushSender
from app.adapters.log_push_sender import LogPushSender
from app.adapters.log_sms_sender import LogSmsSender
from app.core.config import ConfigurationError, Settings
from app.db.pii import PiiContext, configure_pii
from app.db.session import create_engine, create_session_factory
from app.domain.crypto import FieldCipher
from app.ports.key_provider import KeyProvider, KeyPurpose
from app.ports.push_sender import PushSender
from app.ports.sms_sender import SmsSender


@dataclass
class Container:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    key_provider: KeyProvider
    pii: PiiContext
    otp_pepper: bytes
    jwt_key: bytes
    sms_sender: SmsSender
    push_sender: PushSender
    dev_otp_store: DevOtpStore | None


def build_key_provider(settings: Settings) -> KeyProvider:
    if settings.key_provider == "env":
        return EnvKeyProvider(settings)
    raise ConfigurationError(f"KEY_PROVIDER={settings.key_provider} is not implemented in v1")


def build_sms_sender(settings: Settings, dev_otp_store: DevOtpStore | None) -> SmsSender:
    if settings.sms_provider == "log":
        return LogSmsSender(dev_otp_store, otp_ttl_seconds=settings.otp_ttl_seconds)
    raise ConfigurationError(f"SMS_PROVIDER={settings.sms_provider} is not implemented")


def build_push_sender(settings: Settings) -> PushSender:
    if settings.push_provider == "log":
        return LogPushSender()
    if settings.push_provider == "expo":
        token = (
            settings.expo_access_token.get_secret_value() if settings.expo_access_token else None
        )
        return ExpoPushSender(base_url=settings.expo_push_url, access_token=token)
    raise ConfigurationError(f"PUSH_PROVIDER={settings.push_provider} is not implemented")


def build_container(settings: Settings) -> Container:
    key_provider = build_key_provider(settings)
    cipher = FieldCipher(key_provider.get_key(KeyPurpose.PII_ENCRYPTION))
    pii = configure_pii(cipher, key_provider.get_key(KeyPurpose.LOOKUP_PEPPER))
    dev_otp_store = DevOtpStore() if settings.dev_otp_exposure_active else None
    engine = create_engine(settings.database_url.get_secret_value())
    return Container(
        settings=settings,
        engine=engine,
        session_factory=create_session_factory(engine),
        key_provider=key_provider,
        pii=pii,
        otp_pepper=key_provider.get_key(KeyPurpose.OTP_PEPPER),
        jwt_key=key_provider.get_key(KeyPurpose.JWT_SIGNING),
        sms_sender=build_sms_sender(settings, dev_otp_store),
        push_sender=build_push_sender(settings),
        dev_otp_store=dev_otp_store,
    )
