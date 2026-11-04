"""Fabrique de l'application FastAPI.

Démarrage : ``uvicorn app.main:create_app --factory``. Les gardes-fous de configuration
(SPECS §10.4) s'exécutent avant l'ouverture du port ; une configuration invalide lève
:class:`ConfigurationError` et l'application ne démarre pas.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.routers import (
    admin,
    admin_customers,
    admin_users,
    app_config,
    auth_customer,
    auth_staff,
    customers,
    dev,
    health,
    me,
    repair_orders,
)
from app.core.config import Settings, check_startup_guards, get_settings
from app.core.container import build_container
from app.core.logging import configure_logging
from app.core.request_id import RequestIdMiddleware

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"


def build_api_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    router.include_router(health.router)
    router.include_router(app_config.router)
    router.include_router(auth_staff.router)
    router.include_router(auth_customer.router)
    router.include_router(me.router)
    router.include_router(repair_orders.router)
    router.include_router(customers.router)
    router.include_router(admin.router)
    router.include_router(admin_users.router)
    router.include_router(admin_customers.router)
    if settings.dev_otp_exposure_active:
        # SPECS §7.7 / §10.4 : jamais monté hors APP_ENV=local + DEV_OTP_EXPOSURE_ENABLED=true.
        router.include_router(dev.router)
    return router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    warnings = check_startup_guards(settings)
    configure_logging(settings)
    for warning in warnings:
        logger.warning(warning)

    container = build_container(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "application started",
            extra={"app_env": settings.app_env.value, "version": settings.app_version},
        )
        try:
            yield
        finally:
            await container.engine.dispose()

    app = FastAPI(
        title="SAS-Connect API",
        version=settings.app_version,
        docs_url=f"{API_PREFIX}/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.container = container
    app.add_middleware(RequestIdMiddleware)
    # SPECS §10.5 : origines explicitement listées dans CORS_ORIGINS. Ajouté en dernier donc
    # exécuté en premier : la requête OPTIONS de contrôle préalable est traitée d'abord.
    origins = settings.cors_origin_list
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    register_exception_handlers(app)
    app.include_router(build_api_router(settings), prefix=API_PREFIX)
    return app
