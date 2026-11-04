"""DTO clients, véhicules, dossiers — vues staff et vues client (SPECS §7.2)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.schemas.common import AuthorRef
from app.domain.enums import (
    ApplicabilityPhase,
    ClosureReason,
    OrderStatus,
    PaymentStatus,
    StepState,
    TransitionType,
)

# --- Entrées -----------------------------------------------------------------------------------


class CustomerIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=1, max_length=32)
    preferred_language: Literal["fr", "ar"] = "fr"

    @field_validator("first_name", "last_name")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be blank")
        return cleaned


class VehicleIn(BaseModel):
    plate: str = Field(min_length=1, max_length=20)
    make: str = Field(min_length=1, max_length=60)
    model: str = Field(min_length=1, max_length=60)
    color: str | None = Field(default=None, max_length=40)
    year: int | None = Field(default=None, ge=1950, le=2100)

    @field_validator("make", "model")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be blank")
        return cleaned


class VehicleUpdateIn(VehicleIn):
    customer_id: uuid.UUID | None = None


class ExistingRef(BaseModel):
    id: uuid.UUID


class OrderFieldsIn(BaseModel):
    entry_date: date | None = None
    release_min: date | None = None
    release_max: date | None = None
    not_applicable_steps: list[OrderStatus] = Field(default_factory=list)


class OrderCreateIn(BaseModel):
    customer: ExistingRef | CustomerIn
    vehicle: ExistingRef | VehicleIn
    order: OrderFieldsIn = Field(default_factory=OrderFieldsIn)


class AdvanceIn(BaseModel):
    expected_status: OrderStatus


class ApplicabilityIn(BaseModel):
    applicable: bool
    comment: str | None = Field(default=None, max_length=1000)


class ReleaseWindowIn(BaseModel):
    release_min: date
    release_max: date


class PaymentStatusIn(BaseModel):
    payment_status: PaymentStatus
    comment: str | None = Field(default=None, max_length=1000)


class CommentOptionalIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class CommentRequiredIn(BaseModel):
    comment: str = Field(min_length=1, max_length=1000)


class CorrectStatusIn(CommentRequiredIn):
    to_status: OrderStatus


class StaffUserCreateIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)


# --- Vues staff --------------------------------------------------------------------------------


class CustomerView(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    phone: str
    preferred_language: str
    created_at: datetime
    updated_at: datetime


# Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP de
# SPECS §7.3/§8.2, décision du propriétaire. Le mot de passe en clair n'apparaît qu'une seule
# fois, dans la réponse de création (ou de réinitialisation) — jamais stocké ni relu ensuite.
class CustomerCreated(CustomerView):
    temporary_password: str


class CustomerPasswordReset(BaseModel):
    temporary_password: str


class CustomerListItem(CustomerView):
    vehicles_count: int


class VehicleView(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    plate: str
    make: str
    model: str
    color: str | None
    year: int | None
    created_at: datetime
    updated_at: datetime


class VehicleWithCustomer(VehicleView):
    customer: CustomerView


class VehicleRef(BaseModel):
    id: uuid.UUID
    plate: str
    make: str
    model: str
    color: str | None


class CustomerStaffRef(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    phone: str


class StepView(BaseModel):
    step: OrderStatus
    position: int
    is_conditional: bool
    applicable: bool
    state: StepState
    reached_at: datetime | None


class RepairOrderSummary(BaseModel):
    id: uuid.UUID
    reference: str
    entry_date: date
    current_status: OrderStatus
    next_step: OrderStatus | None
    payment_status: PaymentStatus
    release_min: date | None
    release_max: date | None
    is_late: bool
    closed_at: datetime | None
    closure_reason: ClosureReason | None
    updated_at: datetime
    vehicle: VehicleRef
    customer: CustomerStaffRef


class StatusHistoryEntry(BaseModel):
    id: uuid.UUID
    from_status: OrderStatus | None
    to_status: OrderStatus
    transition_type: TransitionType
    comment: str | None
    author: AuthorRef
    occurred_at: datetime


class ReleaseWindowEntry(BaseModel):
    id: uuid.UUID
    min_before: date | None
    max_before: date | None
    min_after: date
    max_after: date
    author: AuthorRef
    occurred_at: datetime


class PaymentHistoryEntry(BaseModel):
    id: uuid.UUID
    from_status: PaymentStatus
    to_status: PaymentStatus
    comment: str | None
    author: AuthorRef
    occurred_at: datetime


class ApplicabilityEntry(BaseModel):
    id: uuid.UUID
    step: OrderStatus
    applicable_before: bool
    applicable_after: bool
    phase: ApplicabilityPhase
    comment: str | None
    author: AuthorRef
    occurred_at: datetime


class RepairOrderDetail(RepairOrderSummary):
    steps: list[StepView]
    closed_by: AuthorRef | None
    status_history: list[StatusHistoryEntry]
    release_window_history: list[ReleaseWindowEntry]
    payment_history: list[PaymentHistoryEntry]
    applicability_history: list[ApplicabilityEntry]
    # Écart signalé (PROGRESS.md) : authentification client par mot de passe. Renseigné une
    # seule fois, uniquement dans la réponse de création d'un nouveau client via l'assistant.
    customer_temporary_password: str | None = None


class VehicleSheet(VehicleWithCustomer):
    active_order: RepairOrderDetail | None
    orders: list[RepairOrderSummary]


class CustomerSheetVehicle(VehicleView):
    active_order: RepairOrderSummary | None


class CustomerSheet(CustomerView):
    vehicles: list[CustomerSheetVehicle]


class StatusCount(BaseModel):
    status: OrderStatus
    count: int
    late_count: int


class OverviewOut(BaseModel):
    open_total: int
    late_total: int
    missing_window_total: int
    by_status: list[StatusCount]
    pending_user_requests: int


class NotificationLogView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    channel: str
    provider: str
    template_key: str
    customer_id: uuid.UUID
    device_id: uuid.UUID | None
    repair_order_id: uuid.UUID | None
    recipient_masked: str
    payload: dict[str, object]
    status: str
    provider_message_id: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    sent_at: datetime | None
    updated_at: datetime


# --- Vues client (jamais d'auteur, jamais de commentaire, jamais d'autre client) -------------

CustomerTransition = Literal["CREATION", "CHANGEMENT", "CLOTURE", "ANNULATION"]


class CustomerOrderSummary(BaseModel):
    id: uuid.UUID
    reference: str
    entry_date: date
    current_status: OrderStatus
    payment_status: PaymentStatus
    release_min: date | None
    release_max: date | None
    closed_at: datetime | None
    closure_reason: ClosureReason | None
    updated_at: datetime


class CustomerVehicleView(BaseModel):
    id: uuid.UUID
    plate: str
    make: str
    model: str
    color: str | None
    year: int | None
    active_order: CustomerOrderSummary | None
    orders_count: int


class CustomerVehicleDetail(CustomerVehicleView):
    orders: list[CustomerOrderSummary]


class CustomerStatusEntry(BaseModel):
    to_status: OrderStatus
    transition_type: CustomerTransition
    occurred_at: datetime


class CustomerReleaseEntry(BaseModel):
    min_after: date
    max_after: date
    occurred_at: datetime


class CustomerVehicleRef(BaseModel):
    id: uuid.UUID
    plate: str
    make: str
    model: str
    color: str | None


class CustomerOrderDetail(CustomerOrderSummary):
    vehicle: CustomerVehicleRef
    steps: list[StepView]
    status_history: list[CustomerStatusEntry]
    release_window_history: list[CustomerReleaseEntry]


class MeDevice(BaseModel):
    id: uuid.UUID
    platform: str
    push_enabled: bool


class MeOut(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    preferred_language: str
    device: MeDevice
