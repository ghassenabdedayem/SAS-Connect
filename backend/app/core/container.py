"""Assemblage des dépendances au démarrage, selon la configuration (SPECS §10)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.session import create_engine, create_session_factory


@dataclass
class Container:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]


def build_container(settings: Settings) -> Container:
    engine = create_engine(settings.database_url.get_secret_value())
    return Container(
        settings=settings,
        engine=engine,
        session_factory=create_session_factory(engine),
    )
