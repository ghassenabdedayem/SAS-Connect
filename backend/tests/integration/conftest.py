"""Harnais d'intégration : PostgreSQL réel (`sasconnect_test`), migrations Alembic en
sous-processus (downgrade base → upgrade head une fois par session), transaction externe annulée
après chaque test, session liée par savepoint (D-38)."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.api.deps import get_session
from app.core.config import Settings
from app.main import create_app
from tests.settings_factory import make_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://sasconnect_app:app@localhost:5432/sasconnect_test"
)
TEST_MIGRATION_DATABASE_URL = os.environ.get(
    "TEST_MIGRATION_DATABASE_URL",
    "postgresql+asyncpg://sasconnect_owner:owner@localhost:5432/sasconnect_test",
)


def alembic_env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "APP_ENV": "test",
            "DATABASE_URL": TEST_DATABASE_URL,
            "MIGRATION_DATABASE_URL": TEST_MIGRATION_DATABASE_URL,
            "DEV_OTP_EXPOSURE_ENABLED": "false",
        }
    )
    return env


def run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=alembic_env(),
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    for command in (("downgrade", "base"), ("upgrade", "head")):
        result = run_alembic(*command)
        if result.returncode != 0:
            pytest.fail(
                f"alembic {' '.join(command)} failed\n{result.stdout}\n{result.stderr}",
                pytrace=False,
            )


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def owner_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(TEST_MIGRATION_DATABASE_URL)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def db_connection(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


@pytest.fixture
def session_factory(db_connection: AsyncConnection) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_connection,
        expire_on_commit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )


@pytest.fixture
async def session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


# --- Application HTTP -----------------------------------------------------------------------


@pytest.fixture
def app_settings() -> Settings:
    return make_settings(
        database_url=TEST_DATABASE_URL,
        migration_database_url=TEST_MIGRATION_DATABASE_URL,
        dev_otp_exposure_enabled=True,
        # Argon2 allégé pour les tests ; les défauts de production restent dans Settings.
        argon2_time_cost=1,
        argon2_memory_kib=8192,
        argon2_parallelism=1,
        otp_send_limit_per_phone_15m=3,
        otp_send_limit_per_ip_15m=10,
        otp_verify_limit_per_phone_15m=15,
        staff_login_limit_per_user_15m=5,
    )


@pytest.fixture
def app(
    app_settings: Settings,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
) -> FastAPI:
    application = create_app(app_settings)

    async def _override_session() -> AsyncIterator[AsyncSession]:
        yield session

    application.dependency_overrides[get_session] = _override_session
    # Les tâches d'arrière-plan (envoi post-commit) ouvrent leur session ici : même connexion.
    application.state.container.session_factory = session_factory
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def client_from(app: FastAPI, ip: str) -> httpx.AsyncClient:
    """Client HTTP vu depuis une autre adresse IP (rate limiting par IP)."""
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False, client=(ip, 12345))
    return httpx.AsyncClient(transport=transport, base_url="http://test")
