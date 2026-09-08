"""``SMS_PROVIDER=log`` : simulation locale (SPECS §10.2).

Une seule ligne de log, destinataire masqué, **jamais le corps ni le code**. Si l'exposition de
développement est active, dépose le code dans le :class:`DevOtpStore`.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.adapters.dev_otp_store import DevOtpStore
from app.domain.enums import NotificationTemplate
from app.domain.normalization import mask_phone
from app.ports.sms_sender import SmsMessage, SmsResult

logger = logging.getLogger(__name__)


class LogSmsSender:
    provider_name = "LOG"

    def __init__(
        self, dev_otp_store: DevOtpStore | None = None, otp_ttl_seconds: int = 300
    ) -> None:
        self._dev_store = dev_otp_store
        self._otp_ttl = timedelta(seconds=otp_ttl_seconds)

    async def send(self, message: SmsMessage) -> SmsResult:
        logger.info(
            "sms.simulated",
            extra={
                "to_masked": mask_phone(message.to_e164),
                "template": message.template_key,
                "notification_log_id": str(message.notification_log_id),
            },
        )
        if self._dev_store is not None and message.template_key == NotificationTemplate.OTP_CODE:
            code = message.variables.get("code")
            if code:
                now = datetime.now(UTC)
                self._dev_store.put(message.to_e164, code, now, now + self._otp_ttl)
        return SmsResult(status="SENT", provider_message_id=None)
