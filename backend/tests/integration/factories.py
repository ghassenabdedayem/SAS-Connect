"""Constructeurs de lignes pour les tests d'intégration (colonnes brutes, sans domaine)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AppUser,
    Customer,
    RepairOrder,
    RepairOrderStep,
    StatusHistory,
    Vehicle,
)
from app.domain.enums import (
    OrderStatus,
    PaymentStatus,
    Role,
    TransitionType,
    UserStatus,
)

STEP_ORDER = list(OrderStatus)
CONDITIONAL = {OrderStatus.TOLERIE, OrderStatus.PEINTURE, OrderStatus.MECANIQUE_ELECTRIQUE}


def fake_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def make_user(
    session: AsyncSession,
    *,
    username: str | None = None,
    role: Role = Role.SUPER_ADMIN,
    status: UserStatus = UserStatus.ACTIF,
    password_hash: str = "$argon2id$placeholder",
) -> AppUser:
    user = AppUser(
        username=username or f"u{uuid.uuid4().hex[:10]}",
        full_name="Utilisateur Test",
        password_hash=password_hash,
        role=role,
        status=status,
    )
    session.add(user)
    await session.flush()
    return user


async def make_customer_raw(
    session: AsyncSession, author: AppUser, *, phone_key: str | None = None
) -> Customer:
    key = phone_key or uuid.uuid4().hex
    customer = Customer(
        first_name="Amine",
        last_name="Ben Salah",
        phone_encrypted=f"v1.raw.{key}",
        phone_hash=fake_hash(f"phone:{key}"),
        created_by_user_id=author.id,
    )
    session.add(customer)
    await session.flush()
    return customer


async def make_vehicle_raw(
    session: AsyncSession, author: AppUser, customer: Customer, *, plate_key: str | None = None
) -> Vehicle:
    key = plate_key or uuid.uuid4().hex
    vehicle = Vehicle(
        customer_id=customer.id,
        plate_encrypted=f"v1.raw.{key}",
        plate_hash=fake_hash(f"plate:{key}"),
        make="Peugeot",
        model="208",
        created_by_user_id=author.id,
    )
    session.add(vehicle)
    await session.flush()
    return vehicle


async def make_order_raw(
    session: AsyncSession,
    author: AppUser,
    vehicle: Vehicle,
    *,
    reference: str | None = None,
    status: OrderStatus = OrderStatus.DIAGNOSTIC,
) -> RepairOrder:
    order = RepairOrder(
        vehicle_id=vehicle.id,
        reference=reference or f"2026-{uuid.uuid4().int % 10000:04d}",
        entry_date=date(2026, 9, 1),
        current_status=status,
        payment_status=PaymentStatus.NON_REGLE,
        created_by_user_id=author.id,
    )
    session.add(order)
    await session.flush()
    for position, step in enumerate(STEP_ORDER, start=1):
        session.add(
            RepairOrderStep(
                repair_order_id=order.id,
                step=step,
                position=position,
                is_conditional=step in CONDITIONAL,
                applicable=True,
            )
        )
    session.add(
        StatusHistory(
            repair_order_id=order.id,
            from_status=None,
            to_status=status,
            transition_type=TransitionType.CREATION,
            author_user_id=author.id,
        )
    )
    await session.flush()
    return order
