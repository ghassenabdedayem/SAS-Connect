"""Seed de démonstration (idempotent, réaliste) et export OpenAPI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.export_openapi import export
from app.cli.seed import DEMO_ADMIN_PASSWORD, DEMO_AGENT_PASSWORD, seed
from app.db.models import Customer, RepairOrder, StatusHistory, Vehicle


async def test_seed_is_realistic_and_idempotent(
    app: FastAPI, client: httpx.AsyncClient, session: AsyncSession
) -> None:
    container = app.state.container
    first = await seed(container)
    assert first.startswith("Seed appliqué")
    second = await seed(container)
    assert second.startswith("Seed déjà appliqué")

    assert await session.scalar(select(func.count()).select_from(Customer)) == 9
    assert await session.scalar(select(func.count()).select_from(Vehicle)) == 12
    assert await session.scalar(select(func.count()).select_from(RepairOrder)) == 12
    vehicles_per_customer = (
        await session.execute(
            select(Vehicle.customer_id, func.count()).group_by(Vehicle.customer_id)
        )
    ).all()
    assert max(n for _, n in vehicles_per_customer) == 2

    admin_login = await client.post(
        "/api/v1/auth/staff/login", json={"username": "admin", "password": DEMO_ADMIN_PASSWORD}
    )
    assert admin_login.status_code == 200
    headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    assert (
        await client.post(
            "/api/v1/auth/staff/login", json={"username": "amel", "password": DEMO_AGENT_PASSWORD}
        )
    ).status_code == 200
    assert (
        await client.post(
            "/api/v1/auth/staff/login", json={"username": "karim", "password": DEMO_AGENT_PASSWORD}
        )
    ).status_code == 403

    listing = (
        await client.get(
            "/api/v1/repair-orders", params={"scope": "all", "page_size": 50}, headers=headers
        )
    ).json()
    statuses = {o["current_status"] for o in listing["items"]}
    assert statuses == {
        s
        for s in [
            "DIAGNOSTIC",
            "DEVIS",
            "COMMANDE_PIECES",
            "TOLERIE",
            "PEINTURE",
            "MECANIQUE_ELECTRIQUE",
            "CONTROLE_QUALITE",
            "LAVAGE",
            "PRETE",
        ]
    }
    assert sum(1 for o in listing["items"] if o["is_late"]) >= 2
    assert sum(1 for o in listing["items"] if o["closure_reason"] == "RESTITUE") == 2
    assert sum(1 for o in listing["items"] if o["closure_reason"] == "ANNULE") == 1

    overview = (await client.get("/api/v1/admin/overview", headers=headers)).json()
    assert overview["open_total"] == 9 and overview["pending_user_requests"] == 1

    corrections = await session.scalar(
        select(func.count()).where(StatusHistory.transition_type == "CORRECTION_ADMIN")
    )
    assert corrections == 1
    with_na = [o for o in listing["items"] if o["vehicle"]["plate"] == "123 TU 4567"][0]
    detail: dict[str, Any] = (
        await client.get(f"/api/v1/repair-orders/{with_na['id']}", headers=headers)
    ).json()
    assert {s["step"]: s["state"] for s in detail["steps"]}["PEINTURE"] == "NOT_APPLICABLE"
    assert len(detail["status_history"]) == 4  # création + 3 progressions


def test_openapi_export(tmp_path: Path) -> None:
    path = export(tmp_path / "openapi.json")
    schema = json.loads(path.read_text(encoding="utf-8"))
    paths = set(schema["paths"])
    assert "/api/v1/repair-orders/{order_id}/advance" in paths
    assert "/api/v1/me/repair-orders/{order_id}" in paths
    assert "/api/v1/_dev/otp" not in paths  # jamais dans le contrat public
    # Aucun montant dans le contrat v1 : rien en virgule flottante.
    assert '"format": "float"' not in path.read_text(encoding="utf-8")
    assert '"type": "number"' not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("schema_name", ["CustomerOrderDetail", "CustomerVehicleView"])
def test_customer_views_expose_no_internal_fields(tmp_path: Path, schema_name: str) -> None:
    schema = json.loads(export(tmp_path / "o.json").read_text(encoding="utf-8"))
    props = set(schema["components"]["schemas"][schema_name]["properties"])
    assert not props & {"author", "comment", "phone", "created_by_user_id", "cost", "amount"}
