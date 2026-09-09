"""Interrupteur des modules optionnels (SPECS §4.4 bis) : lecture publique, bascule réservée
au super admin, écriture du module coupée quand il est désactivé."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.enums import Role
from tests.integration.helpers import order_payload, staff_headers


@pytest.fixture
async def agent(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> dict[str, str]:
    return await staff_headers(client, session, app_settings, Role.AGENT)


@pytest.fixture
async def admin(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> dict[str, str]:
    return await staff_headers(client, session, app_settings, Role.SUPER_ADMIN)


async def test_app_config_is_public_and_enabled_by_default(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/app-config")
    assert response.status_code == 200
    assert response.json() == {"payment_module_enabled": True}


async def test_only_super_admin_reads_and_writes_settings(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str]
) -> None:
    assert (await client.get("/api/v1/admin/settings")).status_code == 401
    assert (await client.get("/api/v1/admin/settings", headers=agent)).status_code == 403
    assert (
        await client.put(
            "/api/v1/admin/settings", json={"payment_module_enabled": False}, headers=agent
        )
    ).status_code == 403
    assert (await client.get("/api/v1/admin/settings", headers=admin)).status_code == 200


async def test_disabling_payment_module_blocks_writes_and_is_reversible(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str]
) -> None:
    order = (await client.post("/api/v1/repair-orders", json=order_payload(), headers=agent)).json()
    url = f"/api/v1/repair-orders/{order['id']}/payment-status"

    paid = await client.put(url, json={"payment_status": "ACOMPTE_VERSE"}, headers=agent)
    assert paid.status_code == 200

    off = await client.put(
        "/api/v1/admin/settings", json={"payment_module_enabled": False}, headers=admin
    )
    assert off.status_code == 200 and off.json()["payment_module_enabled"] is False
    assert (await client.get("/api/v1/app-config")).json()["payment_module_enabled"] is False

    blocked = await client.put(url, json={"payment_status": "REGLE"}, headers=agent)
    assert blocked.status_code == 403 and blocked.json()["code"] == "MODULE_DISABLED"

    # Rien n'est perdu : la donnée existante reste lisible et l'historique intact.
    detail = (await client.get(f"/api/v1/repair-orders/{order['id']}", headers=agent)).json()
    assert detail["payment_status"] == "ACOMPTE_VERSE"
    assert len(detail["payment_history"]) == 1

    on = await client.put(
        "/api/v1/admin/settings", json={"payment_module_enabled": True}, headers=admin
    )
    assert on.status_code == 200 and on.json()["payment_module_enabled"] is True
    assert (
        await client.put(url, json={"payment_status": "REGLE"}, headers=agent)
    ).status_code == 200
