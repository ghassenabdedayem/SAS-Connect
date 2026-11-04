"""Machine à états — SPECS §6, tables 6.4, 6.5, 6.6, 6.7, 6.8, 6.9.

Chaque ligne des tables est couverte : transitions autorisées **et** refusées, par rôle.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.domain.enums import (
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
from app.domain.workflow import (
    CONDITIONAL_STEPS,
    STEP_ORDER,
    OrderState,
    advance,
    cancel_order,
    change_payment_status,
    close_order,
    compute_step_states,
    correct_status,
    create_order,
    default_applicability,
    is_late,
    next_applicable,
    position,
    set_applicability,
    set_release_window,
)

S = OrderStatus
STAFF = [Role.AGENT, Role.SUPER_ADMIN]
ALL_APPLICABLE = default_applicability()
NO_BODY_PAINT = default_applicability([S.TOLERIE, S.PEINTURE])
NO_MECA = default_applicability([S.MECANIQUE_ELECTRIQUE])


def state(
    status: S = S.DIAGNOSTIC,
    applicable: dict[S, bool] | None = None,
    **kwargs: object,
) -> OrderState:
    return OrderState(current_status=status, applicable=applicable or ALL_APPLICABLE, **kwargs)  # type: ignore[arg-type]


def closed_state(reason: ClosureReason = ClosureReason.RESTITUE, status: S = S.PRETE) -> OrderState:
    return state(status, closed=True, closure_reason=reason)


def code_of(excinfo: pytest.ExceptionInfo[WorkflowError]) -> str:
    return excinfo.value.code


# --- 6.1 / 6.3 -------------------------------------------------------------------------------


def test_step_order_and_positions() -> None:
    assert [position(s) for s in STEP_ORDER] == list(range(1, 10))
    assert CONDITIONAL_STEPS == {S.TOLERIE, S.PEINTURE, S.MECANIQUE_ELECTRIQUE}


def test_default_applicability_rejects_mandatory_steps() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        default_applicability([S.LAVAGE])
    assert code_of(excinfo) == "STEP_NOT_CONDITIONAL"


def test_order_state_invariants() -> None:
    with pytest.raises(ValueError):
        OrderState(current_status=S.TOLERIE, applicable=NO_BODY_PAINT)
    with pytest.raises(ValueError):
        OrderState(current_status=S.DIAGNOSTIC, applicable={S.DIAGNOSTIC: True})
    with pytest.raises(ValueError):
        OrderState(current_status=S.DIAGNOSTIC, applicable=ALL_APPLICABLE, closed=True)


# Matrice 6.5, colonne par colonne.
MATRIX_6_5 = [
    (ALL_APPLICABLE, S.DIAGNOSTIC, S.DEVIS),
    (ALL_APPLICABLE, S.DEVIS, S.COMMANDE_PIECES),
    (ALL_APPLICABLE, S.COMMANDE_PIECES, S.TOLERIE),
    (ALL_APPLICABLE, S.TOLERIE, S.PEINTURE),
    (ALL_APPLICABLE, S.PEINTURE, S.MECANIQUE_ELECTRIQUE),
    (ALL_APPLICABLE, S.MECANIQUE_ELECTRIQUE, S.CONTROLE_QUALITE),
    (ALL_APPLICABLE, S.CONTROLE_QUALITE, S.LAVAGE),
    (ALL_APPLICABLE, S.LAVAGE, S.PRETE),
    (ALL_APPLICABLE, S.PRETE, None),
    (NO_BODY_PAINT, S.DIAGNOSTIC, S.DEVIS),
    (NO_BODY_PAINT, S.DEVIS, S.COMMANDE_PIECES),
    (NO_BODY_PAINT, S.COMMANDE_PIECES, S.MECANIQUE_ELECTRIQUE),
    (NO_BODY_PAINT, S.MECANIQUE_ELECTRIQUE, S.CONTROLE_QUALITE),
    (NO_BODY_PAINT, S.CONTROLE_QUALITE, S.LAVAGE),
    (NO_BODY_PAINT, S.LAVAGE, S.PRETE),
    (NO_BODY_PAINT, S.PRETE, None),
    (NO_MECA, S.DIAGNOSTIC, S.DEVIS),
    (NO_MECA, S.DEVIS, S.COMMANDE_PIECES),
    (NO_MECA, S.COMMANDE_PIECES, S.TOLERIE),
    (NO_MECA, S.TOLERIE, S.PEINTURE),
    (NO_MECA, S.PEINTURE, S.CONTROLE_QUALITE),
    (NO_MECA, S.CONTROLE_QUALITE, S.LAVAGE),
    (NO_MECA, S.LAVAGE, S.PRETE),
    (NO_MECA, S.PRETE, None),
]


@pytest.mark.parametrize(("applicable", "current", "expected"), MATRIX_6_5)
def test_next_applicable_matrix(applicable: dict[S, bool], current: S, expected: S | None) -> None:
    assert next_applicable(state(current, applicable)) is expected


# --- 6.4 CREATE --------------------------------------------------------------------------------


def test_create_order() -> None:
    applicable, transition = create_order([S.PEINTURE])
    assert applicable[S.PEINTURE] is False and applicable[S.TOLERIE] is True
    assert transition.from_status is None
    assert transition.to_status == S.DIAGNOSTIC
    assert transition.transition_type == TransitionType.CREATION
    assert transition.notification == NotificationTemplate.ORDER_CREATED


# --- 6.4 ADVANCE -------------------------------------------------------------------------------


@pytest.mark.parametrize("actor", STAFF)
@pytest.mark.parametrize(("applicable", "current", "expected"), MATRIX_6_5)
def test_advance_by_staff(
    actor: Role, applicable: dict[S, bool], current: S, expected: S | None
) -> None:
    st = state(current, applicable)
    if expected is None:
        with pytest.raises(WorkflowError) as excinfo:
            advance(st, actor, current)
        assert code_of(excinfo) == "ALREADY_AT_LAST_STEP"
        return
    transition = advance(st, actor, current)
    assert transition.from_status == current
    assert transition.to_status == expected
    assert transition.transition_type == TransitionType.PROGRESSION
    assert transition.comment is None
    expected_notif = (
        NotificationTemplate.ORDER_READY
        if expected == S.PRETE
        else NotificationTemplate.STATUS_CHANGED
    )
    assert transition.notification == expected_notif


def test_advance_refused_for_client() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        advance(state(), Role.CLIENT, S.DIAGNOSTIC)
    assert code_of(excinfo) == "FORBIDDEN"


def test_advance_refused_on_closed_order() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        advance(closed_state(ClosureReason.ANNULE, S.DEVIS), Role.AGENT, S.DEVIS)
    assert code_of(excinfo) == "ORDER_CLOSED"


def test_advance_refused_when_stale() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        advance(state(S.DEVIS), Role.AGENT, S.DIAGNOSTIC)
    assert code_of(excinfo) == "STALE_STATE"
    assert excinfo.value.details == {"expected_status": "DIAGNOSTIC", "current_status": "DEVIS"}


# --- 6.4 CORRECT -------------------------------------------------------------------------------


@pytest.mark.parametrize("current", list(S))
@pytest.mark.parametrize("target", list(S))
def test_correct_status_super_admin_any_applicable_target(current: S, target: S) -> None:
    st = state(current, NO_MECA) if current != S.MECANIQUE_ELECTRIQUE else state(current)
    if target == current:
        with pytest.raises(WorkflowError) as excinfo:
            correct_status(st, Role.SUPER_ADMIN, target, "erreur de saisie")
        assert code_of(excinfo) == "SAME_STATUS"
        return
    if not st.applicable[target]:
        with pytest.raises(WorkflowError) as excinfo:
            correct_status(st, Role.SUPER_ADMIN, target, "erreur de saisie")
        assert code_of(excinfo) == "STEP_NOT_APPLICABLE"
        return
    transition = correct_status(st, Role.SUPER_ADMIN, target, "  erreur de saisie  ")
    assert transition.from_status == current
    assert transition.to_status == target
    assert transition.transition_type == TransitionType.CORRECTION_ADMIN
    assert transition.comment == "erreur de saisie"
    assert transition.notification == (
        NotificationTemplate.ORDER_READY
        if target == S.PRETE
        else NotificationTemplate.STATUS_CHANGED
    )


@pytest.mark.parametrize("actor", [Role.AGENT, Role.CLIENT])
def test_correct_status_refused_for_non_super_admin(actor: Role) -> None:
    with pytest.raises(WorkflowError) as excinfo:
        correct_status(state(S.LAVAGE), actor, S.DEVIS, "retour")
    assert code_of(excinfo) == "FORBIDDEN"


@pytest.mark.parametrize("comment", [None, "", "   "])
def test_correct_status_requires_comment(comment: str | None) -> None:
    with pytest.raises(WorkflowError) as excinfo:
        correct_status(state(S.LAVAGE), Role.SUPER_ADMIN, S.DEVIS, comment)
    assert code_of(excinfo) == "COMMENT_REQUIRED"


def test_correct_status_refused_on_closed_order() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        correct_status(closed_state(), Role.SUPER_ADMIN, S.LAVAGE, "x")
    assert code_of(excinfo) == "ORDER_CLOSED"


# --- 6.4 CLOSE ---------------------------------------------------------------------------------


@pytest.mark.parametrize("actor", STAFF)
def test_close_from_prete(actor: Role) -> None:
    transition = close_order(state(S.PRETE), actor, " restitué au client ")
    assert transition.transition_type == TransitionType.CLOTURE
    assert transition.from_status == transition.to_status == S.PRETE
    assert transition.closure_reason == ClosureReason.RESTITUE
    assert transition.comment == "restitué au client"
    assert transition.notification == NotificationTemplate.ORDER_CLOSED
    assert close_order(state(S.PRETE), actor).comment is None


@pytest.mark.parametrize("current", [s for s in S if s != S.PRETE])
def test_close_refused_before_prete(current: S) -> None:
    with pytest.raises(WorkflowError) as excinfo:
        close_order(state(current), Role.SUPER_ADMIN)
    assert code_of(excinfo) == "INVALID_TRANSITION"


def test_close_refused_when_closed_or_client() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        close_order(closed_state(), Role.AGENT)
    assert code_of(excinfo) == "ORDER_CLOSED"
    with pytest.raises(WorkflowError) as excinfo:
        close_order(state(S.PRETE), Role.CLIENT)
    assert code_of(excinfo) == "FORBIDDEN"


# --- 6.4 CANCEL --------------------------------------------------------------------------------


@pytest.mark.parametrize("current", list(S))
def test_cancel_from_any_open_status(current: S) -> None:
    transition = cancel_order(state(current), Role.SUPER_ADMIN, "client parti ailleurs")
    assert transition.transition_type == TransitionType.ANNULATION
    assert transition.from_status == transition.to_status == current
    assert transition.closure_reason == ClosureReason.ANNULE
    assert transition.notification == NotificationTemplate.ORDER_CANCELLED


def test_cancel_refusals() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        cancel_order(state(), Role.AGENT, "x")
    assert code_of(excinfo) == "FORBIDDEN"
    with pytest.raises(WorkflowError) as excinfo:
        cancel_order(state(), Role.SUPER_ADMIN, " ")
    assert code_of(excinfo) == "COMMENT_REQUIRED"
    with pytest.raises(WorkflowError) as excinfo:
        cancel_order(closed_state(), Role.SUPER_ADMIN, "x")
    assert code_of(excinfo) == "ORDER_CLOSED"


# --- 6.6 applicabilité -------------------------------------------------------------------------


@pytest.mark.parametrize("actor", STAFF)
@pytest.mark.parametrize("step", sorted(CONDITIONAL_STEPS, key=position))
def test_applicability_during_diagnostic(actor: Role, step: S) -> None:
    change = set_applicability(state(S.DIAGNOSTIC), actor, step, False)
    assert change == (
        change.__class__(
            step=step,
            applicable_before=True,
            applicable_after=False,
            phase=ApplicabilityPhase.DIAGNOSTIC,
            comment=None,
        )
    )


def test_applicability_after_diagnostic_requires_super_admin() -> None:
    st = state(S.COMMANDE_PIECES)
    with pytest.raises(WorkflowError) as excinfo:
        set_applicability(st, Role.AGENT, S.PEINTURE, False, "x")
    assert code_of(excinfo) == "APPLICABILITY_LOCKED"
    change = set_applicability(st, Role.SUPER_ADMIN, S.PEINTURE, False, "pas de peinture")
    assert change.phase == ApplicabilityPhase.CORRECTION_ADMIN
    assert change.comment == "pas de peinture"


def test_applicability_never_requires_a_comment() -> None:
    """[D-40] : aucune phase n'exige de commentaire."""
    after_diagnostic = set_applicability(
        state(S.COMMANDE_PIECES), Role.SUPER_ADMIN, S.PEINTURE, False
    )
    assert after_diagnostic.phase == ApplicabilityPhase.CORRECTION_ADMIN
    assert after_diagnostic.comment is None
    during = set_applicability(state(S.DIAGNOSTIC), Role.AGENT, S.PEINTURE, False, "   ")
    assert during.comment is None


def test_applicability_refusals() -> None:
    with pytest.raises(WorkflowError) as excinfo:
        set_applicability(state(), Role.AGENT, S.LAVAGE, False)
    assert code_of(excinfo) == "STEP_NOT_CONDITIONAL"
    with pytest.raises(WorkflowError) as excinfo:
        set_applicability(state(S.PEINTURE), Role.SUPER_ADMIN, S.TOLERIE, False, "x")
    assert code_of(excinfo) == "STEP_ALREADY_REACHED"
    with pytest.raises(WorkflowError) as excinfo:
        set_applicability(state(S.PEINTURE), Role.SUPER_ADMIN, S.PEINTURE, False, "x")
    assert code_of(excinfo) == "STEP_ALREADY_REACHED"
    with pytest.raises(WorkflowError) as excinfo:
        set_applicability(state(), Role.AGENT, S.TOLERIE, True)
    assert code_of(excinfo) == "NO_CHANGE"
    with pytest.raises(WorkflowError) as excinfo:
        set_applicability(closed_state(), Role.SUPER_ADMIN, S.TOLERIE, False, "x")
    assert code_of(excinfo) == "ORDER_CLOSED"
    with pytest.raises(WorkflowError) as excinfo:
        set_applicability(state(), Role.CLIENT, S.TOLERIE, False)
    assert code_of(excinfo) == "FORBIDDEN"


def test_applicability_can_be_restored_later_by_super_admin() -> None:
    st = state(S.DEVIS, NO_MECA)
    change = set_applicability(st, Role.SUPER_ADMIN, S.MECANIQUE_ELECTRIQUE, True, "finalement")
    assert change.applicable_before is False and change.applicable_after is True


# --- 6.7 règlement -----------------------------------------------------------------------------

P = PaymentStatus


@pytest.mark.parametrize("actor", STAFF)
@pytest.mark.parametrize(
    ("current", "target"),
    [(P.NON_REGLE, P.ACOMPTE_VERSE), (P.NON_REGLE, P.REGLE), (P.ACOMPTE_VERSE, P.REGLE)],
)
def test_payment_forward_by_staff(actor: Role, current: P, target: P) -> None:
    change = change_payment_status(state(payment_status=current), actor, target)
    assert change.from_status == current and change.to_status == target
    assert change.comment is None


@pytest.mark.parametrize(
    ("current", "target"),
    [(P.REGLE, P.ACOMPTE_VERSE), (P.REGLE, P.NON_REGLE), (P.ACOMPTE_VERSE, P.NON_REGLE)],
)
def test_payment_backward_rules(current: P, target: P) -> None:
    with pytest.raises(WorkflowError) as excinfo:
        change_payment_status(state(payment_status=current), Role.AGENT, target, "x")
    assert code_of(excinfo) == "FORBIDDEN"
    with pytest.raises(WorkflowError) as excinfo:
        change_payment_status(state(payment_status=current), Role.SUPER_ADMIN, target)
    assert code_of(excinfo) == "COMMENT_REQUIRED"
    change = change_payment_status(
        state(payment_status=current), Role.SUPER_ADMIN, target, "erreur"
    )
    assert change.comment == "erreur"


def test_payment_allowed_on_closed_order_and_no_change_refused() -> None:
    change = change_payment_status(closed_state(), Role.AGENT, P.REGLE)
    assert change.to_status == P.REGLE
    with pytest.raises(WorkflowError) as excinfo:
        change_payment_status(state(), Role.AGENT, P.NON_REGLE)
    assert code_of(excinfo) == "NO_CHANGE"
    with pytest.raises(WorkflowError) as excinfo:
        change_payment_status(state(), Role.CLIENT, P.REGLE)
    assert code_of(excinfo) == "FORBIDDEN"


# --- 6.8 fourchette ----------------------------------------------------------------------------


def test_release_window_set_and_update() -> None:
    st = state(entry_date=date(2026, 9, 1))
    change = set_release_window(st, Role.AGENT, date(2026, 9, 10), date(2026, 9, 12))
    assert (change.min_before, change.max_before) == (None, None)
    assert (change.min_after, change.max_after) == (date(2026, 9, 10), date(2026, 9, 12))
    st2 = state(
        entry_date=date(2026, 9, 1), release_min=date(2026, 9, 10), release_max=date(2026, 9, 12)
    )
    change2 = set_release_window(st2, Role.SUPER_ADMIN, date(2026, 9, 12), date(2026, 9, 12))
    assert change2.min_before == date(2026, 9, 10)


def test_release_window_refusals() -> None:
    st = state(
        entry_date=date(2026, 9, 1), release_min=date(2026, 9, 10), release_max=date(2026, 9, 12)
    )
    with pytest.raises(WorkflowError) as excinfo:
        set_release_window(st, Role.AGENT, date(2026, 9, 12), date(2026, 9, 10))
    assert code_of(excinfo) == "VALIDATION_ERROR"
    with pytest.raises(WorkflowError) as excinfo:
        set_release_window(st, Role.AGENT, date(2026, 8, 1), date(2026, 8, 30))
    assert code_of(excinfo) == "VALIDATION_ERROR"
    with pytest.raises(WorkflowError) as excinfo:
        set_release_window(st, Role.AGENT, date(2026, 9, 10), date(2026, 9, 12))
    assert code_of(excinfo) == "NO_CHANGE"
    with pytest.raises(WorkflowError) as excinfo:
        set_release_window(closed_state(), Role.AGENT, date(2026, 9, 10), date(2026, 9, 12))
    assert code_of(excinfo) == "ORDER_CLOSED"
    with pytest.raises(WorkflowError) as excinfo:
        set_release_window(st, Role.CLIENT, date(2026, 9, 10), date(2026, 9, 12))
    assert code_of(excinfo) == "FORBIDDEN"


# --- 6.9 état des étapes -----------------------------------------------------------------------


def test_step_states_open_order() -> None:
    reached = {
        S.DIAGNOSTIC: datetime(2026, 9, 1, tzinfo=UTC),
        S.DEVIS: datetime(2026, 9, 2, tzinfo=UTC),
    }
    views = compute_step_states(state(S.COMMANDE_PIECES, NO_BODY_PAINT), reached)
    by_step = {v.step: v for v in views}
    assert [v.position for v in views] == list(range(1, 10))
    assert by_step[S.DIAGNOSTIC].state == StepState.DONE
    assert by_step[S.DIAGNOSTIC].reached_at == reached[S.DIAGNOSTIC]
    assert by_step[S.DEVIS].state == StepState.DONE
    assert by_step[S.COMMANDE_PIECES].state == StepState.CURRENT
    assert by_step[S.TOLERIE].state == StepState.NOT_APPLICABLE
    assert by_step[S.PEINTURE].state == StepState.NOT_APPLICABLE
    assert by_step[S.MECANIQUE_ELECTRIQUE].state == StepState.UPCOMING
    assert by_step[S.PRETE].state == StepState.UPCOMING
    assert by_step[S.PRETE].reached_at is None
    assert by_step[S.TOLERIE].is_conditional and not by_step[S.LAVAGE].is_conditional


def test_step_states_delivered_and_cancelled() -> None:
    delivered = compute_step_states(closed_state(ClosureReason.RESTITUE, S.PRETE))
    assert {v.state for v in delivered} == {StepState.DONE}
    delivered_partial = compute_step_states(
        OrderState(
            current_status=S.PRETE,
            applicable=NO_MECA,
            closed=True,
            closure_reason=ClosureReason.RESTITUE,
        )
    )
    assert {v.state for v in delivered_partial} == {StepState.DONE, StepState.NOT_APPLICABLE}
    cancelled = compute_step_states(closed_state(ClosureReason.ANNULE, S.DEVIS))
    by_step = {v.step: v for v in cancelled}
    assert by_step[S.DIAGNOSTIC].state == StepState.DONE
    assert by_step[S.DEVIS].state == StepState.CURRENT
    assert by_step[S.COMMANDE_PIECES].state == StepState.UPCOMING


def test_is_late() -> None:
    st = state(release_min=date(2026, 9, 10), release_max=date(2026, 9, 12))
    assert is_late(st, date(2026, 9, 13))
    assert not is_late(st, date(2026, 9, 12))
    assert not is_late(state(), date(2026, 9, 13))
    assert not is_late(
        OrderState(
            current_status=S.PRETE,
            applicable=ALL_APPLICABLE,
            closed=True,
            closure_reason=ClosureReason.RESTITUE,
            release_min=date(2026, 9, 10),
            release_max=date(2026, 9, 12),
        ),
        date(2026, 9, 13),
    )
