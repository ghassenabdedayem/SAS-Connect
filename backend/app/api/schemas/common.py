"""Schémas partagés : pagination, références (SPECS §7.1, §7.2)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class AuthorRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str


class MessageOut(BaseModel):
    message_key: str


class AppConfigOut(BaseModel):
    """Réglages de module lisibles sans authentification : ils ne pilotent que l'affichage
    des frontends, le contrôle d'accès restant serveur (SPECS §4.4 bis)."""

    payment_module_enabled: bool


class AppSettingsIn(BaseModel):
    payment_module_enabled: bool
