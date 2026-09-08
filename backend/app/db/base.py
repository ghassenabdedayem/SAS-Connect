"""Base déclarative, convention de nommage (SPECS §4.1) et aides de colonnes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import sqlalchemy as sa
from sqlalchemy import CheckConstraint, DateTime, MetaData, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def utcnow() -> datetime:
    return datetime.now(UTC)


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        sa.Uuid, primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


def created_at_column() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()")
    )


def updated_at_column() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
        server_default=text("now()"),
    )


def occurred_at_column() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()")
    )


def enum_type(enum_cls: type[StrEnum], name: str) -> sa.Enum:
    """VARCHAR(32) typé côté Python par l'énumération. La contrainte CHECK est déclarée
    séparément par :func:`enum_check` (SPECS §4.1 : VARCHAR + CHECK, pas de type ENUM)."""
    return sa.Enum(
        enum_cls,
        name=name,
        native_enum=False,
        length=32,
        create_constraint=False,
        validate_strings=True,
        values_callable=lambda e: [m.value for m in e],
    )


def enum_check(
    column: str,
    enum_cls: type[StrEnum] | None = None,
    *,
    values: list[str] | None = None,
    name: str | None = None,
) -> CheckConstraint:
    allowed: list[str] = values if values is not None else [m.value for m in enum_cls or ()]
    rendered = ", ".join(f"'{v}'" for v in allowed)
    return CheckConstraint(f"{column} IN ({rendered})", name=name or f"{column}_enum")


def fk(target: str, **kwargs: Any) -> sa.ForeignKey:
    return sa.ForeignKey(target, **kwargs)
