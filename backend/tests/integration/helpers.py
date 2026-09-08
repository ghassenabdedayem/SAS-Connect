"""Aides communes aux tests d'API : jetons staff, session client via OTP + `/_dev/otp`."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import get_password_hasher
from app.domain.enums import Role, UserStatus
from tests.integration.factories import make_user

PASSWORD = "MotDePasse-Solide-2026"


async def staff_headers(
    client: httpx.AsyncClient, session: AsyncSession, settings: Settings, role: Role
) -> dict[str, str]:
    user = await make_user(
        session,
        role=role,
        status=UserStatus.ACTIF,
        password_hash=get_password_hasher(settings).hash(PASSWORD),
    )
    await session.commit()
    response = await client.post(
        "/api/v1/auth/staff/login", json={"username": user.username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def customer_session(
    client: httpx.AsyncClient, plate: str, phone: str, push_token: str | None = None
) -> dict[str, Any]:
    requested = await client.post(
        "/api/v1/auth/customer/otp/request", json={"plate": plate, "phone": phone}
    )
    assert requested.status_code == 202, requested.text
    dev = await client.get("/api/v1/_dev/otp", params={"phone": phone})
    assert dev.status_code == 200, dev.text
    verified = await client.post(
        "/api/v1/auth/customer/otp/verify",
        json={
            "plate": plate,
            "phone": phone,
            "code": dev.json()["code"],
            "device": {"platform": "ANDROID", "device_name": "Test", "push_token": push_token},
        },
    )
    assert verified.status_code == 200, verified.text
    body: dict[str, Any] = verified.json()
    body["headers"] = {"Authorization": f"Bearer {body['access_token']}"}
    return body


def order_payload(
    plate: str = "123 TU 4567",
    phone: str = "20 123 456",
    *,
    not_applicable: list[str] | None = None,
    release: tuple[str, str] | None = None,
    entry_date: str | None = None,
) -> dict[str, Any]:
    order: dict[str, Any] = {"not_applicable_steps": not_applicable or []}
    if release:
        order["release_min"], order["release_max"] = release
    if entry_date:
        order["entry_date"] = entry_date
    return {
        "customer": {"first_name": "Amine", "last_name": "Ben Salah", "phone": phone},
        "vehicle": {"plate": plate, "make": "Peugeot", "model": "208", "color": "Gris"},
        "order": order,
    }
