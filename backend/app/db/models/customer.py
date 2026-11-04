"""Tables ``customer`` et ``customer_device`` (SPECS §4.3)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CHAR, CheckConstraint, DateTime, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    Base,
    created_at_column,
    enum_check,
    enum_type,
    fk,
    updated_at_column,
    uuid_pk,
)
from app.db.pii import pii
from app.domain.enums import DevicePlatform, PushDisabledReason, RevocationReason


class Customer(Base):
    __tablename__ = "customer"

    id: Mapped[uuid.UUID] = uuid_pk()
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Téléphone normalisé E.164, chiffré (SPECS §9.3). Jamais lu/écrit hors app.db.pii.
    phone_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    # HMAC du téléphone normalisé (SPECS §9.4). Non unique [Q-05].
    phone_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, index=True)
    preferred_language: Mapped[str] = mapped_column(
        String(5), nullable=False, default="fr", server_default="fr"
    )
    # Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP
    # de SPECS §7.3/§8.2 (aucune passerelle SMS retenue pour le démarrage), décision du
    # propriétaire du projet. Argon2id (app.core.security.PasswordHasher, même mécanisme que
    # app_user). NULL pour un client sans mot de passe attribué : connexion par mot de passe
    # refusée (`PasswordHasher.verify(None, ...)` renvoie toujours faux, temps constant).
    password_hash: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(fk("app_user.id"), nullable=False)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        CheckConstraint("length(btrim(first_name)) > 0", name="first_name_not_blank"),
        CheckConstraint("length(btrim(last_name)) > 0", name="last_name_not_blank"),
        enum_check("preferred_language", values=["fr", "ar"]),
        # ix_customer_name_trgm (GIN, expression) est créé en SQL brut dans la migration.
    )

    @property
    def phone(self) -> str:
        """Téléphone en clair (E.164), déchiffré à la demande."""
        return pii().decrypt_phone(self.phone_encrypted)

    @phone.setter
    def phone(self, raw: str) -> None:
        """Normalise, chiffre et recalcule le hash de recherche (SPECS §9.3, §9.4)."""
        self.phone_encrypted, self.phone_hash = pii().encrypt_phone(raw)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class CustomerDevice(Base):
    __tablename__ = "customer_device"

    id: Mapped[uuid.UUID] = uuid_pk()
    customer_id: Mapped[uuid.UUID] = mapped_column(fk("customer.id"), nullable=False, index=True)
    platform: Mapped[DevicePlatform] = mapped_column(
        enum_type(DevicePlatform, "platform"), nullable=False
    )
    device_name: Mapped[str | None] = mapped_column(String(80))
    push_token: Mapped[str | None] = mapped_column(Text)
    push_token_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    push_disabled_reason: Mapped[PushDisabledReason | None] = mapped_column(
        enum_type(PushDisabledReason, "push_disabled_reason")
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[RevocationReason | None] = mapped_column(
        enum_type(RevocationReason, "revoked_reason")
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        enum_check("platform", DevicePlatform),
        enum_check("push_disabled_reason", PushDisabledReason),
        enum_check("revoked_reason", RevocationReason),
        Index(
            "uq_customer_device_push_token_active",
            "push_token",
            unique=True,
            postgresql_where=text("push_token IS NOT NULL AND revoked_at IS NULL"),
        ),
    )

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None
