"""``PUSH_PROVIDER=log`` : simulation locale (SPECS §10.3). Utilisé par les tests et en
développement sans appareil. ``ExpoPushSender`` (envoi réel) est livré en phase C (spec_BE_08)."""

from __future__ import annotations

import logging

from app.ports.push_sender import PushMessage, PushResult

logger = logging.getLogger(__name__)


class LogPushSender:
    provider_name = "LOG"

    async def send_batch(self, messages: list[PushMessage]) -> list[PushResult]:
        results: list[PushResult] = []
        for message in messages:
            logger.info(
                "push.simulated",
                extra={
                    "device": f"device:{str(message.device_id)[:8]}",
                    "title": message.title,
                    "notification_log_id": str(message.notification_log_id),
                },
            )
            results.append(
                PushResult(
                    device_id=message.device_id,
                    status="SENT",
                    provider_message_id=f"log-{message.notification_log_id}",
                )
            )
        return results

    async def check_receipts(self, ticket_ids: list[str]) -> dict[str, PushResult]:
        # Aucun reçu à consulter en mode simulé ; l'appelant considère l'envoi comme livré.
        return {}
