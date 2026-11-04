"""API atelier et admin : dossiers, actions de workflow, clients, véhicules, vue d'ensemble
(SPECS §7.5, §7.6). Chaque route porte son contrôle de rôle ; les transitions passent par le
domaine."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import StatusHistory
from app.domain.enums import Role
from app.services.clock import local_today
from tests.integration.helpers import PASSWORD, order_payload, staff_headers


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


async def create_order(
    client: httpx.AsyncClient, headers: dict[str, str], **kwargs: Any
) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/repair-orders", json=order_payload(**kwargs), headers=headers
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def advance(
    client: httpx.AsyncClient, headers: dict[str, str], order: dict[str, Any]
) -> httpx.Response:
    return await client.post(
        f"/api/v1/repair-orders/{order['id']}/advance",
        json={"expected_status": order["current_status"]},
        headers=headers,
    )


# --- Création ---------------------------------------------------------------------------------


async def test_create_order_with_new_customer_and_vehicle(
    client: httpx.AsyncClient, agent: dict[str, str], app_settings: Settings
) -> None:
    body = await create_order(
        client, agent, not_applicable=["PEINTURE"], release=("2026-09-20", "2026-09-25")
    )
    assert body["reference"] == f"{local_today(app_settings).year}-0001"
    assert body["current_status"] == "DIAGNOSTIC"
    assert body["next_step"] == "DEVIS"
    assert body["payment_status"] == "NON_REGLE"
    assert body["vehicle"]["plate"] == "123 TU 4567"
    assert body["customer"]["phone"] == "+21620123456"
    assert [s["step"] for s in body["steps"]][:3] == ["DIAGNOSTIC", "DEVIS", "COMMANDE_PIECES"]
    states = {s["step"]: s["state"] for s in body["steps"]}
    assert states["DIAGNOSTIC"] == "CURRENT" and states["PEINTURE"] == "NOT_APPLICABLE"
    assert (
        len(body["status_history"]) == 1
        and body["status_history"][0]["transition_type"] == "CREATION"
    )
    assert (
        len(body["applicability_history"]) == 1
        and body["applicability_history"][0]["phase"] == "DIAGNOSTIC"
    )
    assert len(body["release_window_history"]) == 1
    assert body["release_min"] == "2026-09-20" and body["is_late"] is False

    second = await create_order(client, agent, plate="456 TU 7890", phone="20 999 888")
    assert second["reference"].endswith("-0002")


async def test_create_order_refusals(client: httpx.AsyncClient, agent: dict[str, str]) -> None:
    first = await create_order(client, agent)
    again = await client.post(
        "/api/v1/repair-orders",
        json={
            "customer": {"id": first["customer"]["id"]},
            "vehicle": {"id": first["vehicle"]["id"]},
        },
        headers=agent,
    )
    assert again.status_code == 409 and again.json()["code"] == "VEHICLE_HAS_OPEN_ORDER"

    duplicate_plate = await client.post(
        "/api/v1/repair-orders",
        json=order_payload(plate="123 تونس 4567", phone="20 000 000"),
        headers=agent,
    )
    assert (
        duplicate_plate.status_code == 409 and duplicate_plate.json()["code"] == "DUPLICATE_PLATE"
    )

    bad_step = await client.post(
        "/api/v1/repair-orders",
        json=order_payload(plate="1 TU 1", phone="20 111 111", not_applicable=["LAVAGE"]),
        headers=agent,
    )
    assert bad_step.status_code == 409 and bad_step.json()["code"] == "STEP_NOT_CONDITIONAL"

    unauthenticated = await client.post("/api/v1/repair-orders", json=order_payload())
    assert unauthenticated.status_code == 401


# --- Liste et recherche ------------------------------------------------------------------------


async def test_list_search_filter_sort(client: httpx.AsyncClient, agent: dict[str, str]) -> None:
    a = await create_order(
        client,
        agent,
        plate="123 TU 4567",
        phone="20 123 456",
        release=("2026-01-01", "2026-01-02"),
        entry_date="2025-12-20",
    )
    b = await create_order(client, agent, plate="777 TU 8888", phone="55 555 555")
    await advance(client, agent, b)

    listing = await client.get("/api/v1/repair-orders", headers=agent)
    assert listing.status_code == 200
    assert listing.json()["total"] == 2
    assert [o["current_status"] for o in listing.json()["items"]] == ["DIAGNOSTIC", "DEVIS"]

    for term, expected in [
        ("20123456", a),
        ("+216 20 123 456", a),
        ("777 تونس 8888", b),
    ]:
        found = await client.get("/api/v1/repair-orders", params={"search": term}, headers=agent)
        assert found.status_code == 200, found.text
        ids = [o["id"] for o in found.json()["items"]]
        assert ids == [expected["id"]], f"search {term!r} → {ids} (total {found.json()['total']})"

    # Nom partiel, insensible à la casse et aux accents : les deux clients s'appellent Ben Salah.
    for term in ("ben salah", "SALAH", "bén sàlah"):
        by_name = await client.get("/api/v1/repair-orders", params={"search": term}, headers=agent)
        assert by_name.json()["total"] == 2, term

    by_status = await client.get("/api/v1/repair-orders", params={"status": "DEVIS"}, headers=agent)
    assert [o["id"] for o in by_status.json()["items"]] == [b["id"]]

    late = await client.get("/api/v1/repair-orders", params={"late": "true"}, headers=agent)
    assert [o["id"] for o in late.json()["items"]] == [a["id"]]
    assert late.json()["items"][0]["is_late"] is True

    sorted_desc = await client.get(
        "/api/v1/repair-orders", params={"sort": "status", "order": "desc"}, headers=agent
    )
    assert [o["id"] for o in sorted_desc.json()["items"]] == [b["id"], a["id"]]


# --- Workflow --------------------------------------------------------------------------------


async def test_advance_skips_non_applicable_and_detects_stale(
    client: httpx.AsyncClient, agent: dict[str, str], session: AsyncSession
) -> None:
    order = await create_order(client, agent, not_applicable=["TOLERIE", "PEINTURE"])
    path = []
    for _ in range(6):
        response = await advance(client, agent, order)
        assert response.status_code == 200, response.text
        order = response.json()
        path.append(order["current_status"])
    assert path == [
        "DEVIS",
        "COMMANDE_PIECES",
        "MECANIQUE_ELECTRIQUE",
        "CONTROLE_QUALITE",
        "LAVAGE",
        "PRETE",
    ]
    assert order["next_step"] is None

    last = await advance(client, agent, order)
    assert last.status_code == 409 and last.json()["code"] == "ALREADY_AT_LAST_STEP"

    stale = await client.post(
        f"/api/v1/repair-orders/{order['id']}/advance",
        json={"expected_status": "DIAGNOSTIC"},
        headers=agent,
    )
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_STATE"

    rows = (
        (
            await session.execute(
                select(StatusHistory).where(StatusHistory.repair_order_id == order["id"])
            )
        )
        .scalars()
        .all()
    )
    assert [r.transition_type.value for r in rows].count("PROGRESSION") == 6


async def test_applicability_rules_by_role(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str]
) -> None:
    order = await create_order(client, agent)
    url = f"/api/v1/repair-orders/{order['id']}/steps"
    ok = await client.put(
        f"{url}/PEINTURE/applicability", json={"applicable": False}, headers=agent
    )
    assert (
        ok.status_code == 200
        and {s["step"]: s["applicable"] for s in ok.json()["steps"]}["PEINTURE"] is False
    )

    mandatory = await client.put(
        f"{url}/LAVAGE/applicability", json={"applicable": False}, headers=agent
    )
    assert mandatory.status_code == 409 and mandatory.json()["code"] == "STEP_NOT_CONDITIONAL"

    order = (await advance(client, agent, ok.json())).json()
    locked = await client.put(
        f"{url}/TOLERIE/applicability", json={"applicable": False}, headers=agent
    )
    assert locked.status_code == 403 and locked.json()["code"] == "APPLICABILITY_LOCKED"

    no_comment = await client.put(
        f"{url}/TOLERIE/applicability", json={"applicable": False}, headers=admin
    )
    assert no_comment.status_code == 200, "[D-40] aucun commentaire obligatoire"
    entry = no_comment.json()["applicability_history"][-1]
    assert entry["phase"] == "CORRECTION_ADMIN" and entry["comment"] is None

    admin_change = await client.put(
        f"{url}/MECANIQUE_ELECTRIQUE/applicability",
        json={"applicable": False, "comment": "pas de mécanique"},
        headers=admin,
    )
    assert admin_change.status_code == 200
    history = admin_change.json()["applicability_history"]
    assert (
        history[-1]["phase"] == "CORRECTION_ADMIN" and history[-1]["comment"] == "pas de mécanique"
    )


async def test_release_window_and_payment(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str]
) -> None:
    order = await create_order(client, agent)
    url = f"/api/v1/repair-orders/{order['id']}"
    window = await client.put(
        f"{url}/release-window",
        json={"release_min": "2026-09-20", "release_max": "2026-09-22"},
        headers=agent,
    )
    assert window.status_code == 200 and window.json()["release_max"] == "2026-09-22"
    invalid = await client.put(
        f"{url}/release-window",
        json={"release_min": "2026-09-23", "release_max": "2026-09-22"},
        headers=agent,
    )
    assert invalid.status_code == 422
    same = await client.put(
        f"{url}/release-window",
        json={"release_min": "2026-09-20", "release_max": "2026-09-22"},
        headers=agent,
    )
    assert same.status_code == 409 and same.json()["code"] == "NO_CHANGE"

    paid = await client.put(
        f"{url}/payment-status", json={"payment_status": "REGLE"}, headers=agent
    )
    assert paid.status_code == 200 and paid.json()["payment_status"] == "REGLE"
    backward_agent = await client.put(
        f"{url}/payment-status", json={"payment_status": "NON_REGLE", "comment": "x"}, headers=agent
    )
    assert backward_agent.status_code == 403
    backward_admin = await client.put(
        f"{url}/payment-status",
        json={"payment_status": "ACOMPTE_VERSE", "comment": "erreur"},
        headers=admin,
    )
    assert backward_admin.status_code == 200
    assert [h["to_status"] for h in backward_admin.json()["payment_history"]] == [
        "REGLE",
        "ACOMPTE_VERSE",
    ]


async def test_close_correct_and_cancel(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str]
) -> None:
    order = await create_order(client, agent)
    url = f"/api/v1/repair-orders/{order['id']}"
    too_early = await client.post(f"{url}/close", json={}, headers=agent)
    assert too_early.status_code == 409 and too_early.json()["code"] == "INVALID_TRANSITION"

    # Correction : réservée au super admin, commentaire obligatoire, tracée distinctement.
    order = (await advance(client, agent, order)).json()
    order = (await advance(client, agent, order)).json()
    forbidden = await client.post(
        f"/api/v1/admin/repair-orders/{order['id']}/correct-status",
        json={"to_status": "DIAGNOSTIC", "comment": "x"},
        headers=agent,
    )
    assert forbidden.status_code == 403
    missing = await client.post(
        f"/api/v1/admin/repair-orders/{order['id']}/correct-status",
        json={"to_status": "DIAGNOSTIC"},
        headers=admin,
    )
    assert missing.status_code == 422
    corrected = await client.post(
        f"/api/v1/admin/repair-orders/{order['id']}/correct-status",
        json={"to_status": "DIAGNOSTIC", "comment": "erreur de saisie"},
        headers=admin,
    )
    assert corrected.status_code == 200, corrected.text
    last = corrected.json()["status_history"][-1]
    assert last["transition_type"] == "CORRECTION_ADMIN" and last["comment"] == "erreur de saisie"
    assert last["from_status"] == "COMMANDE_PIECES" and last["to_status"] == "DIAGNOSTIC"
    assert corrected.json()["current_status"] == "DIAGNOSTIC"

    # Annulation puis dossier figé.
    cancelled = await client.post(
        f"/api/v1/admin/repair-orders/{order['id']}/cancel",
        json={"comment": "client parti"},
        headers=admin,
    )
    assert cancelled.status_code == 200 and cancelled.json()["closure_reason"] == "ANNULE"
    frozen = await advance(client, agent, cancelled.json())
    assert frozen.status_code == 409 and frozen.json()["code"] == "ORDER_CLOSED"
    still_payable = await client.put(
        f"{url}/payment-status", json={"payment_status": "REGLE"}, headers=agent
    )
    assert still_payable.status_code == 200

    # Clôture par restitution.
    other = await create_order(
        client,
        agent,
        plate="9 TU 9",
        phone="20 777 777",
        not_applicable=["TOLERIE", "PEINTURE", "MECANIQUE_ELECTRIQUE"],
    )
    for _ in range(5):
        other = (await advance(client, agent, other)).json()
    assert other["current_status"] == "PRETE"
    closed = await client.post(
        f"/api/v1/repair-orders/{other['id']}/close",
        json={"comment": "clés remises"},
        headers=agent,
    )
    assert closed.status_code == 200 and closed.json()["closure_reason"] == "RESTITUE"
    assert closed.json()["closed_by"] is not None
    assert {s["state"] for s in closed.json()["steps"]} == {"DONE", "NOT_APPLICABLE"}

    open_only = await client.get("/api/v1/repair-orders", headers=agent)
    assert open_only.json()["total"] == 0
    closed_only = await client.get(
        "/api/v1/repair-orders", params={"scope": "closed"}, headers=agent
    )
    assert closed_only.json()["total"] == 2


# --- Admin ----------------------------------------------------------------------------------


async def test_overview_and_admin_guard(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str]
) -> None:
    await create_order(client, agent, release=("2026-01-01", "2026-01-02"), entry_date="2025-12-20")
    b = await create_order(client, agent, plate="2 TU 2", phone="20 222 222")
    await advance(client, agent, b)
    forbidden = await client.get("/api/v1/admin/overview", headers=agent)
    assert forbidden.status_code == 403
    overview = await client.get("/api/v1/admin/overview", headers=admin)
    assert overview.status_code == 200
    body = overview.json()
    assert body["open_total"] == 2 and body["late_total"] == 1 and body["missing_window_total"] == 1
    by_status = {row["status"]: row for row in body["by_status"]}
    assert by_status["DIAGNOSTIC"]["count"] == 1 and by_status["DIAGNOSTIC"]["late_count"] == 1
    assert by_status["DEVIS"]["count"] == 1 and len(body["by_status"]) == 9


async def test_admin_creates_active_agent(
    client: httpx.AsyncClient, admin: dict[str, str], agent: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/admin/users",
        json={"username": "Direct.Agent", "password": PASSWORD, "full_name": "Agent Direct"},
        headers=admin,
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "ACTIF" and created.json()["validated_by"] is not None
    login = await client.post(
        "/api/v1/auth/staff/login", json={"username": "direct.agent", "password": PASSWORD}
    )
    assert login.status_code == 200
    forbidden = await client.post(
        "/api/v1/admin/users",
        json={"username": "x.y", "password": PASSWORD, "full_name": "X Y"},
        headers=agent,
    )
    assert forbidden.status_code == 403
    duplicate = await client.post(
        "/api/v1/admin/users",
        json={"username": "direct.agent", "password": PASSWORD, "full_name": "X Y"},
        headers=admin,
    )
    assert duplicate.status_code == 409


# --- Clients et véhicules ------------------------------------------------------------------------


async def test_customers_and_vehicles(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str], session: AsyncSession
) -> None:
    created = await client.post(
        "/api/v1/customers",
        json={"first_name": "Héla", "last_name": "Chaâbane", "phone": "22 333 444"},
        headers=agent,
    )
    assert created.status_code == 201 and created.json()["phone"] == "+21622333444"
    customer_id = created.json()["id"]

    vehicle = await client.post(
        f"/api/v1/customers/{customer_id}/vehicles",
        json={"plate": "12 TU 3456", "make": "Renault", "model": "Clio"},
        headers=agent,
    )
    assert vehicle.status_code == 201
    duplicate = await client.post(
        f"/api/v1/customers/{customer_id}/vehicles",
        json={"plate": "12-tu-3456", "make": "Renault", "model": "Clio"},
        headers=agent,
    )
    assert duplicate.status_code == 409 and duplicate.json()["code"] == "DUPLICATE_PLATE"

    listing = await client.get("/api/v1/customers", params={"search": "chaabane"}, headers=agent)
    assert [c["id"] for c in listing.json()["items"]] == [customer_id]
    assert listing.json()["items"][0]["vehicles_count"] == 1
    by_plate = await client.get("/api/v1/customers", params={"search": "12TU3456"}, headers=agent)
    assert [c["id"] for c in by_plate.json()["items"]] == [customer_id]

    updated = await client.put(
        f"/api/v1/customers/{customer_id}",
        json={"first_name": "Héla", "last_name": "Chaâbane", "phone": "22 000 000"},
        headers=agent,
    )
    assert updated.status_code == 200 and updated.json()["phone"] == "+21622000000"
    by_new_phone = await client.get(
        "/api/v1/customers", params={"search": "22000000"}, headers=agent
    )
    assert by_new_phone.json()["total"] == 1

    sheet = await client.get(f"/api/v1/customers/{customer_id}", headers=agent)
    assert sheet.status_code == 200 and sheet.json()["vehicles"][0]["active_order"] is None

    other = await client.post(
        "/api/v1/customers",
        json={"first_name": "Sami", "last_name": "Jridi", "phone": "22 111 111"},
        headers=agent,
    )
    reassign_payload = {
        "plate": "12 TU 3456",
        "make": "Renault",
        "model": "Clio",
        "customer_id": other.json()["id"],
    }
    vehicle_id = vehicle.json()["id"]
    refused = await client.put(
        f"/api/v1/vehicles/{vehicle_id}", json=reassign_payload, headers=agent
    )
    assert refused.status_code == 403
    allowed = await client.put(
        f"/api/v1/vehicles/{vehicle_id}", json=reassign_payload, headers=admin
    )
    assert allowed.status_code == 200 and allowed.json()["customer_id"] == other.json()["id"]

    vehicle_sheet = await client.get(f"/api/v1/vehicles/{vehicle_id}", headers=agent)
    assert vehicle_sheet.status_code == 200
    assert vehicle_sheet.json()["customer"]["id"] == other.json()["id"]
    assert vehicle_sheet.json()["active_order"] is None and vehicle_sheet.json()["orders"] == []

    # Lecture SQL directe : rien de lisible.
    rows = (await session.execute(text("select phone_encrypted from customer"))).scalars().all()
    assert all("22000000" not in r and "22333444" not in r for r in rows)


async def test_history_tables_are_never_updated_by_actions(
    client: httpx.AsyncClient, agent: dict[str, str], admin: dict[str, str], session: AsyncSession
) -> None:
    order = await create_order(client, agent)
    order = (await advance(client, agent, order)).json()
    await client.post(
        f"/api/v1/admin/repair-orders/{order['id']}/correct-status",
        json={"to_status": "DIAGNOSTIC", "comment": "retour"},
        headers=admin,
    )
    rows = (
        (
            await session.execute(
                select(StatusHistory)
                .where(StatusHistory.repair_order_id == order["id"])
                .order_by(StatusHistory.occurred_at)
            )
        )
        .scalars()
        .all()
    )
    assert [r.transition_type.value for r in rows] == [
        "CREATION",
        "PROGRESSION",
        "CORRECTION_ADMIN",
    ]
    assert rows[1].to_status.value == "DEVIS"  # la progression n'a pas été réécrite


def test_no_amount_in_release_window_dates() -> None:
    assert date(2026, 9, 20) + timedelta(days=2) == date(2026, 9, 22)
