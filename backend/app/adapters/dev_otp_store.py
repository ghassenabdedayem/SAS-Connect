"""Exposition du code OTP en développement (SPECS §10.4).

Dictionnaire en mémoire du processus, borné, jamais persisté, jamais journalisé. Alimenté
uniquement par :class:`app.adapters.log_sms_sender.LogSmsSender`, lu uniquement par
``GET /_dev/otp``. N'est instancié que si ``APP_ENV=local`` et ``DEV_OTP_EXPOSURE_ENABLED=true``.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class DevOtpEntry:
    phone: str
    code: str
    issued_at: datetime
    expires_at: datetime


class DevOtpStore:
    def __init__(self, capacity: int = 100) -> None:
        self._capacity = capacity
        self._entries: OrderedDict[str, DevOtpEntry] = OrderedDict()

    def put(self, phone_e164: str, code: str, issued_at: datetime, expires_at: datetime) -> None:
        self._entries.pop(phone_e164, None)
        self._entries[phone_e164] = DevOtpEntry(phone_e164, code, issued_at, expires_at)
        while len(self._entries) > self._capacity:
            self._entries.popitem(last=False)

    def get(self, phone_e164: str, now: datetime | None = None) -> DevOtpEntry | None:
        entry = self._entries.get(phone_e164)
        if entry is None:
            return None
        if entry.expires_at <= (now or datetime.now(UTC)):
            self._entries.pop(phone_e164, None)
            return None
        return entry

    def __len__(self) -> int:
        return len(self._entries)

    def __repr__(self) -> str:  # jamais de code dans une représentation
        return f"DevOtpStore(entries={len(self._entries)})"
