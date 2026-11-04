"""``/repair-orders`` — liste, création, détail, actions de workflow (SPECS §7.5).

Contrôle de rôle sur chaque route : tout le staff (P06, P08, P11, P12/P13, P14, P15/P16, P17) ;
les restrictions fines (agent hors diagnostic, retour arrière du règlement) sont appliquées par
le domaine, jamais contournées ici.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.api.deps import ContainerDep, PaymentModuleDep, SessionDep, StaffDep
from app.api.schemas.common import Page, PageParams
from app.api.schemas.orders import (
    AdvanceIn,
    ApplicabilityIn,
    CommentOptionalIn,
    OrderCreateIn,
    PaymentStatusIn,
    ReleaseWindowIn,
    RepairOrderDetail,
    RepairOrderSummary,
)
from app.domain.enums import OrderStatus
from app.services import notifications, repair_orders, workflow_actions
from app.services.clock import utcnow

router = APIRouter(prefix="/repair-orders", tags=["repair-orders"])


async def _detail(
    session: SessionDep, container: ContainerDep, result: workflow_actions.ActionResult
) -> RepairOrderDetail:
    return await repair_orders.detail(session, result.bundle, container.settings)


@router.get("", response_model=Page[RepairOrderSummary])
async def list_orders(
    session: SessionDep,
    container: ContainerDep,
    _: StaffDep,
    page: Annotated[PageParams, Depends()],
    scope: Literal["open", "closed", "all"] = "open",
    status_filter: Annotated[list[OrderStatus] | None, Query(alias="status")] = None,
    late: bool = False,
    search: str | None = Query(default=None, max_length=100),
    sort: Literal["status", "entry_date", "release_max", "updated_at"] = "status",
    order: Literal["asc", "desc"] = "asc",
) -> Page[RepairOrderSummary]:
    filters = repair_orders.OrderFilters(
        scope=scope, statuses=status_filter or (), late=late, search=search, sort=sort, order=order
    )
    rows, total = await repair_orders.list_orders(session, filters, page, container.settings)
    items = await repair_orders.summaries(session, rows, container.settings)
    return Page(items=items, total=total, page=page.page, page_size=page.page_size)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=RepairOrderDetail)
async def create_order(
    data: OrderCreateIn,
    background: BackgroundTasks,
    session: SessionDep,
    container: ContainerDep,
    principal: StaffDep,
) -> RepairOrderDetail:
    bundle, customer_temporary_password = await repair_orders.create_order(
        session, data, principal.user, container.settings, utcnow()
    )
    notifications.schedule(
        background, container, bundle.order.id, notifications.Template.ORDER_CREATED
    )
    return await repair_orders.detail(
        session, bundle, container.settings, customer_temporary_password=customer_temporary_password
    )


@router.get("/{order_id}", response_model=RepairOrderDetail)
async def get_order(
    order_id: uuid.UUID, session: SessionDep, container: ContainerDep, _: StaffDep
) -> RepairOrderDetail:
    bundle = await repair_orders.load_bundle(session, order_id)
    return await repair_orders.detail(session, bundle, container.settings)


@router.post("/{order_id}/advance", response_model=RepairOrderDetail)
async def advance(
    order_id: uuid.UUID,
    data: AdvanceIn,
    background: BackgroundTasks,
    session: SessionDep,
    container: ContainerDep,
    principal: StaffDep,
) -> RepairOrderDetail:
    result = await workflow_actions.advance(
        session,
        order_id=order_id,
        actor=principal.user,
        expected_status=data.expected_status,
        now=utcnow(),
    )
    notifications.schedule(background, container, order_id, result.notification)
    return await _detail(session, container, result)


@router.put("/{order_id}/steps/{step}/applicability", response_model=RepairOrderDetail)
async def set_applicability(
    order_id: uuid.UUID,
    step: OrderStatus,
    data: ApplicabilityIn,
    session: SessionDep,
    container: ContainerDep,
    principal: StaffDep,
) -> RepairOrderDetail:
    result = await workflow_actions.set_applicability(
        session,
        order_id=order_id,
        actor=principal.user,
        step=step,
        applicable=data.applicable,
        comment=data.comment,
        now=utcnow(),
    )
    return await _detail(session, container, result)


@router.put("/{order_id}/release-window", response_model=RepairOrderDetail)
async def set_release_window(
    order_id: uuid.UUID,
    data: ReleaseWindowIn,
    background: BackgroundTasks,
    session: SessionDep,
    container: ContainerDep,
    principal: StaffDep,
) -> RepairOrderDetail:
    result = await workflow_actions.set_release_window(
        session,
        order_id=order_id,
        actor=principal.user,
        release_min=data.release_min,
        release_max=data.release_max,
        now=utcnow(),
    )
    notifications.schedule(background, container, order_id, result.notification)
    return await _detail(session, container, result)


@router.put("/{order_id}/payment-status", response_model=RepairOrderDetail)
async def set_payment_status(
    order_id: uuid.UUID,
    data: PaymentStatusIn,
    _module: PaymentModuleDep,
    session: SessionDep,
    container: ContainerDep,
    principal: StaffDep,
) -> RepairOrderDetail:
    result = await workflow_actions.change_payment_status(
        session,
        order_id=order_id,
        actor=principal.user,
        payment_status=data.payment_status,
        comment=data.comment,
        now=utcnow(),
    )
    return await _detail(session, container, result)


@router.post("/{order_id}/close", response_model=RepairOrderDetail)
async def close_order(
    order_id: uuid.UUID,
    data: CommentOptionalIn,
    background: BackgroundTasks,
    session: SessionDep,
    container: ContainerDep,
    principal: StaffDep,
) -> RepairOrderDetail:
    result = await workflow_actions.close(
        session, order_id=order_id, actor=principal.user, comment=data.comment, now=utcnow()
    )
    notifications.schedule(background, container, order_id, result.notification)
    return await _detail(session, container, result)
