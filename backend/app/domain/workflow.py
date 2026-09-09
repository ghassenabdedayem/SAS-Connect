"""Machine à états du dossier de réparation (SPECS.md §6). Module **pur** : aucune base, aucun
framework, aucun effet de bord. Chaque fonction reçoit l'état courant et un acteur, et renvoie
la transition à enregistrer, ou lève :class:`WorkflowError` avec un code de SPECS §7.8.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from app.domain.enums import (
    PAYMENT_ORDER,
    STAFF_ROLES,
    ApplicabilityPhase,
    ClosureReason,
    NotificationTemplate,
    OrderStatus,
    PaymentStatus,
    Role,
    StepState,
    TransitionType,
)
from app.domain.errors import WorkflowError

STEP_ORDER: tuple[OrderStatus, ...] = tuple(OrderStatus)
CONDITIONAL_STEPS: frozenset[OrderStatus] = frozenset(
    {OrderStatus.TOLERIE, OrderStatus.PEINTURE, OrderStatus.MECANIQUE_ELECTRIQUE}
)
_POSITION: dict[OrderStatus, int] = {step: i for i, step in enumerate(STEP_ORDER, start=1)}


def position(step: OrderStatus) -> int:
    """Position 1..9 dans le processus."""
    return _POSITION[step]


def is_conditional(step: OrderStatus) -> bool:
    return step in CONDITIONAL_STEPS


def default_applicability(not_applicable: Iterable[OrderStatus] = ()) -> dict[OrderStatus, bool]:
    """Applicabilité initiale : tout applicable sauf les conditionnelles listées."""
    excluded = set(not_applicable)
    for step in excluded:
        if not is_conditional(step):
            raise WorkflowError(
                f"{step.value} is not a conditional step",
                code="STEP_NOT_CONDITIONAL",
                details={"step": step.value},
            )
    return {step: step not in excluded for step in STEP_ORDER}


@dataclass(frozen=True)
class OrderState:
    """Photographie d'un dossier, entrée de toutes les fonctions de domaine."""

    current_status: OrderStatus
    applicable: Mapping[OrderStatus, bool]
    payment_status: PaymentStatus = PaymentStatus.NON_REGLE
    closed: bool = False
    closure_reason: ClosureReason | None = None
    entry_date: date | None = None
    release_min: date | None = None
    release_max: date | None = None

    def __post_init__(self) -> None:
        missing = [s for s in STEP_ORDER if s not in self.applicable]
        if missing:
            raise ValueError(f"applicability missing for {[s.value for s in missing]}")
        for step in STEP_ORDER:
            if not is_conditional(step) and not self.applicable[step]:
                raise ValueError(f"mandatory step {step.value} cannot be non applicable")
        if not self.applicable[self.current_status]:
            raise ValueError(f"current status {self.current_status.value} is not applicable")
        if self.closed != (self.closure_reason is not None):
            raise ValueError("closed and closure_reason must be consistent")


@dataclass(frozen=True)
class StatusTransition:
    from_status: OrderStatus | None
    to_status: OrderStatus
    transition_type: TransitionType
    comment: str | None
    notification: NotificationTemplate | None
    closure_reason: ClosureReason | None = None


@dataclass(frozen=True)
class ApplicabilityChange:
    step: OrderStatus
    applicable_before: bool
    applicable_after: bool
    phase: ApplicabilityPhase
    comment: str | None


@dataclass(frozen=True)
class PaymentChange:
    from_status: PaymentStatus
    to_status: PaymentStatus
    comment: str | None


@dataclass(frozen=True)
class ReleaseWindowChange:
    min_before: date | None
    max_before: date | None
    min_after: date
    max_after: date


@dataclass(frozen=True)
class StepView:
    step: OrderStatus
    position: int
    is_conditional: bool
    applicable: bool
    state: StepState
    reached_at: datetime | None


# --- Gardes ---------------------------------------------------------------------------------


def _require_staff(actor: Role) -> None:
    if actor not in STAFF_ROLES:
        raise WorkflowError("staff role required", code="FORBIDDEN")


def _require_super_admin(actor: Role) -> None:
    _require_staff(actor)
    if actor != Role.SUPER_ADMIN:
        raise WorkflowError("super admin role required", code="FORBIDDEN")


def _require_open(state: OrderState) -> None:
    if state.closed:
        raise WorkflowError("repair order is closed", code="ORDER_CLOSED")


def _clean_comment(comment: str | None, *, required: bool) -> str | None:
    cleaned = (comment or "").strip()
    if required and not cleaned:
        raise WorkflowError("a comment is required for this action", code="COMMENT_REQUIRED")
    return cleaned or None


# --- Fonctions de domaine (SPECS §6.3 – §6.9) -----------------------------------------------


def next_applicable(state: OrderState) -> OrderStatus | None:
    """Première étape applicable strictement après la courante ; ``None`` depuis ``PRETE``."""
    for step in STEP_ORDER[position(state.current_status) :]:
        if state.applicable[step]:
            return step
    return None


def create_order(
    not_applicable: Iterable[OrderStatus] = (),
) -> tuple[dict[OrderStatus, bool], StatusTransition]:
    """Applicabilité initiale et transition ``CREATION`` (table 6.4, ligne CREATE)."""
    applicable = default_applicability(not_applicable)
    transition = StatusTransition(
        from_status=None,
        to_status=OrderStatus.DIAGNOSTIC,
        transition_type=TransitionType.CREATION,
        comment=None,
        notification=NotificationTemplate.ORDER_CREATED,
    )
    return applicable, transition


def advance(state: OrderState, actor: Role, expected_status: OrderStatus) -> StatusTransition:
    """Progression vers l'étape applicable suivante (table 6.4, ligne ADVANCE)."""
    _require_staff(actor)
    _require_open(state)
    if expected_status != state.current_status:
        raise WorkflowError(
            "repair order status changed since it was displayed",
            code="STALE_STATE",
            details={
                "expected_status": expected_status.value,
                "current_status": state.current_status.value,
            },
        )
    target = next_applicable(state)
    if target is None:
        raise WorkflowError("repair order is already at the last step", code="ALREADY_AT_LAST_STEP")
    return StatusTransition(
        from_status=state.current_status,
        to_status=target,
        transition_type=TransitionType.PROGRESSION,
        comment=None,
        notification=_status_notification(target),
    )


def correct_status(
    state: OrderState, actor: Role, to_status: OrderStatus, comment: str | None
) -> StatusTransition:
    """Positionnement libre par le super admin, commentaire obligatoire (ligne CORRECT)."""
    _require_super_admin(actor)
    _require_open(state)
    if to_status == state.current_status:
        raise WorkflowError("target status equals current status", code="SAME_STATUS")
    if not state.applicable[to_status]:
        raise WorkflowError(
            f"{to_status.value} is not applicable for this repair order",
            code="STEP_NOT_APPLICABLE",
            details={"step": to_status.value},
        )
    cleaned = _clean_comment(comment, required=True)
    return StatusTransition(
        from_status=state.current_status,
        to_status=to_status,
        transition_type=TransitionType.CORRECTION_ADMIN,
        comment=cleaned,
        notification=_status_notification(to_status),
    )


def close_order(state: OrderState, actor: Role, comment: str | None = None) -> StatusTransition:
    """Restitution du véhicule, depuis ``PRETE`` uniquement (ligne CLOSE) [Q-16]."""
    _require_staff(actor)
    _require_open(state)
    if state.current_status != OrderStatus.PRETE:
        raise WorkflowError(
            "a repair order can only be closed from PRETE",
            code="INVALID_TRANSITION",
            details={"current_status": state.current_status.value},
        )
    return StatusTransition(
        from_status=OrderStatus.PRETE,
        to_status=OrderStatus.PRETE,
        transition_type=TransitionType.CLOTURE,
        comment=_clean_comment(comment, required=False),
        notification=NotificationTemplate.ORDER_CLOSED,
        closure_reason=ClosureReason.RESTITUE,
    )


def cancel_order(state: OrderState, actor: Role, comment: str | None) -> StatusTransition:
    """Abandon du dossier par le super admin, commentaire obligatoire (ligne CANCEL) [Q-06]."""
    _require_super_admin(actor)
    _require_open(state)
    cleaned = _clean_comment(comment, required=True)
    return StatusTransition(
        from_status=state.current_status,
        to_status=state.current_status,
        transition_type=TransitionType.ANNULATION,
        comment=cleaned,
        notification=NotificationTemplate.ORDER_CANCELLED,
        closure_reason=ClosureReason.ANNULE,
    )


def set_applicability(
    state: OrderState,
    actor: Role,
    step: OrderStatus,
    applicable: bool,
    comment: str | None = None,
) -> ApplicabilityChange:
    """Table 6.6 : phase ``DIAGNOSTIC`` (agent ou super admin) ou ``CORRECTION_ADMIN``.

    Le commentaire n'est jamais obligatoire, quelle que soit la phase [D-40].
    """
    _require_staff(actor)
    _require_open(state)
    if not is_conditional(step):
        raise WorkflowError(
            f"{step.value} is not a conditional step",
            code="STEP_NOT_CONDITIONAL",
            details={"step": step.value},
        )
    if state.current_status == OrderStatus.DIAGNOSTIC:
        phase = ApplicabilityPhase.DIAGNOSTIC
    else:
        if actor != Role.SUPER_ADMIN:
            raise WorkflowError(
                "applicability can only be changed during DIAGNOSTIC by an agent",
                code="APPLICABILITY_LOCKED",
            )
        phase = ApplicabilityPhase.CORRECTION_ADMIN
    if position(step) <= position(state.current_status):
        raise WorkflowError(
            f"{step.value} has already been reached",
            code="STEP_ALREADY_REACHED",
            details={"step": step.value, "current_status": state.current_status.value},
        )
    if state.applicable[step] == applicable:
        raise WorkflowError("applicability unchanged", code="NO_CHANGE")
    cleaned = _clean_comment(comment, required=False)
    return ApplicabilityChange(
        step=step,
        applicable_before=state.applicable[step],
        applicable_after=applicable,
        phase=phase,
        comment=cleaned,
    )


def change_payment_status(
    state: OrderState, actor: Role, to_status: PaymentStatus, comment: str | None = None
) -> PaymentChange:
    """Table 6.7. Autorisé sur un dossier clos (l'assureur paie souvent après restitution)."""
    _require_staff(actor)
    if to_status == state.payment_status:
        raise WorkflowError("payment status unchanged", code="NO_CHANGE")
    backward = PAYMENT_ORDER[to_status] < PAYMENT_ORDER[state.payment_status]
    if backward:
        _require_super_admin(actor)
    cleaned = _clean_comment(comment, required=backward)
    return PaymentChange(from_status=state.payment_status, to_status=to_status, comment=cleaned)


def set_release_window(
    state: OrderState, actor: Role, release_min: date, release_max: date
) -> ReleaseWindowChange:
    """Section 6.8 : bornes ordonnées, postérieures ou égales à la date d'entrée, non effaçables."""
    _require_staff(actor)
    _require_open(state)
    if release_min > release_max:
        raise WorkflowError(
            "release_min must be on or before release_max",
            code="VALIDATION_ERROR",
            details={"errors": [{"field": "release_min", "reason": "must be <= release_max"}]},
        )
    if state.entry_date is not None and release_max < state.entry_date:
        raise WorkflowError(
            "release_max must be on or after entry_date",
            code="VALIDATION_ERROR",
            details={"errors": [{"field": "release_max", "reason": "must be >= entry_date"}]},
        )
    if release_min == state.release_min and release_max == state.release_max:
        raise WorkflowError("release window unchanged", code="NO_CHANGE")
    return ReleaseWindowChange(
        min_before=state.release_min,
        max_before=state.release_max,
        min_after=release_min,
        max_after=release_max,
    )


def compute_step_states(
    state: OrderState, reached_at: Mapping[OrderStatus, datetime] | None = None
) -> list[StepView]:
    """Section 6.9 : état d'affichage de chaque étape."""
    reached = reached_at or {}
    current_pos = position(state.current_status)
    delivered = state.closed and state.closure_reason == ClosureReason.RESTITUE
    views: list[StepView] = []
    for step in STEP_ORDER:
        pos = position(step)
        if not state.applicable[step]:
            step_state = StepState.NOT_APPLICABLE
        elif delivered or pos < current_pos:
            step_state = StepState.DONE
        elif pos == current_pos:
            step_state = StepState.CURRENT
        else:
            step_state = StepState.UPCOMING
        views.append(
            StepView(
                step=step,
                position=pos,
                is_conditional=is_conditional(step),
                applicable=state.applicable[step],
                state=step_state,
                reached_at=reached.get(step),
            )
        )
    return views


def is_late(state: OrderState, today: date) -> bool:
    """Dossier ouvert dont la borne haute est dépassée (glossaire « En retard »)."""
    return not state.closed and state.release_max is not None and state.release_max < today


def _status_notification(target: OrderStatus) -> NotificationTemplate:
    if target == OrderStatus.PRETE:
        return NotificationTemplate.ORDER_READY
    return NotificationTemplate.STATUS_CHANGED
