"""Routes client `/me` (SPECS §7.4) et notifications (SPECS §11, repli SMS)."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import CustomerDevice, NotificationLog
from app.domain.enums import Role
from tests.integration.helpers import customer_session, order_payload, staff_headers

PLATE, PHONE = "123 TU 4567", "20 123 456"
OTHER_PLATE, OTHER_PHONE = "555 TU 6666", "55 000 000"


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


@pytest.fixture
async def orders(
    client: httpx.AsyncClient, agent: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    mine = await client.post(
        "/api/v1/repair-orders",
        json=order_payload(PLATE, PHONE, not_applicable=["PEINTURE"]),
        headers=agent,
    )
    other = await client.post(
        "/api/v1/repair-orders", json=order_payload(OTHER_PLATE, OTHER_PHONE), headers=agent
    )
    assert mine.status_code == 201 and other.status_code == 201
    return mine.json(), other.json()


def walk(obj: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            keys |= walk(v)
    elif isinstance(obj, list):
        for v in obj:
            keys |= walk(v)
    return keys


async def test_customer_reads_only_own_data_without_internal_fields(
    client: httpx.AsyncClient,
    orders: tuple[dict[str, Any], dict[str, Any]],
    agent: dict[str, str],
    admin: dict[str, str],
) -> None:
    mine, other = orders
    me = await customer_session(client, PLATE, PHONE, push_token="ExponentPushToken[me]")
    headers = me["headers"]

    profile = await client.get("/api/v1/me", headers=headers)
    assert profile.status_code == 200 and profile.json()["device"]["push_enabled"] is True

    vehicles = await client.get("/api/v1/me/vehicles", headers=headers)
    assert vehicles.status_code == 200
    assert [v["plate"] for v in vehicles.json()] == [PLATE]
    assert vehicles.json()[0]["active_order"]["id"] == mine["id"]

    detail = await client.get(f"/api/v1/me/repair-orders/{mine['id']}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert {s["step"]: s["state"] for s in body["steps"]}["PEINTURE"] == "NOT_APPLICABLE"
    forbidden_keys = {
        "author",
        "comment",
        "author_user_id",
        "created_by_user_id",
        "cost",
        "amount",
        "price",
        "supplier",
        "insurer",
        "phone",
    }
    assert not (walk(body) & forbidden_keys), walk(body) & forbidden_keys

    # Correction admin invisible en tant que telle : type aplati en CHANGEMENT.
    await client.post(
        f"/api/v1/repair-orders/{mine['id']}/advance",
        json={"expected_status": "DIAGNOSTIC"},
        headers=agent,
    )
    await client.post(
        f"/api/v1/admin/repair-orders/{mine['id']}/correct-status",
        json={"to_status": "DIAGNOSTIC", "comment": "secret interne"},
        headers=admin,
    )
    detail = (await client.get(f"/api/v1/me/repair-orders/{mine['id']}", headers=headers)).json()
    assert [h["transition_type"] for h in detail["status_history"]] == [
        "CREATION",
        "CHANGEMENT",
        "CHANGEMENT",
    ]
    assert "secret interne" not in detail.__repr__()

    # Ressources d'un autre client : 404, jamais 403.
    assert (
        await client.get(f"/api/v1/me/repair-orders/{other['id']}", headers=headers)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/me/vehicles/{other['vehicle']['id']}", headers=headers)
    ).status_code == 404
    own_vehicle = await client.get(f"/api/v1/me/vehicles/{mine['vehicle']['id']}", headers=headers)
    assert own_vehicle.status_code == 200 and own_vehicle.json()["orders_count"] == 1

    # Jeton staff refusé sur /me ; jeton client refusé sur les routes staff.
    assert (await client.get("/api/v1/me/vehicles", headers=agent)).status_code == 401
    assert (await client.get("/api/v1/repair-orders", headers=headers)).status_code == 401


async def test_notifications_push_then_sms_fallback(
    client: httpx.AsyncClient,
    orders: tuple[dict[str, Any], dict[str, Any]],
    agent: dict[str, str],
    admin: dict[str, str],
    session: AsyncSession,
) -> None:
    mine, other = orders
    # Client sans appareil : la création a déclenché un SMS de repli.
    logs = (
        (
            await session.execute(
                select(NotificationLog).where(NotificationLog.repair_order_id == mine["id"])
            )
        )
        .scalars()
        .all()
    )
    assert [(log.channel.value, log.template_key, log.status.value) for log in logs] == [
        ("SMS", "ORDER_CREATED", "SENT")
    ]
    assert logs[0].recipient_masked == "+216*****456" and "4567" not in str(logs[0].payload)

    # Deux appareils avec jeton push : un push par appareil, plus de SMS.
    first = await customer_session(client, PLATE, PHONE, push_token="ExponentPushToken[a]")
    second = await customer_session(client, PLATE, PHONE, push_token="ExponentPushToken[b]")
    assert first["device_id"] != second["device_id"]

    advanced = await client.post(
        f"/api/v1/repair-orders/{mine['id']}/advance",
        json={"expected_status": "DIAGNOSTIC"},
        headers=agent,
    )
    assert advanced.status_code == 200
    window = await client.put(
        f"/api/v1/repair-orders/{mine['id']}/release-window",
        json={"release_min": "2026-09-20", "release_max": "2026-09-22"},
        headers=agent,
    )
    assert window.status_code == 200
    payment = await client.put(
        f"/api/v1/repair-orders/{mine['id']}/payment-status",
        json={"payment_status": "REGLE"},
        headers=agent,
    )
    assert payment.status_code == 200  # pas de notification sur le règlement

    logs = (
        (
            await session.execute(
                select(NotificationLog)
                .where(NotificationLog.repair_order_id == mine["id"])
                .order_by(NotificationLog.created_at)
            )
        )
        .scalars()
        .all()
    )
    pushes = [log for log in logs if log.channel.value == "PUSH"]
    assert [log.template_key for log in pushes] == [
        "STATUS_CHANGED",
        "STATUS_CHANGED",
        "RELEASE_WINDOW_CHANGED",
        "RELEASE_WINDOW_CHANGED",
    ]
    assert all(log.status.value == "SENT" and log.provider == "LOG" for log in pushes)
    assert {log.device_id for log in pushes} == {first["device_id"], second["device_id"]} or len(
        {str(log.device_id) for log in pushes}
    ) == 2
    assert sum(1 for log in logs if log.channel.value == "SMS") == 1
    assert pushes[2].payload["window"] == "du 20 sept. au 22 sept."

    # Correction admin → notification neutre ; annulation → ORDER_CANCELLED.
    await client.post(
        f"/api/v1/admin/repair-orders/{mine['id']}/correct-status",
        json={"to_status": "DIAGNOSTIC", "comment": "x"},
        headers=admin,
    )
    await client.post(
        f"/api/v1/admin/repair-orders/{mine['id']}/cancel", json={"comment": "x"}, headers=admin
    )
    templates = [
        log.template_key
        for log in (
            await session.execute(
                select(NotificationLog)
                .where(NotificationLog.repair_order_id == mine["id"])
                .order_by(NotificationLog.created_at)
            )
        ).scalars()
        if log.channel.value == "PUSH"
    ]
    assert templates[-4:] == [
        "STATUS_CHANGED",
        "STATUS_CHANGED",
        "ORDER_CANCELLED",
        "ORDER_CANCELLED",
    ]

    # Admin : journal consultable et filtrable ; agent refusé.
    listing = await client.get(
        "/api/v1/admin/notifications",
        params={"repair_order_id": mine["id"], "channel": "PUSH"},
        headers=admin,
    )
    assert listing.status_code == 200 and listing.json()["total"] == 8
    assert (await client.get("/api/v1/admin/notifications", headers=agent)).status_code == 403


async def test_notification_failure_never_breaks_the_action(
    client: httpx.AsyncClient,
    orders: tuple[dict[str, Any], dict[str, Any]],
    agent: dict[str, str],
    app: Any,
    session: AsyncSession,
) -> None:
    mine, _ = orders
    await customer_session(client, PLATE, PHONE, push_token="ExponentPushToken[fail]")

    class BrokenPush:
        provider_name = "BROKEN"

        async def send_batch(self, messages: list[Any]) -> list[Any]:
            raise RuntimeError("push service down")

        async def check_receipts(self, ticket_ids: list[str]) -> dict[str, Any]:
            return {}

    app.state.container.push_sender = BrokenPush()
    advanced = await client.post(
        f"/api/v1/repair-orders/{mine['id']}/advance",
        json={"expected_status": "DIAGNOSTIC"},
        headers=agent,
    )
    assert advanced.status_code == 200 and advanced.json()["current_status"] == "DEVIS"
    failed = (
        (
            await session.execute(
                select(NotificationLog).where(
                    NotificationLog.repair_order_id == mine["id"], NotificationLog.channel == "PUSH"
                )
            )
        )
        .scalars()
        .all()
    )
    assert (
        len(failed) == 1
        and failed[0].status.value == "FAILED"
        and failed[0].error_code == "SENDER_ERROR"
    )


async def test_unregistered_device_loses_push_token(
    client: httpx.AsyncClient,
    orders: tuple[dict[str, Any], dict[str, Any]],
    agent: dict[str, str],
    app: Any,
    session: AsyncSession,
) -> None:
    from uuid import UUID

    from app.ports.push_sender import PushResult

    mine, _ = orders
    me = await customer_session(client, PLATE, PHONE, push_token="ExponentPushToken[gone]")

    class Unregistering:
        provider_name = "FAKE_EXPO"

        async def send_batch(self, messages: list[Any]) -> list[PushResult]:
            return [
                PushResult(
                    device_id=m.device_id, status="UNREGISTERED", error_code="DeviceNotRegistered"
                )
                for m in messages
            ]

        async def check_receipts(self, ticket_ids: list[str]) -> dict[str, PushResult]:
            return {}

    app.state.container.push_sender = Unregistering()
    await client.post(
        f"/api/v1/repair-orders/{mine['id']}/advance",
        json={"expected_status": "DIAGNOSTIC"},
        headers=agent,
    )
    device = await session.get(CustomerDevice, UUID(me["device_id"]))
    assert device is not None and device.push_token is None
    assert (
        device.push_disabled_reason is not None
        and device.push_disabled_reason.value == "DEVICE_NOT_REGISTERED"
    )
    assert device.revoked_at is None  # l'appareil reste authentifié
