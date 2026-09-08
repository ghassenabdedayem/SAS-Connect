"""``PUSH_PROVIDER=expo`` : envoi réel via le service de push d'Expo (SPECS §10.3).

Lots de 100 messages maximum, jeton d'accès optionnel, mapping des tickets et des reçus.
Toute erreur réseau devient un résultat ``FAILED`` (``NETWORK_ERROR``) : l'appelant journalise,
l'action métier n'est jamais affectée.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.ports.push_sender import PushMessage, PushResult

logger = logging.getLogger(__name__)

BATCH_SIZE = 100
UNREGISTERED_ERRORS = {"DeviceNotRegistered"}


class ExpoPushSender:
    provider_name = "EXPO"

    def __init__(
        self,
        *,
        base_url: str = "https://exp.host/--/api/v2/push",
        access_token: str | None = None,
        client: httpx.AsyncClient | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = client
        self._timeout = timeout
        self._headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if access_token:
            self._headers["Authorization"] = f"Bearer {access_token}"

    async def _post(self, path: str, payload: Any) -> dict[str, Any]:
        if self._client is not None:
            response = await self._client.post(
                f"{self._base_url}{path}", json=payload, headers=self._headers
            )
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}{path}", json=payload, headers=self._headers
                )
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        return data

    async def send_batch(self, messages: list[PushMessage]) -> list[PushResult]:
        results: list[PushResult] = []
        for start in range(0, len(messages), BATCH_SIZE):
            chunk = messages[start : start + BATCH_SIZE]
            payload = [
                {
                    "to": m.push_token,
                    "title": m.title,
                    "body": m.body,
                    "data": m.data,
                    "sound": "default",
                    "channelId": "default",
                }
                for m in chunk
            ]
            try:
                data = await self._post("/send", payload)
                tickets = data.get("data", [])
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("push.expo.network_error", extra={"error": type(exc).__name__})
                results.extend(
                    PushResult(
                        device_id=m.device_id,
                        status="FAILED",
                        error_code="NETWORK_ERROR",
                        error_message=str(exc)[:200],
                    )
                    for m in chunk
                )
                continue
            for message, ticket in zip(chunk, tickets, strict=False):
                results.append(_ticket_result(message, ticket))
            for message in chunk[len(tickets) :]:
                results.append(
                    PushResult(device_id=message.device_id, status="FAILED", error_code="NO_TICKET")
                )
        return results

    async def check_receipts(self, ticket_ids: list[str]) -> dict[str, PushResult]:
        if not ticket_ids:
            return {}
        try:
            data = await self._post("/getReceipts", {"ids": ticket_ids})
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("push.expo.receipts_error", extra={"error": type(exc).__name__})
            return {}
        receipts: dict[str, Any] = data.get("data", {})
        mapped: dict[str, PushResult] = {}
        from uuid import UUID

        for ticket_id, receipt in receipts.items():
            placeholder = UUID(int=0)
            if receipt.get("status") == "ok":
                mapped[ticket_id] = PushResult(
                    device_id=placeholder, status="DELIVERED", provider_message_id=ticket_id
                )
            else:
                error = (receipt.get("details") or {}).get("error")
                mapped[ticket_id] = PushResult(
                    device_id=placeholder,
                    status="UNREGISTERED" if error in UNREGISTERED_ERRORS else "FAILED",
                    provider_message_id=ticket_id,
                    error_code=error,
                    error_message=str(receipt.get("message", ""))[:1000] or None,
                )
        return mapped


def _ticket_result(message: PushMessage, ticket: dict[str, Any]) -> PushResult:
    if ticket.get("status") == "ok":
        return PushResult(
            device_id=message.device_id, status="SENT", provider_message_id=ticket.get("id")
        )
    error = (ticket.get("details") or {}).get("error")
    return PushResult(
        device_id=message.device_id,
        status="UNREGISTERED" if error in UNREGISTERED_ERRORS else "FAILED",
        error_code=error or "EXPO_ERROR",
        error_message=str(ticket.get("message", ""))[:1000] or None,
    )
