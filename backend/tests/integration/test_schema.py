"""Schéma : append-only, privilèges du rôle applicatif, contraintes CHECK, index partiels,
immutabilité des dossiers clos, parité modèles/migration (`alembic check`)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.models import AppUser, RepairOrder, RepairOrderStep, StatusHistory
from app.domain.enums import ClosureReason, OrderStatus, PaymentStatus
from tests.integration.conftest import run_alembic
from tests.integration.factories import (
    make_customer_raw,
    make_order_raw,
    make_user,
    make_vehicle_raw,
)


def test_models_and_migration_are_in_sync() -> None:
    result = run_alembic("check")
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"


async def test_app_role_cannot_update_or_delete_history(session: AsyncSession) -> None:
    user = await make_user(session)
    customer = await make_customer_raw(session, user)
    vehicle = await make_vehicle_raw(session, user, customer)
    order = await make_order_raw(session, user, vehicle)
    row = (
        await session.execute(
            select(StatusHistory).where(StatusHistory.repair_order_id == order.id)
        )
    ).scalar_one()

    with pytest.raises(DBAPIError) as excinfo:
        await session.execute(
            text("UPDATE status_history SET comment = 'x' WHERE id = :id"), {"id": row.id}
        )
    assert "permission denied" in str(excinfo.value).lower()
    await session.rollback()


async def test_app_role_has_no_delete_anywhere(session: AsyncSession) -> None:
    with pytest.raises(DBAPIError) as excinfo:
        await session.execute(text("DELETE FROM customer"))
    assert "permission denied" in str(excinfo.value).lower()
    await session.rollback()


async def test_owner_is_blocked_by_append_only_trigger(owner_engine: AsyncEngine) -> None:
    """Même le propriétaire ne peut pas modifier l'historique : le trigger est la deuxième
    ligne de défense (D-06). Le propriétaire travaille sur sa propre connexion, dans une
    transaction annulée à la fin."""
    async with owner_engine.connect() as conn:
        trans = await conn.begin()
        author_id = uuid.uuid4()
        order_id = uuid.uuid4()
        customer_id = uuid.uuid4()
        vehicle_id = uuid.uuid4()
        await conn.execute(
            text(
                "INSERT INTO app_user (id, username, full_name, password_hash, role, status) "
                "VALUES (:id, :u, 'Owner Test', 'x', 'SUPER_ADMIN', 'ACTIF')"
            ),
            {"id": author_id, "u": f"o{uuid.uuid4().hex[:10]}"},
        )
        await conn.execute(
            text(
                "INSERT INTO customer (id, first_name, last_name, phone_encrypted, phone_hash, "
                "created_by_user_id) VALUES (:id, 'A', 'B', 'enc', :h, :a)"
            ),
            {"id": customer_id, "h": uuid.uuid4().hex * 2, "a": author_id},
        )
        await conn.execute(
            text(
                "INSERT INTO vehicle (id, customer_id, plate_encrypted, plate_hash, make, model, "
                "created_by_user_id) VALUES (:id, :c, 'enc', :h, 'M', 'X', :a)"
            ),
            {"id": vehicle_id, "c": customer_id, "h": uuid.uuid4().hex * 2, "a": author_id},
        )
        await conn.execute(
            text(
                "INSERT INTO repair_order (id, vehicle_id, reference, entry_date, current_status, "
                "created_by_user_id) VALUES (:id, :v, :r, '2026-09-01', 'DIAGNOSTIC', :a)"
            ),
            {"id": order_id, "v": vehicle_id, "r": f"T-{uuid.uuid4().hex[:8]}", "a": author_id},
        )
        await conn.execute(
            text(
                "INSERT INTO status_history (repair_order_id, to_status, transition_type, "
                "author_user_id) VALUES (:o, 'DIAGNOSTIC', 'CREATION', :a)"
            ),
            {"o": order_id, "a": author_id},
        )
        with pytest.raises(DBAPIError) as excinfo:
            await conn.execute(
                text("UPDATE status_history SET comment = 'x' WHERE repair_order_id = :o"),
                {"o": order_id},
            )
        assert "append-only" in str(excinfo.value)
        await trans.rollback()


async def test_check_constraints_enforced(session: AsyncSession) -> None:
    user = await make_user(session)
    customer = await make_customer_raw(session, user)
    vehicle = await make_vehicle_raw(session, user, customer)

    # Fourchette : les deux bornes ou aucune.
    order = RepairOrder(
        vehicle_id=vehicle.id,
        reference="2026-9001",
        entry_date=datetime.now(UTC).date(),
        current_status=OrderStatus.DIAGNOSTIC,
        release_min=datetime.now(UTC).date(),
        created_by_user_id=user.id,
    )
    session.add(order)
    with pytest.raises(IntegrityError, match="release_window_pair"):
        await session.flush()
    await session.rollback()

    # Nom d'utilisateur : minuscules, 3..32.
    session.add(
        AppUser(
            username="AB",
            full_name="x",
            password_hash="x",
            role="AGENT",
            status="ACTIF",
        )
    )
    with pytest.raises(IntegrityError, match="username_format"):
        await session.flush()
    await session.rollback()


async def test_only_one_open_order_per_vehicle(session: AsyncSession) -> None:
    user = await make_user(session)
    customer = await make_customer_raw(session, user)
    vehicle = await make_vehicle_raw(session, user, customer)
    await make_order_raw(session, user, vehicle, reference="2026-0001")
    with pytest.raises(IntegrityError, match="uq_repair_order_vehicle_open"):
        await make_order_raw(session, user, vehicle, reference="2026-0002")
    await session.rollback()


async def test_mandatory_step_cannot_be_non_applicable(session: AsyncSession) -> None:
    user = await make_user(session)
    customer = await make_customer_raw(session, user)
    vehicle = await make_vehicle_raw(session, user, customer)
    order = await make_order_raw(session, user, vehicle)
    step = (
        await session.execute(
            select(RepairOrderStep).where(
                RepairOrderStep.repair_order_id == order.id,
                RepairOrderStep.step == OrderStatus.LAVAGE,
            )
        )
    ).scalar_one()
    step.applicable = False
    with pytest.raises(IntegrityError, match="mandatory_step_applicable"):
        await session.flush()
    await session.rollback()


async def test_closed_order_is_immutable_except_payment(session: AsyncSession) -> None:
    user = await make_user(session)
    customer = await make_customer_raw(session, user)
    vehicle = await make_vehicle_raw(session, user, customer)
    order = await make_order_raw(session, user, vehicle, status=OrderStatus.PRETE)
    order.closed_at = datetime.now(UTC)
    order.closed_by_user_id = user.id
    order.closure_reason = ClosureReason.RESTITUE
    await session.flush()

    order.payment_status = PaymentStatus.REGLE
    await session.flush()  # autorisé

    order.current_status = OrderStatus.LAVAGE
    with pytest.raises(DBAPIError, match="immutable"):
        await session.flush()
    await session.rollback()


async def test_trigram_index_and_extensions_exist(session: AsyncSession) -> None:
    indexes = (
        await session.execute(text("SELECT indexname FROM pg_indexes WHERE tablename = 'customer'"))
    ).scalars()
    assert "ix_customer_name_trgm" in set(indexes)
    extensions = (await session.execute(text("SELECT extname FROM pg_extension"))).scalars()
    assert {"pg_trgm", "unaccent"} <= set(extensions)
