"""Environnement Alembic (asynchrone, asyncpg).

- L'URL vient de ``MIGRATION_DATABASE_URL`` (rôle propriétaire, SPECS §4.5).
- Le nom et le mot de passe du rôle applicatif sont extraits de ``DATABASE_URL`` et exposés aux
  migrations via ``context.config.attributes`` (création du rôle si absent, GRANTs).
- L'index d'expression ``ix_customer_name_trgm`` est créé en SQL brut ; il est exclu de la
  comparaison autogenerate.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig
from typing import Any

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import get_settings
from app.db import models  # noqa: F401  — enregistre toutes les tables
from app.db.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
config.set_main_option(
    "sqlalchemy.url", settings.migration_database_url.get_secret_value().replace("%", "%%")
)
app_url = make_url(settings.database_url.get_secret_value())
config.attributes["app_role_name"] = app_url.username or "sasconnect_app"
config.attributes["app_role_password"] = app_url.password or ""

target_metadata = Base.metadata

RAW_SQL_INDEXES = {"ix_customer_name_trgm"}


def include_object(
    obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any
) -> bool:
    if type_ == "index" and name in RAW_SQL_INDEXES:
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
