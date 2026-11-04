"""Configuration de l'application et gardes-fous de démarrage (SPECS.md §8.4, §10.4, §10.5).

Toute valeur sensible vient de l'environnement ou du fichier ``.env`` ; rien n'est en dur ici,
à l'exception des valeurs **de démonstration** de ``.env.example``, listées pour être refusées
en production.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class AppEnv(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class ConfigurationError(RuntimeError):
    """Configuration invalide : l'application refuse de démarrer."""


# Valeurs de ``.env.example``. Publiques par nature ; refusées en production.
DEMO_SECRETS: frozenset[str] = frozenset(
    {
        "ZGVtby1waWkta2V5LW5vdC1mb3ItcHJvZHVjdGlvbiE=",
        "ZGVtby1sb29rdXAtcGVwcGVyLW5vdC1mb3ItcHJvZCE=",
        "ZGVtby1vdHAtcGVwcGVyLW5vdC1mb3ItcHJvZHVjdCE=",
        "ZGVtby1qd3Qtc2lnbmluZy1rZXktbm90LWZvci1wciE=",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Environnement ---------------------------------------------------------------------
    app_env: AppEnv = AppEnv.LOCAL
    app_version: str = "dev"
    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "text"
    display_timezone: str = "Africa/Tunis"

    # --- Base de données ---------------------------------------------------------------------
    database_url: SecretStr = Field(description="URL asyncpg, rôle sasconnect_app")
    migration_database_url: SecretStr = Field(description="URL asyncpg, rôle sasconnect_owner")

    # --- Clés (SPECS §10.1) ------------------------------------------------------------------
    key_provider: Literal["env", "kms"] = "env"
    pii_encryption_key: SecretStr | None = None
    lookup_hash_pepper: SecretStr | None = None
    otp_hash_pepper: SecretStr | None = None
    jwt_signing_key: SecretStr | None = None
    jwt_issuer: str = "sas-connect"

    # --- Fournisseurs (SPECS §10.2, §10.3) ---------------------------------------------------
    sms_provider: Literal["log"] = "log"
    push_provider: Literal["expo", "log"] = "expo"
    expo_access_token: SecretStr | None = None
    expo_push_url: str = "https://exp.host/--/api/v2/push"
    # Repli SMS quand le client n'a aucun appareil push (décision du 2026-09-09, SPECS §11.1).
    notification_sms_fallback_enabled: bool = True

    # --- Exposition OTP en développement (SPECS §10.4) ---------------------------------------
    dev_otp_exposure_enabled: bool = False

    # --- HTTP ------------------------------------------------------------------------------
    cookie_secure: bool = True
    cors_origins: str = ""
    trusted_proxy: bool = False

    # --- OTP (SPECS §8.4) --------------------------------------------------------------------
    otp_length: int = Field(default=6, ge=4, le=8)
    otp_ttl_seconds: int = 300
    otp_max_verify_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60
    otp_send_limit_per_phone_15m: int = 3
    otp_send_limit_per_phone_24h: int = 10
    otp_send_limit_per_ip_15m: int = 10
    otp_send_limit_per_ip_24h: int = 50
    otp_verify_limit_per_phone_15m: int = 15
    otp_verify_limit_per_ip_15m: int = 50

    # --- Connexion client par mot de passe --- écart signalé (PROGRESS.md) : en plus de l'OTP
    # ci-dessus, décision du propriétaire du projet. Mêmes ordres de grandeur que le login staff.
    customer_login_limit_per_phone_15m: int = 5
    customer_login_limit_per_ip_15m: int = 20

    # --- Jetons (SPECS §8.4) -----------------------------------------------------------------
    access_token_ttl_customer_seconds: int = 900
    refresh_token_ttl_customer_days: int = 180
    access_token_ttl_staff_seconds: int = 900
    refresh_token_ttl_staff_days: int = 30

    # --- Staff (SPECS §8.3, §8.4) ------------------------------------------------------------
    staff_login_limit_per_user_15m: int = 5
    staff_login_limit_per_ip_15m: int = 20
    staff_register_limit_per_ip_24h: int = 5
    argon2_time_cost: int = 3
    argon2_memory_kib: int = 65536
    argon2_parallelism: int = 1
    password_min_length: int = 10
    password_max_length: int = 128

    # --- Dérivés -----------------------------------------------------------------------------
    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production_like(self) -> bool:
        return self.app_env in (AppEnv.PRODUCTION, AppEnv.STAGING)

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != AppEnv.PRODUCTION

    @property
    def dev_otp_exposure_active(self) -> bool:
        """Vrai uniquement si les deux conditions de SPECS §10.4 sont réunies."""
        return self.app_env == AppEnv.LOCAL and self.dev_otp_exposure_enabled


def check_startup_guards(settings: Settings) -> list[str]:
    """Applique les gardes-fous de SPECS §10.4.

    Lève :class:`ConfigurationError` pour toute condition bloquante ; renvoie la liste des
    avertissements (non bloquants) à journaliser par l'appelant.
    """
    warnings: list[str] = []
    env = settings.app_env
    # Booléen explicite : évite que mypy rétrécisse `env` après les premiers `raise`
    # (SMS_PROVIDER n'a qu'une valeur possible en v1, ce qui rendrait les tests suivants
    # « impossibles » aux yeux du typeur alors qu'ils resteront pertinents en phase C).
    is_production: bool = env == AppEnv.PRODUCTION

    if settings.dev_otp_exposure_enabled and env != AppEnv.LOCAL:
        raise ConfigurationError(
            f"DEV_OTP_EXPOSURE_ENABLED is not allowed when APP_ENV={env.value}"
        )

    if is_production and settings.sms_provider == "log":
        raise ConfigurationError("SMS_PROVIDER=log is not allowed when APP_ENV=production")

    if is_production and not settings.cookie_secure:
        raise ConfigurationError("COOKIE_SECURE=false is not allowed when APP_ENV=production")

    if settings.key_provider == "env":
        secrets = {
            "PII_ENCRYPTION_KEY": settings.pii_encryption_key,
            "LOOKUP_HASH_PEPPER": settings.lookup_hash_pepper,
            "OTP_HASH_PEPPER": settings.otp_hash_pepper,
            "JWT_SIGNING_KEY": settings.jwt_signing_key,
        }
        missing = [name for name, value in secrets.items() if value is None]
        if missing:
            raise ConfigurationError(f"missing key material: {', '.join(missing)}")
        if is_production:
            demo = [
                name
                for name, value in secrets.items()
                if value is not None and value.get_secret_value() in DEMO_SECRETS
            ]
            if demo:
                raise ConfigurationError(
                    "demo values from .env.example are not allowed in production: "
                    + ", ".join(demo)
                )
            warnings.append("KEY_PROVIDER=env in production: the target is a KMS provider")
    elif settings.key_provider == "kms":
        raise ConfigurationError("KEY_PROVIDER=kms is not implemented in v1")

    return warnings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
