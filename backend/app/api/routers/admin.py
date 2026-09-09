"""``/admin`` — vue d'ensemble, correction de statut, annulation, journal des notifications
(SPECS §7.6, P18–P20, P23). Réservé au super admin."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from app.api.deps import ContainerDep, SessionDep, SuperAdminDep
from app.api.schemas.common import AppConfigOut, AppSettingsIn, Page, PageParams
from app.api.schemas.orders import (
    CommentRequiredIn,
    CorrectStatusIn,
    NotificationLogView,
    OverviewOut,
    RepairOrderDetail,
)
from app.db.models import PAYMENT_MODULE_KEY
from app.services import (
    admin_users,
    app_settings,
    notifications,
    repair_orders,
    workflow_actions,
)
from app.services.clock import utcnow

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/settings", response_model=AppConfigOut)
async def read_settings(session: SessionDep, _: SuperAdminDep) -> AppConfigOut:
    values = await app_settings.get_all(session)
    return AppConfigOut(payment_module_enabled=values["payment_module_enabled"])


@router.put("/settings", response_model=AppConfigOut)
async def update_settings(
    data: AppSettingsIn, session: SessionDep, principal: SuperAdminDep
) -> AppConfigOut:
    """Active ou désactive le module « statut de règlement » (SPECS §4.4 bis).

    Désactiver ne supprime rien : la colonne et l'historique restent en base, seules
    l'écriture et la présentation sont coupées. Réactiver rend l'existant tel quel.
    """
    value = await app_settings.set_value(
        session,
        PAYMENT_MODULE_KEY,
        data.payment_module_enabled,
        author_user_id=principal.user.id,
        now=utcnow(),
    )
    return AppConfigOut(payment_module_enabled=value)


@router.get("/overview", response_model=OverviewOut)
async def overview(session: SessionDep, container: ContainerDep, _: SuperAdminDep) -> OverviewOut:
    data = await repair_orders.overview(session, container.settings)
    pending = await admin_users.count_pending(session)
    return OverviewOut.model_validate({**data, "pending_user_requests": pending})


@router.post("/repair-orders/{order_id}/correct-status", response_model=RepairOrderDetail)
async def correct_status(
    order_id: uuid.UUID,
    data: CorrectStatusIn,
    background: BackgroundTasks,
    session: SessionDep,
    container: ContainerDep,
    principal: SuperAdminDep,
) -> RepairOrderDetail:
    result = await workflow_actions.correct_status(
        session,
        order_id=order_id,
        actor=principal.user,
        to_status=data.to_status,
        comment=data.comment,
        now=utcnow(),
    )
    notifications.schedule(background, container, order_id, result.notification)
    return await repair_orders.detail(session, result.bundle, container.settings)


@router.post("/repair-orders/{order_id}/cancel", response_model=RepairOrderDetail)
async def cancel_order(
    order_id: uuid.UUID,
    data: CommentRequiredIn,
    background: BackgroundTasks,
    session: SessionDep,
    container: ContainerDep,
    principal: SuperAdminDep,
) -> RepairOrderDetail:
    result = await workflow_actions.cancel(
        session, order_id=order_id, actor=principal.user, comment=data.comment, now=utcnow()
    )
    notifications.schedule(background, container, order_id, result.notification)
    return await repair_orders.detail(session, result.bundle, container.settings)


@router.get("/notifications", response_model=Page[NotificationLogView])
async def list_notifications(
    session: SessionDep,
    _: SuperAdminDep,
    page: Annotated[PageParams, Depends()],
    repair_order_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    status: Annotated[list[str] | None, Query()] = None,
    channel: str | None = None,
) -> Page[NotificationLogView]:
    rows, total = await notifications.list_log(
        session,
        repair_order_id=repair_order_id,
        customer_id=customer_id,
        statuses=status or [],
        channel=channel,
        page=page,
    )
    return Page(
        items=[NotificationLogView.model_validate(r) for r in rows],
        total=total,
        page=page.page,
        page_size=page.page_size,
    )
