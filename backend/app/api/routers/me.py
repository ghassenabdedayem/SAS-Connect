"""``/me`` — lecture seule des véhicules et dossiers du client authentifié, jeton push
(SPECS §7.4, P02, P03). Toute ressource d'un autre client répond 404, jamais 403."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Response, status

from app.api.deps import ContainerDep, CustomerDep, SessionDep
from app.api.schemas.auth import DeviceUpdateIn
from app.api.schemas.orders import (
    CustomerOrderDetail,
    CustomerVehicleDetail,
    CustomerVehicleView,
    MeDevice,
    MeOut,
)
from app.core.errors import not_found
from app.db.models import Vehicle
from app.services import auth_customer, customers, repair_orders

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=MeOut)
async def me(principal: CustomerDep) -> MeOut:
    return MeOut(
        id=principal.customer.id,
        first_name=principal.customer.first_name,
        last_name=principal.customer.last_name,
        preferred_language=principal.customer.preferred_language,
        device=MeDevice(
            id=principal.device.id,
            platform=principal.device.platform.value,
            push_enabled=principal.device.push_token is not None,
        ),
    )


async def _vehicle_view(session: SessionDep, vehicle: Vehicle) -> CustomerVehicleView:
    orders = await repair_orders.orders_of_vehicle(session, vehicle.id)
    active = next((o for o in orders if o.closed_at is None), None)
    return CustomerVehicleView(
        id=vehicle.id,
        plate=vehicle.plate,
        make=vehicle.make,
        model=vehicle.model,
        color=vehicle.color,
        year=vehicle.year,
        active_order=repair_orders.customer_summary(active) if active else None,
        orders_count=len(orders),
    )


@router.get("/vehicles", response_model=list[CustomerVehicleView])
async def my_vehicles(session: SessionDep, principal: CustomerDep) -> list[CustomerVehicleView]:
    vehicles = await customers.vehicles_of(session, principal.customer.id)
    views = [await _vehicle_view(session, v) for v in vehicles]
    views.sort(key=lambda v: (v.active_order is None, str(v.id)))
    return views


@router.get("/vehicles/{vehicle_id}", response_model=CustomerVehicleDetail)
async def my_vehicle(
    vehicle_id: uuid.UUID, session: SessionDep, principal: CustomerDep
) -> CustomerVehicleDetail:
    vehicle = await session.get(Vehicle, vehicle_id)
    if vehicle is None or vehicle.customer_id != principal.customer.id:
        raise not_found("vehicle")
    view = await _vehicle_view(session, vehicle)
    orders = await repair_orders.orders_of_vehicle(session, vehicle.id)
    return CustomerVehicleDetail(
        **view.model_dump(), orders=[repair_orders.customer_summary(o) for o in orders]
    )


@router.get("/repair-orders/{order_id}", response_model=CustomerOrderDetail)
async def my_order(
    order_id: uuid.UUID, session: SessionDep, container: ContainerDep, principal: CustomerDep
) -> CustomerOrderDetail:
    try:
        bundle = await repair_orders.load_bundle(session, order_id)
    except Exception:  # noqa: BLE001 — même réponse 404 quelle que soit la cause
        raise not_found("repair order") from None
    if bundle.customer.id != principal.customer.id:
        raise not_found("repair order")
    return await repair_orders.customer_detail(session, bundle)


@router.put("/device", status_code=status.HTTP_204_NO_CONTENT)
async def update_device(
    data: DeviceUpdateIn, session: SessionDep, principal: CustomerDep
) -> Response:
    await auth_customer.update_device(
        session, device=principal.device, data=data, now=datetime.now(UTC)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
