"""Socle HTTP : identifiant de requête, enveloppe d'erreur, `/health` dégradé, masquage des logs."""

from __future__ import annotations

import logging

import httpx
import pytest

from app.core.logging import MaskingFilter
from app.main import create_app
from tests.settings_factory import make_settings


@pytest.fixture
def client() -> httpx.AsyncClient:
    app = create_app(make_settings())
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_health_reports_degraded_when_database_unreachable(
    client: httpx.AsyncClient,
) -> None:
    async with client:
        response = await client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable", "version": "dev"}


async def test_request_id_is_generated_and_returned(client: httpx.AsyncClient) -> None:
    async with client:
        response = await client.get("/api/v1/health")
    assert len(response.headers["x-request-id"]) == 32


async def test_request_id_from_client_is_kept_when_valid(client: httpx.AsyncClient) -> None:
    async with client:
        response = await client.get("/api/v1/health", headers={"X-Request-Id": "abc-123-XYZ"})
    assert response.headers["x-request-id"] == "abc-123-XYZ"


async def test_request_id_from_client_is_replaced_when_invalid(client: httpx.AsyncClient) -> None:
    async with client:
        response = await client.get("/api/v1/health", headers={"X-Request-Id": "bad id!"})
    assert response.headers["x-request-id"] != "bad id!"


async def test_unknown_route_uses_error_envelope(client: httpx.AsyncClient) -> None:
    async with client:
        response = await client.get("/api/v1/does-not-exist")
    body = response.json()
    assert response.status_code == 404
    assert body["code"] == "NOT_FOUND"
    assert body["request_id"] == response.headers["x-request-id"]
    assert set(body) == {"code", "message", "details", "request_id"}


def test_docs_disabled_in_production() -> None:
    from tests.settings_factory import random_key

    settings = make_settings(
        app_env="staging",
        cookie_secure=True,
        pii_encryption_key=random_key(),
        lookup_hash_pepper=random_key(),
        otp_hash_pepper=random_key(),
        jwt_signing_key=random_key(),
    )
    assert settings.docs_enabled is True
    production = settings.model_copy(update={"app_env": "production"})
    assert production.docs_enabled is False


def test_masking_filter_hides_query_parameters_in_access_logs() -> None:
    """Le journal d'accès uvicorn contient le chemin complet : `/_dev/otp?phone=…` est masqué."""
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", "/api/v1/_dev/otp?phone=20123456&x=1", "1.1", 200),
        None,
    )
    MaskingFilter().filter(record)
    assert "20123456" not in record.getMessage()
    assert "phone=***&x=1" in record.getMessage()


def test_masking_filter_hides_sensitive_extra_fields() -> None:
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "msg", None, None)
    record.code = "123456"
    record.phone = "+21612345678"
    record.phone_masked = "+216*****678"
    MaskingFilter().filter(record)
    assert record.code == "***"
    assert record.phone == "***"
    assert record.phone_masked == "+216*****678"
