"""Envoi de SMS (SPECS §10.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol
from uuid import UUID


@dataclass(frozen=True)
class SmsMessage:
    to_e164: str
    template_key: str
    body: str
    variables: dict[str, str] = field(default_factory=dict)
    notification_log_id: UUID | None = None


@dataclass(frozen=True)
class SmsResult:
    status: Literal["SENT", "FAILED"]
    provider_message_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class SmsSender(Protocol):
    provider_name: str

    async def send(self, message: SmsMessage) -> SmsResult: ...
