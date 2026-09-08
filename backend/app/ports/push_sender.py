"""Envoi de notifications push (SPECS §10.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol
from uuid import UUID


@dataclass(frozen=True)
class PushMessage:
    device_id: UUID
    push_token: str
    title: str
    body: str
    data: dict[str, str] = field(default_factory=dict)
    notification_log_id: UUID | None = None


@dataclass(frozen=True)
class PushResult:
    device_id: UUID
    status: Literal["SENT", "FAILED", "UNREGISTERED", "DELIVERED"]
    provider_message_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class PushSender(Protocol):
    provider_name: str

    async def send_batch(self, messages: list[PushMessage]) -> list[PushResult]: ...

    async def check_receipts(self, ticket_ids: list[str]) -> dict[str, PushResult]: ...
