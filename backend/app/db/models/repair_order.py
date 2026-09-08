"""Tables ``repair_order``, ``repair_order_step`` et ``reference_sequence`` (SPECS §4.3)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    Base,
    created_at_column,
    enum_check,
    enum_type,
    fk,
    updated_at_column,
    uuid_pk,
)
from app.domain.enums import ClosureReason, OrderStatus, PaymentStatus


class RepairOrder(Base):
    __tablename__ = "repair_order"

    id: Mapped[uuid.UUID] = uuid_pk()
    vehicle_id: Mapped[uuid.UUID] = mapped_column(fk("vehicle.id"), nullable=False, index=True)
    reference: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Dénormalisé ; la source de vérité est status_history (SPECS §4.3, D-07).
    current_status: Mapped[OrderStatus] = mapped_column(
        enum_type(OrderStatus, "current_status"), nullable=False
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus, "payment_status"),
        nullable=False,
        default=PaymentStatus.NON_REGLE,
        server_default=PaymentStatus.NON_REGLE.value,
    )
    release_min: Mapped[date | None] = mapped_column(Date)
    release_max: Mapped[date | None] = mapped_column(Date)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(fk("app_user.id"))
    closure_reason: Mapped[ClosureReason | None] = mapped_column(
        enum_type(ClosureReason, "closure_reason")
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(fk("app_user.id"), nullable=False)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        enum_check("current_status", OrderStatus),
        enum_check("payment_status", PaymentStatus),
        enum_check("closure_reason", ClosureReason),
        CheckConstraint(
            "(release_min IS NULL) = (release_max IS NULL)", name="release_window_pair"
        ),
        CheckConstraint("release_min <= release_max", name="release_window_order"),
        CheckConstraint(
            "(closed_at IS NULL) = (closure_reason IS NULL) "
            "AND (closed_at IS NULL) = (closed_by_user_id IS NULL)",
            name="closure_consistency",
        ),
        # Un seul dossier ouvert par véhicule [Q-01] (D-26).
        Index(
            "uq_repair_order_vehicle_open",
            "vehicle_id",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
        Index(
            "ix_repair_order_open_status",
            "current_status",
            postgresql_where=text("closed_at IS NULL"),
        ),
        Index(
            "ix_repair_order_open_release_max",
            "release_max",
            postgresql_where=text("closed_at IS NULL"),
        ),
    )

    @property
    def is_closed(self) -> bool:
        return self.closed_at is not None


class RepairOrderStep(Base):
    __tablename__ = "repair_order_step"

    id: Mapped[uuid.UUID] = uuid_pk()
    repair_order_id: Mapped[uuid.UUID] = mapped_column(fk("repair_order.id"), nullable=False)
    step: Mapped[OrderStatus] = mapped_column(enum_type(OrderStatus, "step"), nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_conditional: Mapped[bool] = mapped_column(Boolean, nullable=False)
    applicable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        enum_check("step", OrderStatus),
        CheckConstraint("position BETWEEN 1 AND 9", name="position_range"),
        CheckConstraint("is_conditional OR applicable", name="mandatory_step_applicable"),
        UniqueConstraint("repair_order_id", "step", name="uq_repair_order_step_step"),
        UniqueConstraint("repair_order_id", "position", name="uq_repair_order_step_position"),
    )


class ReferenceSequence(Base):
    """Compteur annuel pour la référence lisible ``AAAA-NNNN`` [Q-02] (D-27)."""

    __tablename__ = "reference_sequence"

    year: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    last_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
