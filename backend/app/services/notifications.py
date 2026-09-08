"""Notifications client : déclenchement **après commit**, en tâche d'arrière-plan, sans jamais
affecter l'action métier (SPECS §11, amendement repli SMS du 2026-09-09).

Pour un événement : une ligne ``notification_log`` par appareil push actif ; si le client n'a
aucun appareil push et que le repli est activé, une ligne SMS. Chaque tentative est journalisée
avec son résultat. Aucun réessai automatique en v1.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import BackgroundTasks
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.common import PageParams
from app.core.container import Container
from app.db.models import Customer, CustomerDevice, NotificationLog, RepairOrder, Vehicle
from app.domain.enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationTemplate,
    PushDisabledReason,
)
from app.domain.normalization import mask_phone
from app.i18n import label, render
from app.ports.push_sender import PushMessage, PushResult
from app.ports.sms_sender import SmsMessage
from app.services.clock import format_local_date

logger = logging.getLogger(__name__)

Template = NotificationTemplate


def schedule(
    background: BackgroundTasks,
    container: Container,
    order_id: uuid.UUID,
    template: NotificationTemplate | None,
) -> None:
    """Planifie l'envoi après la réponse HTTP (donc après le commit de l'action)."""
    if template is None:
        return
    background.add_task(dispatch, container, order_id, template)


async def dispatch(
    container: Container, order_id: uuid.UUID, template: NotificationTemplate
) -> None:
    try:
        await _dispatch(container, order_id, template)
    except Exception:  # noqa: BLE001 — un échec d'envoi ne remonte jamais
        logger.exception("notification.dispatch_failed", extra={"repair_order_id": str(order_id)})


async def _dispatch(
    container: Container, order_id: uuid.UUID, template: NotificationTemplate
) -> None:
    settings = container.settings
    async with container.session_factory() as session:
        order = await session.get(RepairOrder, order_id)
        vehicle = await session.get(Vehicle, order.vehicle_id) if order else None
        customer = await session.get(Customer, vehicle.customer_id) if vehicle else None
        if order is None or vehicle is None or customer is None:
            return

        variables = _variables(order, vehicle, template, settings)
        rendered = render(template.value, customer.preferred_language, **variables)
        payload = {k: v for k, v in variables.items() if k != "vehicle"}
        data = {"type": "REPAIR_ORDER", "repair_order_id": str(order.id)}

        devices = (
            (
                await session.execute(
                    select(CustomerDevice).where(
                        CustomerDevice.customer_id == customer.id,
                        CustomerDevice.revoked_at.is_(None),
                        CustomerDevice.push_token.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
        )

        push_logs: dict[uuid.UUID, NotificationLog] = {}
        push_messages: list[PushMessage] = []
        for device in devices:
            log = NotificationLog(
                channel=NotificationChannel.PUSH,
                provider=container.push_sender.provider_name,
                template_key=template.value,
                customer_id=customer.id,
                device_id=device.id,
                repair_order_id=order.id,
                recipient_masked=f"device:{str(device.id)[:8]}",
                payload=payload,
                status=NotificationStatus.PENDING,
            )
            session.add(log)
            await session.flush()
            push_logs[device.id] = log
            assert device.push_token is not None
            push_messages.append(
                PushMessage(
                    device_id=device.id,
                    push_token=device.push_token,
                    title=rendered.title,
                    body=rendered.body,
                    data=data,
                    notification_log_id=log.id,
                )
            )

        sms_log: NotificationLog | None = None
        sms_message: SmsMessage | None = None
        if not devices and settings.notification_sms_fallback_enabled:
            phone = customer.phone
            sms_log = NotificationLog(
                channel=NotificationChannel.SMS,
                provider=container.sms_sender.provider_name,
                template_key=template.value,
                customer_id=customer.id,
                repair_order_id=order.id,
                recipient_masked=mask_phone(phone),
                payload=payload,
                status=NotificationStatus.PENDING,
            )
            session.add(sms_log)
            await session.flush()
            sms_message = SmsMessage(
                to_e164=phone,
                template_key=template.value,
                body=rendered.body,
                variables={},
                notification_log_id=sms_log.id,
            )
        await session.commit()

        if push_messages:
            try:
                results = await container.push_sender.send_batch(push_messages)
            except Exception as exc:  # noqa: BLE001
                results = [
                    PushResult(
                        device_id=m.device_id,
                        status="FAILED",
                        error_code="SENDER_ERROR",
                        error_message=str(exc)[:200],
                    )
                    for m in push_messages
                ]
            now = datetime.now(UTC)
            for result in results:
                entry = push_logs.get(result.device_id)
                if entry is None:
                    continue
                _apply_result(
                    entry,
                    result.status,
                    result.provider_message_id,
                    result.error_code,
                    result.error_message,
                    now,
                )
                if result.status == "UNREGISTERED":
                    gone = await session.get(CustomerDevice, result.device_id)
                    if gone is not None:
                        gone.push_token = None
                        gone.push_token_updated_at = now
                        gone.push_disabled_reason = PushDisabledReason.DEVICE_NOT_REGISTERED
            await session.commit()

        if sms_message is not None and sms_log is not None:
            try:
                sms_result = await container.sms_sender.send(sms_message)
                status, mid, code, message = (
                    sms_result.status,
                    sms_result.provider_message_id,
                    sms_result.error_code,
                    sms_result.error_message,
                )
            except Exception as exc:  # noqa: BLE001
                status, mid, code, message = "FAILED", None, "SENDER_ERROR", str(exc)[:200]
            _apply_result(sms_log, status, mid, code, message, datetime.now(UTC))
            await session.commit()


def _apply_result(
    log: NotificationLog,
    status: str,
    provider_message_id: str | None,
    error_code: str | None,
    error_message: str | None,
    now: datetime,
) -> None:
    log.status = NotificationStatus(status)
    log.provider_message_id = provider_message_id
    log.error_code = error_code
    log.error_message = (error_message or "")[:1000] or None
    if status in ("SENT", "DELIVERED"):
        log.sent_at = now


def _variables(
    order: RepairOrder, vehicle: Vehicle, template: NotificationTemplate, settings: Any
) -> dict[str, str]:
    """Variables des gabarits (SPECS §11.2) : jamais de plaque, jamais de montant."""
    variables = {
        "vehicle": f"{vehicle.make} {vehicle.model}",
        "reference": order.reference,
        "status_label": label("status", order.current_status.value),
    }
    if (
        template == NotificationTemplate.RELEASE_WINDOW_CHANGED
        and order.release_min
        and order.release_max
    ):
        low, high = (
            format_local_date(order.release_min, settings),
            format_local_date(order.release_max, settings),
        )
        variables["window"] = (
            f"le {low}" if order.release_min == order.release_max else f"du {low} au {high}"
        )
    else:
        variables["window"] = ""
    return variables


async def list_log(
    session: AsyncSession,
    *,
    repair_order_id: uuid.UUID | None,
    customer_id: uuid.UUID | None,
    statuses: Sequence[str],
    channel: str | None,
    page: PageParams,
) -> tuple[list[NotificationLog], int]:
    base = select(NotificationLog)
    if repair_order_id is not None:
        base = base.where(NotificationLog.repair_order_id == repair_order_id)
    if customer_id is not None:
        base = base.where(NotificationLog.customer_id == customer_id)
    if statuses:
        base = base.where(NotificationLog.status.in_(list(statuses)))
    if channel:
        base = base.where(NotificationLog.channel == channel)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(NotificationLog.created_at.desc())
            .offset(page.offset)
            .limit(page.page_size)
        )
    ).scalars()
    return list(rows), int(total or 0)


async def check_receipts(container: Container, *, since_hours: int = 24) -> int:
    """Interroge les reçus Expo des envois ``SENT`` récents (CLI ``check-push-receipts``)."""
    since = datetime.now(UTC) - timedelta(hours=since_hours)
    async with container.session_factory() as session:
        logs = (
            (
                await session.execute(
                    select(NotificationLog).where(
                        NotificationLog.channel == NotificationChannel.PUSH,
                        NotificationLog.status == NotificationStatus.SENT,
                        NotificationLog.provider_message_id.is_not(None),
                        NotificationLog.created_at >= since,
                    )
                )
            )
            .scalars()
            .all()
        )
        by_ticket = {log.provider_message_id: log for log in logs if log.provider_message_id}
        receipts = await container.push_sender.check_receipts(list(by_ticket))
        now = datetime.now(UTC)
        updated = 0
        for ticket_id, result in receipts.items():
            log = by_ticket.get(ticket_id)
            if log is None:
                continue
            _apply_result(
                log, result.status, ticket_id, result.error_code, result.error_message, now
            )
            updated += 1
            if result.status == "UNREGISTERED" and log.device_id is not None:
                device = await session.get(CustomerDevice, log.device_id)
                if device is not None:
                    device.push_token = None
                    device.push_disabled_reason = PushDisabledReason.DEVICE_NOT_REGISTERED
        await session.commit()
        return updated
