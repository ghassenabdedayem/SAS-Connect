"""Dossiers : création transactionnelle, listes, fiches, présentation (SPECS §7.5, §7.4)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.common import AuthorRef, PageParams
from app.api.schemas.orders import (
    ApplicabilityEntry,
    CustomerOrderDetail,
    CustomerOrderSummary,
    CustomerReleaseEntry,
    CustomerStaffRef,
    CustomerStatusEntry,
    CustomerTransition,
    CustomerVehicleRef,
    ExistingRef,
    OrderCreateIn,
    PaymentHistoryEntry,
    ReleaseWindowEntry,
    RepairOrderDetail,
    RepairOrderSummary,
    StatusHistoryEntry,
    StepView,
    VehicleRef,
)
from app.core.config import Settings
from app.core.errors import AppError, not_found
from app.db.models import (
    AppUser,
    Customer,
    PaymentStatusHistory,
    ReleaseWindowHistory,
    RepairOrder,
    RepairOrderStep,
    StatusHistory,
    StepApplicabilityHistory,
    Vehicle,
)
from app.domain import workflow
from app.domain.enums import ApplicabilityPhase, OrderStatus, TransitionType
from app.services import customers as customers_service
from app.services.clock import local_today
from app.services.references import next_reference

_STATUS_POSITION = case(
    {status.value: workflow.position(status) for status in OrderStatus},
    value=RepairOrder.current_status,
)


@dataclass
class OrderBundle:
    order: RepairOrder
    vehicle: Vehicle
    customer: Customer
    steps: dict[OrderStatus, RepairOrderStep]


# --- Chargement --------------------------------------------------------------------------------


async def load_bundle(
    session: AsyncSession, order_id: uuid.UUID, *, for_update: bool = False
) -> OrderBundle:
    query = select(RepairOrder).where(RepairOrder.id == order_id)
    if for_update:
        query = query.with_for_update()
    order = await session.scalar(query)
    if order is None:
        raise not_found("repair order")
    vehicle = await session.get(Vehicle, order.vehicle_id)
    customer = await session.get(Customer, vehicle.customer_id) if vehicle else None
    if vehicle is None or customer is None:
        raise not_found("repair order")
    steps = await load_steps(session, order.id)
    return OrderBundle(order=order, vehicle=vehicle, customer=customer, steps=steps)


async def load_steps(
    session: AsyncSession, order_id: uuid.UUID
) -> dict[OrderStatus, RepairOrderStep]:
    rows = (
        await session.execute(
            select(RepairOrderStep).where(RepairOrderStep.repair_order_id == order_id)
        )
    ).scalars()
    return {row.step: row for row in rows}


def order_state(bundle: OrderBundle) -> workflow.OrderState:
    order = bundle.order
    return workflow.OrderState(
        current_status=order.current_status,
        applicable={step: row.applicable for step, row in bundle.steps.items()},
        payment_status=order.payment_status,
        closed=order.closed_at is not None,
        closure_reason=order.closure_reason,
        entry_date=order.entry_date,
        release_min=order.release_min,
        release_max=order.release_max,
    )


# --- Création (SPECS §7.5.2) -------------------------------------------------------------------


async def create_order(
    session: AsyncSession, data: OrderCreateIn, author: AppUser, settings: Settings, now: datetime
) -> tuple[OrderBundle, str | None]:
    customer_temporary_password: str | None = None
    if isinstance(data.customer, ExistingRef):
        customer = await customers_service.get_customer(session, data.customer.id)
    else:
        customer, customer_temporary_password = await customers_service.create_customer(
            session, data.customer, author, settings
        )

    if isinstance(data.vehicle, ExistingRef):
        vehicle = await customers_service.get_vehicle(session, data.vehicle.id)
        if vehicle.customer_id != customer.id:
            raise AppError(
                "VALIDATION_ERROR",
                "vehicle does not belong to this customer",
                details={
                    "errors": [
                        {"field": "vehicle", "reason": "vehicle does not belong to this customer"}
                    ]
                },
            )
    else:
        vehicle = await customers_service.create_vehicle(session, customer, data.vehicle, author)

    open_order = await session.scalar(
        select(RepairOrder.id).where(
            RepairOrder.vehicle_id == vehicle.id, RepairOrder.closed_at.is_(None)
        )
    )
    if open_order is not None:
        raise AppError("VEHICLE_HAS_OPEN_ORDER", "this vehicle already has an open repair order")

    today = local_today(settings)
    entry_date = data.order.entry_date or today
    applicable, transition = workflow.create_order(data.order.not_applicable_steps)

    order = RepairOrder(
        vehicle_id=vehicle.id,
        reference=await next_reference(session, today),
        entry_date=entry_date,
        current_status=transition.to_status,
        created_by_user_id=author.id,
    )
    session.add(order)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            "VEHICLE_HAS_OPEN_ORDER", "this vehicle already has an open repair order"
        ) from exc

    steps: dict[OrderStatus, RepairOrderStep] = {}
    for step in workflow.STEP_ORDER:
        row = RepairOrderStep(
            repair_order_id=order.id,
            step=step,
            position=workflow.position(step),
            is_conditional=workflow.is_conditional(step),
            applicable=applicable[step],
        )
        session.add(row)
        steps[step] = row
        if not applicable[step]:
            session.add(
                StepApplicabilityHistory(
                    repair_order_id=order.id,
                    step=step,
                    applicable_before=True,
                    applicable_after=False,
                    phase=ApplicabilityPhase.DIAGNOSTIC,
                    author_user_id=author.id,
                    occurred_at=now,
                )
            )
    session.add(
        StatusHistory(
            repair_order_id=order.id,
            from_status=None,
            to_status=transition.to_status,
            transition_type=transition.transition_type,
            author_user_id=author.id,
            occurred_at=now,
        )
    )
    bundle = OrderBundle(order=order, vehicle=vehicle, customer=customer, steps=steps)
    if data.order.release_min is not None or data.order.release_max is not None:
        if data.order.release_min is None or data.order.release_max is None:
            raise AppError(
                "VALIDATION_ERROR",
                "release_min and release_max go together",
                details={
                    "errors": [
                        {"field": "release_min", "reason": "both bounds are required"},
                        {"field": "release_max", "reason": "both bounds are required"},
                    ]
                },
            )
        change = workflow.set_release_window(
            order_state(bundle), author.role, data.order.release_min, data.order.release_max
        )
        order.release_min, order.release_max = change.min_after, change.max_after
        session.add(
            ReleaseWindowHistory(
                repair_order_id=order.id,
                min_before=None,
                max_before=None,
                min_after=change.min_after,
                max_after=change.max_after,
                author_user_id=author.id,
                occurred_at=now,
            )
        )
    await session.commit()
    return bundle, customer_temporary_password


# --- Listes -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class OrderFilters:
    scope: str = "open"
    statuses: Sequence[OrderStatus] = ()
    late: bool = False
    search: str | None = None
    sort: str = "status"
    order: str = "asc"
    vehicle_id: uuid.UUID | None = None


async def list_orders(
    session: AsyncSession, filters: OrderFilters, page: PageParams, settings: Settings
) -> tuple[list[tuple[RepairOrder, Vehicle, Customer]], int]:
    today = local_today(settings)
    base = (
        select(RepairOrder, Vehicle, Customer)
        .join(Vehicle, Vehicle.id == RepairOrder.vehicle_id)
        .join(Customer, Customer.id == Vehicle.customer_id)
    )
    if filters.scope == "open":
        base = base.where(RepairOrder.closed_at.is_(None))
    elif filters.scope == "closed":
        base = base.where(RepairOrder.closed_at.is_not(None))
    if filters.statuses:
        base = base.where(RepairOrder.current_status.in_(list(filters.statuses)))
    if filters.late:
        base = base.where(RepairOrder.closed_at.is_(None), RepairOrder.release_max < today)
    if filters.vehicle_id is not None:
        base = base.where(RepairOrder.vehicle_id == filters.vehicle_id)
    if filters.search:
        clauses = customers_service.search_filters(filters.search).all()
        if clauses:
            base = base.where(or_(*clauses))

    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    sort_columns: dict[str, list[Any]] = {
        "entry_date": [RepairOrder.entry_date],
        "release_max": [RepairOrder.release_max],
        "updated_at": [RepairOrder.updated_at],
        "status": [_STATUS_POSITION, RepairOrder.entry_date],
    }
    columns = sort_columns.get(filters.sort, sort_columns["status"])
    ordering = [c.desc() if filters.order == "desc" else c.asc() for c in columns]
    rows = (
        await session.execute(base.order_by(*ordering).offset(page.offset).limit(page.page_size))
    ).all()
    return [(r[0], r[1], r[2]) for r in rows], int(total or 0)


async def orders_of_vehicle(session: AsyncSession, vehicle_id: uuid.UUID) -> Sequence[RepairOrder]:
    return (
        (
            await session.execute(
                select(RepairOrder)
                .where(RepairOrder.vehicle_id == vehicle_id)
                .order_by(RepairOrder.entry_date.desc(), RepairOrder.created_at.desc())
            )
        )
        .scalars()
        .all()
    )


async def active_order_of_vehicle(
    session: AsyncSession, vehicle_id: uuid.UUID
) -> RepairOrder | None:
    order: RepairOrder | None = await session.scalar(
        select(RepairOrder).where(
            RepairOrder.vehicle_id == vehicle_id, RepairOrder.closed_at.is_(None)
        )
    )
    return order


# --- Présentation staff -------------------------------------------------------------------------


def summary(
    order: RepairOrder,
    vehicle: Vehicle,
    customer: Customer,
    steps: dict[OrderStatus, RepairOrderStep] | None,
    today: date,
) -> RepairOrderSummary:
    next_step: OrderStatus | None = None
    if steps is not None:
        bundle = OrderBundle(order=order, vehicle=vehicle, customer=customer, steps=steps)
        state = order_state(bundle)
        next_step = None if state.closed else workflow.next_applicable(state)
    return RepairOrderSummary(
        id=order.id,
        reference=order.reference,
        entry_date=order.entry_date,
        current_status=order.current_status,
        next_step=next_step,
        payment_status=order.payment_status,
        release_min=order.release_min,
        release_max=order.release_max,
        is_late=order.closed_at is None
        and order.release_max is not None
        and order.release_max < today,
        closed_at=order.closed_at,
        closure_reason=order.closure_reason,
        updated_at=order.updated_at,
        vehicle=VehicleRef(
            id=vehicle.id,
            plate=vehicle.plate,
            make=vehicle.make,
            model=vehicle.model,
            color=vehicle.color,
        ),
        customer=CustomerStaffRef(
            id=customer.id,
            first_name=customer.first_name,
            last_name=customer.last_name,
            phone=customer.phone,
        ),
    )


async def summaries(
    session: AsyncSession, rows: Sequence[tuple[RepairOrder, Vehicle, Customer]], settings: Settings
) -> list[RepairOrderSummary]:
    today = local_today(settings)
    order_ids = [r[0].id for r in rows]
    steps_by_order: dict[uuid.UUID, dict[OrderStatus, RepairOrderStep]] = {
        oid: {} for oid in order_ids
    }
    if order_ids:
        for row in (
            await session.execute(
                select(RepairOrderStep).where(RepairOrderStep.repair_order_id.in_(order_ids))
            )
        ).scalars():
            steps_by_order[row.repair_order_id][row.step] = row
    return [summary(o, v, c, steps_by_order[o.id], today) for o, v, c in rows]


async def _authors(session: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, AuthorRef]:
    if not ids:
        return {}
    rows = (await session.execute(select(AppUser).where(AppUser.id.in_(ids)))).scalars()
    return {u.id: AuthorRef(id=u.id, full_name=u.full_name) for u in rows}


async def detail(
    session: AsyncSession,
    bundle: OrderBundle,
    settings: Settings,
    *,
    customer_temporary_password: str | None = None,
) -> RepairOrderDetail:
    order = bundle.order
    status_rows = (
        (
            await session.execute(
                select(StatusHistory)
                .where(StatusHistory.repair_order_id == order.id)
                .order_by(StatusHistory.occurred_at, StatusHistory.id)
            )
        )
        .scalars()
        .all()
    )
    release_rows = (
        (
            await session.execute(
                select(ReleaseWindowHistory)
                .where(ReleaseWindowHistory.repair_order_id == order.id)
                .order_by(ReleaseWindowHistory.occurred_at, ReleaseWindowHistory.id)
            )
        )
        .scalars()
        .all()
    )
    payment_rows = (
        (
            await session.execute(
                select(PaymentStatusHistory)
                .where(PaymentStatusHistory.repair_order_id == order.id)
                .order_by(PaymentStatusHistory.occurred_at, PaymentStatusHistory.id)
            )
        )
        .scalars()
        .all()
    )
    applicability_rows = (
        (
            await session.execute(
                select(StepApplicabilityHistory)
                .where(StepApplicabilityHistory.repair_order_id == order.id)
                .order_by(StepApplicabilityHistory.occurred_at, StepApplicabilityHistory.id)
            )
        )
        .scalars()
        .all()
    )
    author_ids: set[uuid.UUID] = set()
    author_ids.update(r.author_user_id for r in status_rows)
    author_ids.update(r.author_user_id for r in release_rows)
    author_ids.update(r.author_user_id for r in payment_rows)
    author_ids.update(r.author_user_id for r in applicability_rows)
    if order.closed_by_user_id:
        author_ids.add(order.closed_by_user_id)
    authors = await _authors(session, author_ids)

    base = summary(order, bundle.vehicle, bundle.customer, bundle.steps, local_today(settings))
    return RepairOrderDetail(
        **base.model_dump(),
        steps=step_views(bundle, status_rows),
        closed_by=authors.get(order.closed_by_user_id) if order.closed_by_user_id else None,
        status_history=[
            StatusHistoryEntry(
                id=r.id,
                from_status=r.from_status,
                to_status=r.to_status,
                transition_type=r.transition_type,
                comment=r.comment,
                author=authors[r.author_user_id],
                occurred_at=r.occurred_at,
            )
            for r in status_rows
        ],
        release_window_history=[
            ReleaseWindowEntry(
                id=r.id,
                min_before=r.min_before,
                max_before=r.max_before,
                min_after=r.min_after,
                max_after=r.max_after,
                author=authors[r.author_user_id],
                occurred_at=r.occurred_at,
            )
            for r in release_rows
        ],
        payment_history=[
            PaymentHistoryEntry(
                id=r.id,
                from_status=r.from_status,
                to_status=r.to_status,
                comment=r.comment,
                author=authors[r.author_user_id],
                occurred_at=r.occurred_at,
            )
            for r in payment_rows
        ],
        applicability_history=[
            ApplicabilityEntry(
                id=r.id,
                step=r.step,
                applicable_before=r.applicable_before,
                applicable_after=r.applicable_after,
                phase=r.phase,
                comment=r.comment,
                author=authors[r.author_user_id],
                occurred_at=r.occurred_at,
            )
            for r in applicability_rows
        ],
        customer_temporary_password=customer_temporary_password,
    )


def step_views(bundle: OrderBundle, status_rows: Sequence[StatusHistory]) -> list[StepView]:
    reached: dict[OrderStatus, datetime] = {}
    for row in status_rows:
        if row.transition_type in (
            TransitionType.CREATION,
            TransitionType.PROGRESSION,
            TransitionType.CORRECTION_ADMIN,
        ):
            reached[row.to_status] = row.occurred_at
    return [
        StepView(
            step=v.step,
            position=v.position,
            is_conditional=v.is_conditional,
            applicable=v.applicable,
            state=v.state,
            reached_at=v.reached_at,
        )
        for v in workflow.compute_step_states(order_state(bundle), reached)
    ]


# --- Présentation client (SPECS §7.2 : aucun auteur, aucun commentaire) -----------------------

_CUSTOMER_TRANSITION: dict[TransitionType, CustomerTransition] = {
    TransitionType.CREATION: "CREATION",
    TransitionType.PROGRESSION: "CHANGEMENT",
    TransitionType.CORRECTION_ADMIN: "CHANGEMENT",
    TransitionType.CLOTURE: "CLOTURE",
    TransitionType.ANNULATION: "ANNULATION",
}


def customer_summary(order: RepairOrder) -> CustomerOrderSummary:
    return CustomerOrderSummary(
        id=order.id,
        reference=order.reference,
        entry_date=order.entry_date,
        current_status=order.current_status,
        payment_status=order.payment_status,
        release_min=order.release_min,
        release_max=order.release_max,
        closed_at=order.closed_at,
        closure_reason=order.closure_reason,
        updated_at=order.updated_at,
    )


async def customer_detail(session: AsyncSession, bundle: OrderBundle) -> CustomerOrderDetail:
    order = bundle.order
    status_rows = (
        (
            await session.execute(
                select(StatusHistory)
                .where(StatusHistory.repair_order_id == order.id)
                .order_by(StatusHistory.occurred_at, StatusHistory.id)
            )
        )
        .scalars()
        .all()
    )
    release_rows = (
        (
            await session.execute(
                select(ReleaseWindowHistory)
                .where(ReleaseWindowHistory.repair_order_id == order.id)
                .order_by(ReleaseWindowHistory.occurred_at, ReleaseWindowHistory.id)
            )
        )
        .scalars()
        .all()
    )
    vehicle = bundle.vehicle
    return CustomerOrderDetail(
        **customer_summary(order).model_dump(),
        vehicle=CustomerVehicleRef(
            id=vehicle.id,
            plate=vehicle.plate,
            make=vehicle.make,
            model=vehicle.model,
            color=vehicle.color,
        ),
        steps=step_views(bundle, status_rows),
        status_history=[
            CustomerStatusEntry(
                to_status=r.to_status,
                transition_type=_CUSTOMER_TRANSITION[r.transition_type],
                occurred_at=r.occurred_at,
            )
            for r in status_rows
        ],
        release_window_history=[
            CustomerReleaseEntry(
                min_after=r.min_after, max_after=r.max_after, occurred_at=r.occurred_at
            )
            for r in release_rows
        ],
    )


async def overview(session: AsyncSession, settings: Settings) -> dict[str, object]:
    """Vue d'ensemble du parc (SPECS §7.6, P20)."""
    today = local_today(settings)
    late = case((RepairOrder.release_max < today, 1), else_=0)
    rows = (
        await session.execute(
            select(RepairOrder.current_status, func.count(), func.sum(late))
            .where(RepairOrder.closed_at.is_(None))
            .group_by(RepairOrder.current_status)
        )
    ).all()
    counts = {status: (0, 0) for status in OrderStatus}
    for status, count, late_count in rows:
        counts[OrderStatus(status)] = (int(count), int(late_count or 0))
    missing = await session.scalar(
        select(func.count()).where(
            RepairOrder.closed_at.is_(None), RepairOrder.release_max.is_(None)
        )
    )
    return {
        "open_total": sum(c for c, _ in counts.values()),
        "late_total": sum(late_c for _, late_c in counts.values()),
        "missing_window_total": int(missing or 0),
        "by_status": [
            {"status": status, "count": counts[status][0], "late_count": counts[status][1]}
            for status in workflow.STEP_ORDER
        ],
    }
