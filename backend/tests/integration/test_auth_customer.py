"""Authentification client OTP — SPECS §7.3, §7.4, §7.6, §8.2, §8.4, §10.4.

Critères d'acceptation phase B : 6 (parcours complet avec le mécanisme de développement),
7 (rate limiting envoi et vérification, numéro et IP), 8 (réponse identique plaque inconnue /
mauvais téléphone), 9 (révocation de tous les appareils), 10 (illisible en SQL), 11 (aucun code
OTP dans les logs).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import TokenCodec, get_password_hasher
from app.db.models import Customer, CustomerDevice, NotificationLog, OtpChallenge, Vehicle
from app.domain.enums import Role
from app.main import create_app
from tests.integration.conftest import client_from
from tests.integration.factories import make_user
from tests.integration.test_auth_staff import PASSWORD, bearer, login
from tests.settings_factory import make_settings

PLATE = "123 TU 4567"
PHONE = "20 123 456"
PHONE_E164 = "+21620123456"
DEVICE = {"platform": "ANDROID", "device_name": "Pixel de test"}


@pytest.fixture
async def seeded(app: FastAPI, session: AsyncSession) -> dict[str, Any]:
    """Un super admin, un client et un véhicule, via les propriétés chiffrantes."""
    settings: Settings = app.state.container.settings
    admin = await make_user(
        session, role=Role.SUPER_ADMIN, password_hash=get_password_hasher(settings).hash(PASSWORD)
    )
    customer = Customer(first_name="Amine", last_name="Ben Salah", created_by_user_id=admin.id)
    customer.phone = PHONE
    session.add(customer)
    await session.flush()
    vehicle = Vehicle(
        customer_id=customer.id, make="Peugeot", model="208", created_by_user_id=admin.id
    )
    vehicle.plate = PLATE
    session.add(vehicle)
    await session.commit()
    return {"admin": admin.username, "customer": customer, "vehicle": vehicle}


async def request_otp(
    client: httpx.AsyncClient, plate: str = PLATE, phone: str = PHONE
) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/customer/otp/request", json={"plate": plate, "phone": phone}
    )


async def read_dev_code(client: httpx.AsyncClient, phone: str = PHONE) -> str:
    response = await client.get("/api/v1/_dev/otp", params={"phone": phone})
    assert response.status_code == 200, response.text
    code: str = response.json()["code"]
    return code


async def verify(
    client: httpx.AsyncClient, code: str, plate: str = PLATE, phone: str = PHONE
) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/customer/otp/verify",
        json={"plate": plate, "phone": phone, "code": code, "device": DEVICE},
    )


async def customer_login(client: httpx.AsyncClient) -> dict[str, Any]:
    assert (await request_otp(client)).status_code == 202
    code = await read_dev_code(client)
    response = await verify(client, code)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def strip_request_id(response: httpx.Response) -> dict[str, Any]:
    body: dict[str, Any] = response.json()
    body.pop("request_id", None)
    return body


# --- Critère 8 : aucune énumération -----------------------------------------------------------


async def test_request_is_identical_for_unknown_plate_and_wrong_phone(
    client: httpx.AsyncClient, session: AsyncSession, seeded: dict[str, Any]
) -> None:
    known = await request_otp(client, PLATE, PHONE)
    unknown_plate = await request_otp(client, "999 TU 9999", PHONE)
    wrong_phone = await request_otp(client, PLATE, "20 999 999")
    assert known.status_code == unknown_plate.status_code == wrong_phone.status_code == 202
    assert (
        strip_request_id(known) == strip_request_id(unknown_plate) == strip_request_id(wrong_phone)
    )
    assert known.json() == {"message_key": "auth.otp.sent_if_match"}

    challenges = (await session.execute(select(OtpChallenge))).scalars().all()
    assert len(challenges) == 3
    assert sum(1 for c in challenges if c.is_phantom) == 2
    logs = (await session.execute(select(NotificationLog))).scalars().all()
    assert len(logs) == 1 and logs[0].status.value == "SENT" and logs[0].payload == {}


async def test_all_verification_failures_share_one_error(
    client: httpx.AsyncClient, session: AsyncSession, seeded: dict[str, Any]
) -> None:
    responses: list[httpx.Response] = []
    # Aucun challenge.
    responses.append(await verify(client, "123456", "111 TU 1111", "20 111 111"))
    # Plaque inconnue avec challenge fantôme.
    await request_otp(client, "222 TU 2222", "20 222 222")
    responses.append(await verify(client, "123456", "222 TU 2222", "20 222 222"))
    # Vrai challenge, mauvais code.
    await request_otp(client)
    good = await read_dev_code(client)
    wrong = "000000" if good != "000000" else "111111"
    responses.append(await verify(client, wrong))
    # Vrai challenge expiré.
    challenge = (
        await session.execute(
            select(OtpChallenge).where(OtpChallenge.customer_id == seeded["customer"].id)
        )
    ).scalar_one()
    challenge.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()
    responses.append(await verify(client, good))

    bodies = [strip_request_id(r) for r in responses]
    assert all(r.status_code == 401 for r in responses)
    assert all(b == bodies[0] for b in bodies)
    assert bodies[0]["code"] == "INVALID_OR_EXPIRED_CODE"


# --- Critère 6 : parcours complet -------------------------------------------------------------


async def test_full_login_flow_with_dev_otp_exposure(
    client: httpx.AsyncClient, session: AsyncSession, seeded: dict[str, Any], app_settings: Settings
) -> None:
    body = await customer_login(client)
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == app_settings.access_token_ttl_customer_seconds
    assert body["customer"]["first_name"] == "Amine"
    assert body["refresh_token"] and body["device_id"]

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    updated = await client.put(
        "/api/v1/me/device", json={"push_token": "ExponentPushToken[abc]"}, headers=headers
    )
    assert updated.status_code == 204
    device = await session.get(CustomerDevice, uuid.UUID(body["device_id"]))
    assert device is not None and device.push_token == "ExponentPushToken[abc]"

    # Le code est à usage unique.
    code = await read_dev_code(client)
    again = await verify(client, code)
    assert again.status_code == 401


async def test_second_request_within_cooldown_keeps_first_code(
    client: httpx.AsyncClient, seeded: dict[str, Any]
) -> None:
    assert (await request_otp(client)).status_code == 202
    first = await read_dev_code(client)
    assert (await request_otp(client)).status_code == 202
    assert await read_dev_code(client) == first
    assert (await verify(client, first)).status_code == 200


async def test_multiple_devices_are_independent(
    client: httpx.AsyncClient, seeded: dict[str, Any]
) -> None:
    first = await customer_login(client)
    second = await customer_login(client)
    assert first["device_id"] != second["device_id"]

    out = await client.post(
        "/api/v1/auth/customer/logout", json={"refresh_token": first["refresh_token"]}
    )
    assert out.status_code == 204
    assert (
        await client.post("/api/v1/auth/customer/logout", json={"refresh_token": "x"})
    ).status_code == 204

    first_headers = {"Authorization": f"Bearer {first['access_token']}"}
    second_headers = {"Authorization": f"Bearer {second['access_token']}"}
    assert (
        await client.put("/api/v1/me/device", json={}, headers=first_headers)
    ).status_code == 401
    assert (
        await client.put("/api/v1/me/device", json={}, headers=second_headers)
    ).status_code == 204


# --- Critère 7 : rate limiting ----------------------------------------------------------------


async def test_wrong_code_locks_challenge_after_max_attempts(
    client: httpx.AsyncClient, seeded: dict[str, Any], app_settings: Settings
) -> None:
    await request_otp(client)
    good = await read_dev_code(client)
    wrong = "000000" if good != "000000" else "111111"
    for _ in range(app_settings.otp_max_verify_attempts):
        assert (await verify(client, wrong)).status_code == 401
    locked = await verify(client, good)
    assert locked.status_code == 401 and locked.json()["code"] == "INVALID_OR_EXPIRED_CODE"


async def test_send_rate_limit_per_phone(
    client: httpx.AsyncClient, seeded: dict[str, Any], app_settings: Settings
) -> None:
    for _ in range(app_settings.otp_send_limit_per_phone_15m):
        assert (await request_otp(client)).status_code == 202
    blocked = await request_otp(client)
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"
    assert int(blocked.headers["retry-after"]) >= 1


async def test_send_rate_limit_per_ip_counts_unknown_plates(
    app: FastAPI, seeded: dict[str, Any], app_settings: Settings
) -> None:
    async with client_from(app, "203.0.113.7") as attacker:
        for i in range(app_settings.otp_send_limit_per_ip_15m):
            response = await request_otp(attacker, f"{i:03d} TU {i:04d}", f"20 {i:03d} 000")
            assert response.status_code == 202
        blocked = await request_otp(attacker, "500 TU 5000", "20 500 000")
    assert blocked.status_code == 429


async def test_verify_rate_limit_per_phone(
    client: httpx.AsyncClient, seeded: dict[str, Any], app_settings: Settings
) -> None:
    await request_otp(client)
    for _ in range(app_settings.otp_verify_limit_per_phone_15m):
        assert (await verify(client, "000000")).status_code == 401
    blocked = await verify(client, "000000")
    assert blocked.status_code == 429


async def test_verify_rate_limit_per_ip(
    app: FastAPI, seeded: dict[str, Any], app_settings: Settings
) -> None:
    async with client_from(app, "203.0.113.8") as attacker:
        for i in range(app_settings.otp_verify_limit_per_ip_15m):
            response = await verify(attacker, "000000", f"{i:03d} TU {i:04d}", f"20 {i:03d} 111")
            assert response.status_code == 401
        blocked = await verify(attacker, "000000", "600 TU 6000", "20 600 111")
    assert blocked.status_code == 429


# --- Refresh, rotation, déconnexion ------------------------------------------------------------


async def test_refresh_rotation_and_reuse_revokes_device(
    client: httpx.AsyncClient, seeded: dict[str, Any]
) -> None:
    first = await customer_login(client)
    refreshed = await client.post(
        "/api/v1/auth/customer/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert refreshed.status_code == 200, refreshed.text
    second = refreshed.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["device_id"] == first["device_id"]

    reuse = await client.post(
        "/api/v1/auth/customer/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert reuse.status_code == 401 and reuse.json()["code"] == "INVALID_REFRESH_TOKEN"
    # L'appareil entier est révoqué : nouveau refresh et jeton d'accès refusés.
    after = await client.post(
        "/api/v1/auth/customer/refresh", json={"refresh_token": second["refresh_token"]}
    )
    assert after.status_code == 401
    headers = {"Authorization": f"Bearer {second['access_token']}"}
    assert (await client.put("/api/v1/me/device", json={}, headers=headers)).status_code == 401


# --- Critère 9 : réinitialisation d'accès ----------------------------------------------------


async def test_admin_revoke_access_disconnects_all_devices(
    client: httpx.AsyncClient, seeded: dict[str, Any]
) -> None:
    phone_a = await customer_login(client)
    phone_b = await customer_login(client)
    admin_headers = bearer(await login(client, seeded["admin"]))
    customer_id = seeded["customer"].id

    revoked = await client.post(
        f"/api/v1/admin/customers/{customer_id}/revoke-access", headers=admin_headers
    )
    assert revoked.status_code == 204
    for session_body in (phone_a, phone_b):
        headers = {"Authorization": f"Bearer {session_body['access_token']}"}
        assert (await client.put("/api/v1/me/device", json={}, headers=headers)).status_code == 401
        refresh = await client.post(
            "/api/v1/auth/customer/refresh", json={"refresh_token": session_body["refresh_token"]}
        )
        assert refresh.status_code == 401

    missing = await client.post(
        f"/api/v1/admin/customers/{uuid.uuid4()}/revoke-access", headers=admin_headers
    )
    assert missing.status_code == 404

    # Le client peut se reconnecter ensuite (nouvel appareil).
    assert (await customer_login(client))["device_id"] not in (
        phone_a["device_id"],
        phone_b["device_id"],
    )


# --- Autorisation croisée --------------------------------------------------------------------


async def test_staff_token_is_refused_on_customer_routes(
    client: httpx.AsyncClient, seeded: dict[str, Any]
) -> None:
    headers = bearer(await login(client, seeded["admin"]))
    response = await client.put("/api/v1/me/device", json={}, headers=headers)
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHENTICATED"


async def test_agent_cannot_revoke_customer_access(
    client: httpx.AsyncClient, session: AsyncSession, seeded: dict[str, Any], app_settings: Settings
) -> None:
    agent = await make_user(
        session, role=Role.AGENT, password_hash=get_password_hasher(app_settings).hash(PASSWORD)
    )
    await session.commit()
    headers = bearer(await login(client, agent.username))
    response = await client.post(
        f"/api/v1/admin/customers/{seeded['customer'].id}/revoke-access", headers=headers
    )
    assert response.status_code == 403


async def test_forged_customer_token_for_unknown_device_is_refused(
    client: httpx.AsyncClient, app: FastAPI, seeded: dict[str, Any]
) -> None:
    container = app.state.container
    codec = TokenCodec(container.jwt_key, container.settings.jwt_issuer)
    token, _ = codec.issue(
        subject=seeded["customer"].id,
        typ="customer",
        role=Role.CLIENT,
        ttl_seconds=60,
        device_id=uuid.uuid4(),
    )
    response = await client.put(
        "/api/v1/me/device", json={}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401


# --- Validation des saisies ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("plate", "phone", "field"), [("ABC", PHONE, "plate"), (PLATE, "12", "phone")]
)
async def test_unnormalizable_input_is_422(
    client: httpx.AsyncClient, plate: str, phone: str, field: str
) -> None:
    response = await request_otp(client, plate, phone)
    assert response.status_code == 422
    assert response.json()["details"]["errors"][0]["field"] == field


# --- Critère 10 : illisible en SQL ; critère 11 : aucun code dans les logs -------------------


async def test_pii_and_otp_are_unreadable_in_database_and_logs(
    client: httpx.AsyncClient,
    session: AsyncSession,
    seeded: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    body = await customer_login(client)
    code = await read_dev_code(client)

    rows = (
        await session.execute(
            text(
                "SELECT c.phone_encrypted, c.phone_hash, v.plate_encrypted, v.plate_hash, "
                "o.code_hash FROM customer c JOIN vehicle v ON v.customer_id = c.id "
                "JOIN otp_challenge o ON o.customer_id = c.id"
            )
        )
    ).all()
    assert rows
    for phone_encrypted, phone_hash, plate_encrypted, plate_hash, code_hash in rows:
        for column in (phone_encrypted, phone_hash, plate_encrypted, plate_hash, code_hash):
            assert "20123456" not in column
            assert "4567" not in column
            assert code not in column
        assert len(phone_hash) == 64 and len(code_hash) == 64

    everything = (
        "\n".join(
            f"{key}={value}" for record in caplog.records for key, value in record.__dict__.items()
        )
        + caplog.text
    )
    assert code not in everything
    assert PHONE_E164 not in everything
    assert "20123456" not in everything
    assert body["access_token"] not in everything


async def test_dev_route_absent_when_exposure_disabled(
    app_settings: Settings, session: AsyncSession
) -> None:
    disabled = create_app(app_settings.model_copy(update={"dev_otp_exposure_enabled": False}))
    transport = httpx.ASGITransport(app=disabled, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/_dev/otp", params={"phone": PHONE})
    assert response.status_code == 404
    assert disabled.state.container.dev_otp_store is None


def test_startup_refused_with_exposure_outside_local() -> None:
    from app.core.config import ConfigurationError

    settings = make_settings(app_env="staging", dev_otp_exposure_enabled=True, cookie_secure=True)
    with pytest.raises(ConfigurationError):
        create_app(settings)


# --- Authentification par mot de passe -------------------------------------------------------
# Écart signalé (PROGRESS.md 2026-09-13) : en plus de l'OTP ci-dessus (aucune passerelle SMS
# retenue pour le démarrage), décision du propriétaire du projet.

CUSTOMER_PASSWORD = "Mdp-Client-Temporaire-01"


async def set_customer_password(
    session: AsyncSession,
    customer: Customer,
    app_settings: Settings,
    password: str = CUSTOMER_PASSWORD,
) -> None:
    customer.password_hash = get_password_hasher(app_settings).hash(password)
    await session.commit()


async def login_password(
    client: httpx.AsyncClient,
    plate: str = PLATE,
    phone: str = PHONE,
    password: str = CUSTOMER_PASSWORD,
) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/customer/login",
        json={"plate": plate, "phone": phone, "password": password, "device": DEVICE},
    )


async def test_login_with_password_success(
    client: httpx.AsyncClient, session: AsyncSession, seeded: dict[str, Any], app_settings: Settings
) -> None:
    await set_customer_password(session, seeded["customer"], app_settings)
    response = await login_password(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["customer"]["id"] == str(seeded["customer"].id)
    assert "access_token" in body and "refresh_token" in body


async def test_login_with_password_wrong_password_and_unknown_identity_share_one_error(
    client: httpx.AsyncClient, session: AsyncSession, seeded: dict[str, Any], app_settings: Settings
) -> None:
    await set_customer_password(session, seeded["customer"], app_settings)
    wrong_password = await login_password(client, password="pas-le-bon-mot-de-passe")
    unknown_plate = await login_password(client, plate="999 TU 9999")
    unknown_phone = await login_password(client, phone="20 999 999")
    for response in (wrong_password, unknown_plate, unknown_phone):
        assert response.status_code == 401
        assert response.json()["code"] == "INVALID_CREDENTIALS"


async def test_login_with_password_when_none_assigned(
    client: httpx.AsyncClient, seeded: dict[str, Any]
) -> None:
    """Client créé (ou migré) sans mot de passe : refus générique, pas de distinction observable."""
    response = await login_password(client)
    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_CREDENTIALS"


async def test_login_password_rate_limit_per_phone(
    client: httpx.AsyncClient, seeded: dict[str, Any], app_settings: Settings
) -> None:
    for _ in range(app_settings.customer_login_limit_per_phone_15m):
        assert (await login_password(client, password="x")).status_code == 401
    blocked = await login_password(client, password="x")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"


async def test_login_password_rate_limit_per_ip(
    app: FastAPI, seeded: dict[str, Any], app_settings: Settings
) -> None:
    async with client_from(app, "203.0.113.9") as attacker:
        for i in range(app_settings.customer_login_limit_per_ip_15m):
            response = await login_password(
                attacker, plate=f"{i:03d} TU {i:04d}", phone=f"20 {i:03d} 222", password="x"
            )
            assert response.status_code == 401
        blocked = await login_password(
            attacker, plate="700 TU 7000", phone="20 700 222", password="x"
        )
    assert blocked.status_code == 429


async def test_create_customer_returns_password_usable_to_login(
    client: httpx.AsyncClient, seeded: dict[str, Any]
) -> None:
    headers = bearer(await login(client, seeded["admin"]))
    created = await client.post(
        "/api/v1/customers",
        json={"first_name": "Sami", "last_name": "Trabelsi", "phone": "20 555 666"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    temporary_password = body["temporary_password"]
    assert temporary_password and len(temporary_password) >= 8

    customer_id = body["id"]
    vehicle = await client.post(
        f"/api/v1/customers/{customer_id}/vehicles",
        json={"plate": "741 TU 8520", "make": "Kia", "model": "Picanto"},
        headers=headers,
    )
    assert vehicle.status_code == 201, vehicle.text

    logged_in = await login_password(
        client, plate="741 TU 8520", phone="20 555 666", password=temporary_password
    )
    assert logged_in.status_code == 200, logged_in.text


async def test_reset_customer_password_invalidates_the_previous_one(
    client: httpx.AsyncClient, session: AsyncSession, seeded: dict[str, Any], app_settings: Settings
) -> None:
    await set_customer_password(session, seeded["customer"], app_settings)
    assert (await login_password(client)).status_code == 200

    headers = bearer(await login(client, seeded["admin"]))
    reset = await client.post(
        f"/api/v1/customers/{seeded['customer'].id}/reset-password", headers=headers
    )
    assert reset.status_code == 200, reset.text
    new_password = reset.json()["temporary_password"]
    assert new_password != CUSTOMER_PASSWORD

    assert (await login_password(client)).status_code == 401
    assert (await login_password(client, password=new_password)).status_code == 200
