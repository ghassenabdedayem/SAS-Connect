"""Tables ``refresh_token``, ``otp_challenge``, ``otp_attempt``, ``staff_login_attempt``
(SPECS §4.3)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CHAR, CheckConstraint, DateTime, Index, SmallInteger, String, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    Base,
    created_at_column,
    enum_check,
    enum_type,
    fk,
    occurred_at_column,
    uuid_pk,
)
from app.domain.enums import (
    CustomerLoginOutcome,
    OtpKind,
    OtpOutcome,
    RevocationReason,
    StaffLoginOutcome,
    SubjectType,
)


class RefreshToken(Base):
    __tablename__ = "refresh_token"

    id: Mapped[uuid.UUID] = uuid_pk()
    subject_type: Mapped[SubjectType] = mapped_column(
        enum_type(SubjectType, "subject_type"), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(fk("app_user.id"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(fk("customer.id"), index=True)
    device_id: Mapped[uuid.UUID | None] = mapped_column(fk("customer_device.id"))
    # Chaîne de rotation : = device_id pour un client, aléatoire par session staff (D-14).
    family_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(fk("refresh_token.id"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[RevocationReason | None] = mapped_column(
        enum_type(RevocationReason, "revoked_reason")
    )
    created_ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        enum_check("subject_type", SubjectType),
        enum_check("revoked_reason", RevocationReason),
        CheckConstraint(
            "(subject_type = 'STAFF' AND user_id IS NOT NULL "
            "AND customer_id IS NULL AND device_id IS NULL) "
            "OR (subject_type = 'CUSTOMER' AND customer_id IS NOT NULL "
            "AND device_id IS NOT NULL AND user_id IS NULL)",
            name="subject",
        ),
    )

    @property
    def is_usable(self) -> bool:
        return self.revoked_at is None and self.replaced_by_id is None


class OtpChallenge(Base):
    """Une ligne par demande de code, y compris les « fantômes » (SPECS §4.3, D-11)."""

    __tablename__ = "otp_challenge"

    id: Mapped[uuid.UUID] = uuid_pk()
    phone_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    plate_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(fk("customer.id"))
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(fk("vehicle.id"))
    code_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verify_attempts: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    max_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request_ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (Index("ix_otp_challenge_lookup", "phone_hash", "plate_hash", "created_at"),)

    @property
    def is_phantom(self) -> bool:
        return self.customer_id is None


class OtpAttempt(Base):
    """Append-only (privilèges) : journal du rate limiting OTP."""

    __tablename__ = "otp_attempt"

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[OtpKind] = mapped_column(enum_type(OtpKind, "kind"), nullable=False)
    phone_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    ip: Mapped[str] = mapped_column(INET, nullable=False)
    challenge_id: Mapped[uuid.UUID | None] = mapped_column(fk("otp_challenge.id"))
    outcome: Mapped[OtpOutcome] = mapped_column(enum_type(OtpOutcome, "outcome"), nullable=False)
    occurred_at: Mapped[datetime] = occurred_at_column()

    __table_args__ = (
        enum_check("kind", OtpKind),
        enum_check("outcome", OtpOutcome),
        Index("ix_otp_attempt_phone", "phone_hash", "kind", "occurred_at"),
        Index("ix_otp_attempt_ip", "ip", "kind", "occurred_at"),
    )


class StaffLoginAttempt(Base):
    """Append-only (privilèges) : journal du rate limiting du login et de l'inscription staff."""

    __tablename__ = "staff_login_attempt"

    id: Mapped[uuid.UUID] = uuid_pk()
    username: Mapped[str] = mapped_column(String(32), nullable=False)
    ip: Mapped[str] = mapped_column(INET, nullable=False)
    outcome: Mapped[StaffLoginOutcome] = mapped_column(
        enum_type(StaffLoginOutcome, "outcome"), nullable=False
    )
    occurred_at: Mapped[datetime] = occurred_at_column()

    __table_args__ = (
        enum_check("outcome", StaffLoginOutcome),
        Index("ix_staff_login_attempt_user", "username", "occurred_at"),
        Index("ix_staff_login_attempt_ip", "ip", "occurred_at"),
    )


class CustomerLoginAttempt(Base):
    """Append-only : journal du rate limiting de la connexion client par mot de passe. Écart
    signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP de
    SPECS §7.3/§8.2 (aucune passerelle SMS retenue pour le démarrage), décision du propriétaire
    du projet."""

    __tablename__ = "customer_login_attempt"

    id: Mapped[uuid.UUID] = uuid_pk()
    phone_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    ip: Mapped[str] = mapped_column(INET, nullable=False)
    outcome: Mapped[CustomerLoginOutcome] = mapped_column(
        enum_type(CustomerLoginOutcome, "outcome"), nullable=False
    )
    occurred_at: Mapped[datetime] = occurred_at_column()

    __table_args__ = (
        enum_check("outcome", CustomerLoginOutcome),
        Index("ix_customer_login_attempt_phone", "phone_hash", "occurred_at"),
        Index("ix_customer_login_attempt_ip", "ip", "occurred_at"),
    )
