"""Clients et véhicules : création, modification, recherche (SPECS §7.5, P08–P10)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.common import PageParams
from app.api.schemas.orders import CustomerIn, CustomerView, VehicleIn, VehicleUpdateIn, VehicleView
from app.core.config import Settings
from app.core.errors import AppError, not_found
from app.core.security import get_password_hasher
from app.db.models import AppUser, Customer, Vehicle
from app.db.pii import pii
from app.domain.crypto import generate_temporary_password
from app.domain.errors import NormalizationError
from app.domain.normalization import normalize_phone, normalize_plate


def customer_view(customer: Customer) -> CustomerView:
    return CustomerView(
        id=customer.id,
        first_name=customer.first_name,
        last_name=customer.last_name,
        phone=customer.phone,
        preferred_language=customer.preferred_language,
        created_at=customer.created_at,
        updated_at=customer.updated_at,
    )


def vehicle_view(vehicle: Vehicle) -> VehicleView:
    return VehicleView(
        id=vehicle.id,
        customer_id=vehicle.customer_id,
        plate=vehicle.plate,
        make=vehicle.make,
        model=vehicle.model,
        color=vehicle.color,
        year=vehicle.year,
        created_at=vehicle.created_at,
        updated_at=vehicle.updated_at,
    )


async def get_customer(session: AsyncSession, customer_id: uuid.UUID) -> Customer:
    customer = await session.get(Customer, customer_id)
    if customer is None:
        raise not_found("customer")
    return customer


async def get_vehicle(session: AsyncSession, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = await session.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise not_found("vehicle")
    return vehicle


async def create_customer(
    session: AsyncSession, data: CustomerIn, author: AppUser, settings: Settings
) -> tuple[Customer, str]:
    """Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP
    de SPECS §7.3/§8.2, décision du propriétaire. Un mot de passe temporaire est généré et
    renvoyé en clair une seule fois (à communiquer au client) ; seul son hash est conservé."""
    temporary_password = generate_temporary_password()
    customer = Customer(
        first_name=data.first_name,
        last_name=data.last_name,
        preferred_language=data.preferred_language,
        created_by_user_id=author.id,
        password_hash=get_password_hasher(settings).hash(temporary_password),
    )
    customer.phone = data.phone
    session.add(customer)
    await session.flush()
    return customer, temporary_password


async def reset_customer_password(
    session: AsyncSession, customer: Customer, settings: Settings
) -> str:
    """Écart signalé (PROGRESS.md) : idem. Nouveau mot de passe temporaire, l'ancien devient
    inutilisable immédiatement (le hash est remplacé)."""
    temporary_password = generate_temporary_password()
    customer.password_hash = get_password_hasher(settings).hash(temporary_password)
    await session.flush()
    return temporary_password


async def update_customer(session: AsyncSession, customer: Customer, data: CustomerIn) -> Customer:
    customer.first_name = data.first_name
    customer.last_name = data.last_name
    customer.preferred_language = data.preferred_language
    customer.phone = data.phone  # recalcule le hash ; sessions conservées [Q-14]
    await session.flush()
    return customer


async def _assert_plate_available(
    session: AsyncSession, plate_raw: str, *, except_vehicle_id: uuid.UUID | None = None
) -> str:
    plate_hash = pii().plate_hash_from_raw(plate_raw)
    query = select(Vehicle.id).where(Vehicle.plate_hash == plate_hash)
    if except_vehicle_id is not None:
        query = query.where(Vehicle.id != except_vehicle_id)
    if await session.scalar(query) is not None:
        raise AppError("DUPLICATE_PLATE", "a vehicle with this plate already exists")
    return plate_hash


async def create_vehicle(
    session: AsyncSession, customer: Customer, data: VehicleIn, author: AppUser
) -> Vehicle:
    await _assert_plate_available(session, data.plate)
    vehicle = Vehicle(
        customer_id=customer.id,
        make=data.make,
        model=data.model,
        color=(data.color or "").strip() or None,
        year=data.year,
        created_by_user_id=author.id,
    )
    vehicle.plate = data.plate
    session.add(vehicle)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("DUPLICATE_PLATE", "a vehicle with this plate already exists") from exc
    return vehicle


async def update_vehicle(
    session: AsyncSession, vehicle: Vehicle, data: VehicleUpdateIn, *, allow_reassign: bool
) -> Vehicle:
    if data.customer_id is not None and data.customer_id != vehicle.customer_id:
        if not allow_reassign:
            raise AppError("FORBIDDEN", "only a super admin can reassign a vehicle")
        await get_customer(session, data.customer_id)
        vehicle.customer_id = data.customer_id
    await _assert_plate_available(session, data.plate, except_vehicle_id=vehicle.id)
    vehicle.plate = data.plate
    vehicle.make = data.make
    vehicle.model = data.model
    vehicle.color = (data.color or "").strip() or None
    vehicle.year = data.year
    await session.flush()
    return vehicle


@dataclass(frozen=True)
class SearchClauses:
    """Recherche unifiée (SPECS §7.5.1) : téléphone exact, plaque exacte, nom partiel."""

    customer: list[ColumnElement[bool]]
    vehicle: list[ColumnElement[bool]]

    def all(self) -> list[ColumnElement[bool]]:
        return [*self.customer, *self.vehicle]


def search_filters(term: str) -> SearchClauses:
    customer_clauses: list[ColumnElement[bool]] = []
    vehicle_clauses: list[ColumnElement[bool]] = []
    cleaned = term.strip()
    if not cleaned:
        return SearchClauses(customer_clauses, vehicle_clauses)
    try:
        customer_clauses.append(Customer.phone_hash == pii().phone_hash(normalize_phone(cleaned)))
    except NormalizationError:
        pass
    try:
        vehicle_clauses.append(Vehicle.plate_hash == pii().plate_hash(normalize_plate(cleaned)))
    except NormalizationError:
        pass
    pattern = func.concat("%", func.immutable_unaccent(func.lower(cleaned)), "%")
    customer_clauses.append(
        func.immutable_unaccent(
            func.lower(func.concat(Customer.last_name, " ", Customer.first_name))
        ).ilike(pattern)
    )
    return SearchClauses(customer_clauses, vehicle_clauses)


async def list_customers(
    session: AsyncSession, *, search: str | None, page: PageParams
) -> tuple[list[tuple[Customer, int]], int]:
    vehicles_count = (
        select(func.count()).where(Vehicle.customer_id == Customer.id).scalar_subquery()
    )
    base = select(Customer, vehicles_count.label("vehicles_count"))
    if search:
        clauses = search_filters(search)
        # Les critères sur le véhicule passent par une sous-requête d'appartenance.
        combined = list(clauses.customer)
        if clauses.vehicle:
            combined.append(
                Customer.id.in_(select(Vehicle.customer_id).where(or_(*clauses.vehicle)))
            )
        if combined:
            base = base.where(or_(*combined))
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(Customer.last_name, Customer.first_name)
            .offset(page.offset)
            .limit(page.page_size)
        )
    ).all()
    return [(row[0], int(row[1])) for row in rows], int(total or 0)


async def vehicles_of(session: AsyncSession, customer_id: uuid.UUID) -> Sequence[Vehicle]:
    return (
        (
            await session.execute(
                select(Vehicle)
                .where(Vehicle.customer_id == customer_id)
                .order_by(Vehicle.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
