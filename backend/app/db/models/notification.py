"""Table ``notification_log`` (SPECS §4.3). Ne contient jamais de secret."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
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
from app.domain.enums import NotificationChannel, NotificationStatus


class NotificationLog(Base):
    __tablename__ = "notification_log"

    id: Mapped[uuid.UUID] = uuid_pk()
    channel: Mapped[NotificationChannel] = mapped_column(
        enum_type(NotificationChannel, "channel"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    template_key: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(fk("customer.id"), nullable=False)
    device_id: Mapped[uuid.UUID | None] = mapped_column(fk("customer_device.id"))
    repair_order_id: Mapped[uuid.UUID | None] = mapped_column(fk("repair_order.id"))
    recipient_masked: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    status: Mapped[NotificationStatus] = mapped_column(
        enum_type(NotificationStatus, "status"), nullable=False
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(128))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        enum_check("channel", NotificationChannel),
        enum_check("status", NotificationStatus),
        Index("ix_notification_log_order", "repair_order_id", "created_at"),
        Index("ix_notification_log_status_time", "status", "created_at"),
        Index("ix_notification_log_customer", "customer_id", "created_at"),
    )
