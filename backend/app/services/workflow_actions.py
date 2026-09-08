"""Actions sur un dossier : chaque transition passe par ``app.domain.workflow`` puis écrit les
historiques append-only et le statut dénormalisé (SPECS §6, §7.5, §7.6, D-35).

Aucune règle métier ici : si le domaine refuse, l'action est refusée.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AppUser,
    PaymentStatusHistory,
    ReleaseWindowHistory,
    StatusHistory,
    StepApplicabilityHistory,
)
from app.domain import workflow
from app.domain.enums import NotificationTemplate, OrderStatus, PaymentStatus
from app.services.repair_orders import OrderBundle, load_bundle, order_state


@dataclass(frozen=True)
class ActionResult:
    bundle: OrderBundle
    notification: NotificationTemplate | None = None


async def _apply_status_transition(
    session: AsyncSession,
    bundle: OrderBundle,
    transition: workflow.StatusTransition,
    actor: AppUser,
    now: datetime,
) -> ActionResult:
    order = bundle.order
    order.current_status = transition.to_status
    if transition.closure_reason is not None:
        order.closed_at = now
        order.closed_by_user_id = actor.id
        order.closure_reason = transition.closure_reason
    session.add(
        StatusHistory(
            repair_order_id=order.id,
            from_status=transition.from_status,
            to_status=transition.to_status,
            transition_type=transition.transition_type,
            comment=transition.comment,
            author_user_id=actor.id,
            occurred_at=now,
        )
    )
    await session.commit()
    return ActionResult(bundle=bundle, notification=transition.notification)


async def advance(
    session: AsyncSession,
    *,
    order_id: uuid.UUID,
    actor: AppUser,
    expected_status: OrderStatus,
    now: datetime,
) -> ActionResult:
    bundle = await load_bundle(session, order_id, for_update=True)
    transition = workflow.advance(order_state(bundle), actor.role, expected_status)
    return await _apply_status_transition(session, bundle, transition, actor, now)


async def correct_status(
    session: AsyncSession,
    *,
    order_id: uuid.UUID,
    actor: AppUser,
    to_status: OrderStatus,
    comment: str,
    now: datetime,
) -> ActionResult:
    bundle = await load_bundle(session, order_id, for_update=True)
    transition = workflow.correct_status(order_state(bundle), actor.role, to_status, comment)
    return await _apply_status_transition(session, bundle, transition, actor, now)


async def close(
    session: AsyncSession,
    *,
    order_id: uuid.UUID,
    actor: AppUser,
    comment: str | None,
    now: datetime,
) -> ActionResult:
    bundle = await load_bundle(session, order_id, for_update=True)
    transition = workflow.close_order(order_state(bundle), actor.role, comment)
    return await _apply_status_transition(session, bundle, transition, actor, now)


async def cancel(
    session: AsyncSession, *, order_id: uuid.UUID, actor: AppUser, comment: str, now: datetime
) -> ActionResult:
    bundle = await load_bundle(session, order_id, for_update=True)
    transition = workflow.cancel_order(order_state(bundle), actor.role, comment)
    return await _apply_status_transition(session, bundle, transition, actor, now)


async def set_applicability(
    session: AsyncSession,
    *,
    order_id: uuid.UUID,
    actor: AppUser,
    step: OrderStatus,
    applicable: bool,
    comment: str | None,
    now: datetime,
) -> ActionResult:
    bundle = await load_bundle(session, order_id, for_update=True)
    change = workflow.set_applicability(order_state(bundle), actor.role, step, applicable, comment)
    row = bundle.steps[step]
    row.applicable = change.applicable_after
    session.add(
        StepApplicabilityHistory(
            repair_order_id=bundle.order.id,
            step=step,
            applicable_before=change.applicable_before,
            applicable_after=change.applicable_after,
            phase=change.phase,
            comment=change.comment,
            author_user_id=actor.id,
            occurred_at=now,
        )
    )
    await session.commit()
    return ActionResult(bundle=bundle)


async def set_release_window(
    session: AsyncSession,
    *,
    order_id: uuid.UUID,
    actor: AppUser,
    release_min: date,
    release_max: date,
    now: datetime,
) -> ActionResult:
    bundle = await load_bundle(session, order_id, for_update=True)
    change = workflow.set_release_window(order_state(bundle), actor.role, release_min, release_max)
    order = bundle.order
    order.release_min, order.release_max = change.min_after, change.max_after
    session.add(
        ReleaseWindowHistory(
            repair_order_id=order.id,
            min_before=change.min_before,
            max_before=change.max_before,
            min_after=change.min_after,
            max_after=change.max_after,
            author_user_id=actor.id,
            occurred_at=now,
        )
    )
    await session.commit()
    return ActionResult(bundle=bundle, notification=NotificationTemplate.RELEASE_WINDOW_CHANGED)


async def change_payment_status(
    session: AsyncSession,
    *,
    order_id: uuid.UUID,
    actor: AppUser,
    payment_status: PaymentStatus,
    comment: str | None,
    now: datetime,
) -> ActionResult:
    bundle = await load_bundle(session, order_id, for_update=True)
    change = workflow.change_payment_status(
        order_state(bundle), actor.role, payment_status, comment
    )
    bundle.order.payment_status = change.to_status
    session.add(
        PaymentStatusHistory(
            repair_order_id=bundle.order.id,
            from_status=change.from_status,
            to_status=change.to_status,
            comment=change.comment,
            author_user_id=actor.id,
            occurred_at=now,
        )
    )
    await session.commit()
    return ActionResult(bundle=bundle)
