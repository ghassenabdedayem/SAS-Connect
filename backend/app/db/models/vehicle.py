"""Table ``vehicle`` (SPECS §4.3)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CHAR, CheckConstraint, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at_column, fk, updated_at_column, uuid_pk
from app.db.pii import pii


class Vehicle(Base):
    __tablename__ = "vehicle"

    id: Mapped[uuid.UUID] = uuid_pk()
    customer_id: Mapped[uuid.UUID] = mapped_column(fk("customer.id"), nullable=False, index=True)
    # Saisie d'origine (trim uniquement), chiffrée, pour l'affichage (SPECS §9.1).
    plate_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    # HMAC de la plaque normalisée. Unique en v1 [Q-09].
    plate_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    make: Mapped[str] = mapped_column(String(60), nullable=False)
    model: Mapped[str] = mapped_column(String(60), nullable=False)
    color: Mapped[str | None] = mapped_column(String(40))
    year: Mapped[int | None] = mapped_column(SmallInteger)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(fk("app_user.id"), nullable=False)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (CheckConstraint("year BETWEEN 1950 AND 2100", name="year_range"),)

    @property
    def plate(self) -> str:
        """Immatriculation telle que saisie (affichage), déchiffrée à la demande."""
        return pii().decrypt_plate(self.plate_encrypted)

    @plate.setter
    def plate(self, raw: str) -> None:
        """Chiffre la saisie d'origine et calcule le hash de la forme normalisée (SPECS §9.1)."""
        self.plate_encrypted, self.plate_hash = pii().encrypt_plate(raw)
