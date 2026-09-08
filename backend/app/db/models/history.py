"""Tables d'historique **append-only** (SPECS §4.3, D-06).

Protégées par (1) un trigger PostgreSQL qui refuse UPDATE/DELETE, (2) l'absence de privilège
UPDATE/DELETE pour le rôle applicatif, (3) l'absence de tout code de mise à jour ici.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_check, enum_type, fk, occurred_at_column, uuid_pk
from app.domain.enums import ApplicabilityPhase, OrderStatus, PaymentStatus, TransitionType

APPEND_ONLY_TABLES: tuple[str, ...] = (
    "status_history",
    "release_window_history",
    "payment_status_history",
    "step_applicability_history",
)


class StatusHistory(Base):
    __tablename__ = "status_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    repair_order_id: Mapped[uuid.UUID] = mapped_column(fk("repair_order.id"), nullable=False)
    from_status: Mapped[OrderStatus | None] = mapped_column(enum_type(OrderStatus, "from_status"))
    to_status: Mapped[OrderStatus] = mapped_column(
        enum_type(OrderStatus, "to_status"), nullable=False
    )
    transition_type: Mapped[TransitionType] = mapped_column(
        enum_type(TransitionType, "transition_type"), nullable=False
    )
    comment: Mapped[str | None] = mapped_column(Text)
    author_user_id: Mapped[uuid.UUID] = mapped_column(fk("app_user.id"), nullable=False)
    occurred_at: Mapped[datetime] = occurred_at_column()

    __table_args__ = (
        enum_check("from_status", OrderStatus),
        enum_check("to_status", OrderStatus),
        enum_check("transition_type", TransitionType),
        CheckConstraint(
            "transition_type NOT IN ('CORRECTION_ADMIN', 'ANNULATION') "
            "OR length(btrim(comment)) >= 1",
            name="comment_required",
        ),
        Index("ix_status_history_order_time", "repair_order_id", "occurred_at"),
    )


class ReleaseWindowHistory(Base):
    __tablename__ = "release_window_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    repair_order_id: Mapped[uuid.UUID] = mapped_column(fk("repair_order.id"), nullable=False)
    min_before: Mapped[date | None] = mapped_column(Date)
    max_before: Mapped[date | None] = mapped_column(Date)
    min_after: Mapped[date] = mapped_column(Date, nullable=False)
    max_after: Mapped[date] = mapped_column(Date, nullable=False)
    author_user_id: Mapped[uuid.UUID] = mapped_column(fk("app_user.id"), nullable=False)
    occurred_at: Mapped[datetime] = occurred_at_column()

    __table_args__ = (
        CheckConstraint("min_after <= max_after", name="after_order"),
        Index("ix_release_window_history_order_time", "repair_order_id", "occurred_at"),
    )


class PaymentStatusHistory(Base):
    __tablename__ = "payment_status_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    repair_order_id: Mapped[uuid.UUID] = mapped_column(fk("repair_order.id"), nullable=False)
    from_status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus, "from_status"), nullable=False
    )
    to_status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus, "to_status"), nullable=False
    )
    comment: Mapped[str | None] = mapped_column(Text)
    author_user_id: Mapped[uuid.UUID] = mapped_column(fk("app_user.id"), nullable=False)
    occurred_at: Mapped[datetime] = occurred_at_column()

    __table_args__ = (
        enum_check("from_status", PaymentStatus),
        enum_check("to_status", PaymentStatus),
        CheckConstraint("from_status <> to_status", name="actual_change"),
        Index("ix_payment_status_history_order_time", "repair_order_id", "occurred_at"),
    )


class StepApplicabilityHistory(Base):
    __tablename__ = "step_applicability_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    repair_order_id: Mapped[uuid.UUID] = mapped_column(fk("repair_order.id"), nullable=False)
    step: Mapped[OrderStatus] = mapped_column(enum_type(OrderStatus, "step"), nullable=False)
    applicable_before: Mapped[bool] = mapped_column(Boolean, nullable=False)
    applicable_after: Mapped[bool] = mapped_column(Boolean, nullable=False)
    phase: Mapped[ApplicabilityPhase] = mapped_column(
        enum_type(ApplicabilityPhase, "phase"), nullable=False
    )
    comment: Mapped[str | None] = mapped_column(Text)
    author_user_id: Mapped[uuid.UUID] = mapped_column(fk("app_user.id"), nullable=False)
    occurred_at: Mapped[datetime] = occurred_at_column()

    __table_args__ = (
        enum_check("step", OrderStatus),
        enum_check("phase", ApplicabilityPhase),
        CheckConstraint("applicable_before <> applicable_after", name="actual_change"),
        CheckConstraint(
            "phase <> 'CORRECTION_ADMIN' OR length(btrim(comment)) >= 1", name="comment_required"
        ),
        Index("ix_step_applicability_history_order_time", "repair_order_id", "occurred_at"),
    )
