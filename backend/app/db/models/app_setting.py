"""Réglages applicatifs modifiables par le super admin (SPECS §4.4 bis).

Une ligne par réglage, valeur booléenne. Ce n'est pas une donnée métier : la table est
mutable et ne porte pas d'historique append-only, seulement l'auteur et la date du dernier
changement.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, fk, updated_at_column

#: Clé du module « statut de règlement » (SPECS §4.4 bis).
PAYMENT_MODULE_KEY = "payment_module_enabled"


class AppSetting(Base):
    __tablename__ = "app_setting"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(fk("app_user.id"))
    updated_at: Mapped[datetime] = updated_at_column()
