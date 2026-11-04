"""``/customers`` et ``/vehicles`` — fiches client et véhicule (SPECS §7.5, P06, P08–P10)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import ContainerDep, SessionDep, StaffDep
from app.api.schemas.common import Page, PageParams
from app.api.schemas.orders import (
    CustomerCreated,
    CustomerIn,
    CustomerListItem,
    CustomerPasswordReset,
    CustomerSheet,
    CustomerSheetVehicle,
    CustomerView,
    VehicleIn,
    VehicleSheet,
    VehicleUpdateIn,
    VehicleView,
)
from app.domain.enums import Role
from app.services import customers as customers_service
from app.services import repair_orders
from app.services.clock import local_today

router = APIRouter(tags=["customers"])


@router.get("/customers", response_model=Page[CustomerListItem])
async def list_customers(
    session: SessionDep,
    _: StaffDep,
    page: Annotated[PageParams, Depends()],
    search: str | None = Query(default=None, max_length=100),
) -> Page[CustomerListItem]:
    rows, total = await customers_service.list_customers(session, search=search, page=page)
    items = [
        CustomerListItem(**customers_service.customer_view(c).model_dump(), vehicles_count=n)
        for c, n in rows
    ]
    return Page(items=items, total=total, page=page.page, page_size=page.page_size)


@router.post("/customers", status_code=status.HTTP_201_CREATED, response_model=CustomerCreated)
async def create_customer(
    data: CustomerIn, session: SessionDep, container: ContainerDep, principal: StaffDep
) -> CustomerCreated:
    customer, temporary_password = await customers_service.create_customer(
        session, data, principal.user, container.settings
    )
    await session.commit()
    return CustomerCreated(
        **customers_service.customer_view(customer).model_dump(),
        temporary_password=temporary_password,
    )


@router.post("/customers/{customer_id}/reset-password", response_model=CustomerPasswordReset)
async def reset_customer_password(
    customer_id: uuid.UUID, session: SessionDep, container: ContainerDep, _: StaffDep
) -> CustomerPasswordReset:
    """Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP
    de SPECS §7.3/§8.2, décision du propriétaire."""
    customer = await customers_service.get_customer(session, customer_id)
    temporary_password = await customers_service.reset_customer_password(
        session, customer, container.settings
    )
    await session.commit()
    return CustomerPasswordReset(temporary_password=temporary_password)


@router.get("/customers/{customer_id}", response_model=CustomerSheet)
async def get_customer(
    customer_id: uuid.UUID, session: SessionDep, container: ContainerDep, _: StaffDep
) -> CustomerSheet:
    customer = await customers_service.get_customer(session, customer_id)
    vehicles = await customers_service.vehicles_of(session, customer.id)
    today = local_today(container.settings)
    sheet_vehicles: list[CustomerSheetVehicle] = []
    for vehicle in vehicles:
        active = await repair_orders.active_order_of_vehicle(session, vehicle.id)
        active_summary = None
        if active is not None:
            steps = await repair_orders.load_steps(session, active.id)
            active_summary = repair_orders.summary(active, vehicle, customer, steps, today)
        sheet_vehicles.append(
            CustomerSheetVehicle(
                **customers_service.vehicle_view(vehicle).model_dump(), active_order=active_summary
            )
        )
    return CustomerSheet(
        **customers_service.customer_view(customer).model_dump(), vehicles=sheet_vehicles
    )


@router.put("/customers/{customer_id}", response_model=CustomerView)
async def update_customer(
    customer_id: uuid.UUID, data: CustomerIn, session: SessionDep, _: StaffDep
) -> CustomerView:
    customer = await customers_service.get_customer(session, customer_id)
    await customers_service.update_customer(session, customer, data)
    await session.commit()
    return customers_service.customer_view(customer)


@router.post(
    "/customers/{customer_id}/vehicles",
    status_code=status.HTTP_201_CREATED,
    response_model=VehicleView,
)
async def create_vehicle(
    customer_id: uuid.UUID, data: VehicleIn, session: SessionDep, principal: StaffDep
) -> VehicleView:
    customer = await customers_service.get_customer(session, customer_id)
    vehicle = await customers_service.create_vehicle(session, customer, data, principal.user)
    await session.commit()
    return customers_service.vehicle_view(vehicle)


@router.get("/vehicles/{vehicle_id}", response_model=VehicleSheet)
async def get_vehicle(
    vehicle_id: uuid.UUID, session: SessionDep, container: ContainerDep, _: StaffDep
) -> VehicleSheet:
    """La « fiche complète » du véhicule (SPECS §4.1 du prompt A)."""
    vehicle = await customers_service.get_vehicle(session, vehicle_id)
    customer = await customers_service.get_customer(session, vehicle.customer_id)
    today = local_today(container.settings)
    active = await repair_orders.active_order_of_vehicle(session, vehicle.id)
    active_detail = None
    if active is not None:
        bundle = await repair_orders.load_bundle(session, active.id)
        active_detail = await repair_orders.detail(session, bundle, container.settings)
    orders = await repair_orders.orders_of_vehicle(session, vehicle.id)
    summaries = [repair_orders.summary(o, vehicle, customer, None, today) for o in orders]
    return VehicleSheet(
        **customers_service.vehicle_view(vehicle).model_dump(),
        customer=customers_service.customer_view(customer),
        active_order=active_detail,
        orders=summaries,
    )


@router.put("/vehicles/{vehicle_id}", response_model=VehicleView)
async def update_vehicle(
    vehicle_id: uuid.UUID, data: VehicleUpdateIn, session: SessionDep, principal: StaffDep
) -> VehicleView:
    vehicle = await customers_service.get_vehicle(session, vehicle_id)
    await customers_service.update_vehicle(
        session, vehicle, data, allow_reassign=principal.user.role == Role.SUPER_ADMIN
    )
    await session.commit()
    return customers_service.vehicle_view(vehicle)
