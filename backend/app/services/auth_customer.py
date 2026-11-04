"""Authentification client : plaque + téléphone + OTP, appareils, rafraîchissement,
déconnexion, réinitialisation d'accès (SPECS §7.3, §7.4, §7.6, §8.2, §8.4)."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import BackgroundTasks
from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.auth import DeviceIn, DeviceUpdateIn
from app.core.config import Settings
from app.core.container import Container
from app.core.errors import AppError, not_found
from app.core.security import TokenCodec, get_password_hasher
from app.db.models import (
    Customer,
    CustomerDevice,
    CustomerLoginAttempt,
    NotificationLog,
    OtpAttempt,
    OtpChallenge,
    Vehicle,
)
from app.domain.crypto import generate_otp_code, hash_otp
from app.domain.crypto import verify_otp as verify_otp_hash
from app.domain.enums import (
    CustomerLoginOutcome,
    NotificationChannel,
    NotificationStatus,
    NotificationTemplate,
    OtpKind,
    OtpOutcome,
    RevocationReason,
    Role,
    SubjectType,
)
from app.domain.normalization import mask_phone, normalize_phone, normalize_plate
from app.i18n import render
from app.ports.sms_sender import SmsMessage
from app.services.rate_limit import RateLimited, WindowRule, enforce
from app.services.tokens import (
    InvalidRefreshToken,
    issue_refresh,
    revoke_all_for_customer,
    revoke_devices,
    revoke_token,
    rotate_refresh,
)

logger = logging.getLogger(__name__)

FIFTEEN_MINUTES = 15 * 60
ONE_DAY = 24 * 60 * 60
GENERIC_CODE_ERROR = AppError("INVALID_OR_EXPIRED_CODE", "invalid or expired code")
# Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP de
# SPECS §7.3/§8.2 (aucune passerelle SMS retenue pour le démarrage), décision du propriétaire.
GENERIC_LOGIN_ERROR = AppError("INVALID_CREDENTIALS", "invalid plate, phone or password")


@dataclass(frozen=True)
class CustomerSession:
    access_token: str
    expires_in: int
    refresh_token: str
    customer: Customer
    device: CustomerDevice


@dataclass(frozen=True)
class _Identity:
    phone_normalized: str
    phone_hash: str
    plate_hash: str


def _identity(container: Container, plate_raw: str, phone_raw: str) -> _Identity:
    plate_normalized = normalize_plate(plate_raw)
    phone_normalized = normalize_phone(phone_raw)
    return _Identity(
        phone_normalized=phone_normalized,
        phone_hash=container.pii.phone_hash(phone_normalized),
        plate_hash=container.pii.plate_hash(plate_normalized),
    )


def _attempt(
    kind: OtpKind,
    identity: _Identity,
    ip: str,
    outcome: OtpOutcome,
    challenge_id: uuid.UUID | None = None,
) -> OtpAttempt:
    return OtpAttempt(
        kind=kind,
        phone_hash=identity.phone_hash,
        ip=ip,
        challenge_id=challenge_id,
        outcome=outcome,
    )


def _send_rules(container: Container, identity: _Identity, ip: str) -> list[WindowRule]:
    s = container.settings
    by_phone = and_(OtpAttempt.kind == OtpKind.SEND, OtpAttempt.phone_hash == identity.phone_hash)
    by_ip = and_(OtpAttempt.kind == OtpKind.SEND, OtpAttempt.ip == ip)
    return [
        WindowRule(
            "otp_send_per_phone_15m",
            s.otp_send_limit_per_phone_15m,
            FIFTEEN_MINUTES,
            by_phone,
            OtpAttempt.occurred_at,
        ),
        WindowRule(
            "otp_send_per_phone_24h",
            s.otp_send_limit_per_phone_24h,
            ONE_DAY,
            by_phone,
            OtpAttempt.occurred_at,
        ),
        WindowRule(
            "otp_send_per_ip_15m",
            s.otp_send_limit_per_ip_15m,
            FIFTEEN_MINUTES,
            by_ip,
            OtpAttempt.occurred_at,
        ),
        WindowRule(
            "otp_send_per_ip_24h",
            s.otp_send_limit_per_ip_24h,
            ONE_DAY,
            by_ip,
            OtpAttempt.occurred_at,
        ),
    ]


def _verify_rules(container: Container, identity: _Identity, ip: str) -> list[WindowRule]:
    s = container.settings
    by_phone = and_(OtpAttempt.kind == OtpKind.VERIFY, OtpAttempt.phone_hash == identity.phone_hash)
    by_ip = and_(OtpAttempt.kind == OtpKind.VERIFY, OtpAttempt.ip == ip)
    return [
        WindowRule(
            "otp_verify_per_phone_15m",
            s.otp_verify_limit_per_phone_15m,
            FIFTEEN_MINUTES,
            by_phone,
            OtpAttempt.occurred_at,
        ),
        WindowRule(
            "otp_verify_per_ip_15m",
            s.otp_verify_limit_per_ip_15m,
            FIFTEEN_MINUTES,
            by_ip,
            OtpAttempt.occurred_at,
        ),
    ]


def _password_login_rules(container: Container, identity: _Identity, ip: str) -> list[WindowRule]:
    s = container.settings
    by_phone = CustomerLoginAttempt.phone_hash == identity.phone_hash
    by_ip = CustomerLoginAttempt.ip == ip
    return [
        WindowRule(
            "customer_login_per_phone_15m",
            s.customer_login_limit_per_phone_15m,
            FIFTEEN_MINUTES,
            by_phone,
            CustomerLoginAttempt.occurred_at,
        ),
        WindowRule(
            "customer_login_per_ip_15m",
            s.customer_login_limit_per_ip_15m,
            FIFTEEN_MINUTES,
            by_ip,
            CustomerLoginAttempt.occurred_at,
        ),
    ]


async def _latest_challenge(session: AsyncSession, identity: _Identity) -> OtpChallenge | None:
    challenge: OtpChallenge | None = await session.scalar(
        select(OtpChallenge)
        .where(
            OtpChallenge.phone_hash == identity.phone_hash,
            OtpChallenge.plate_hash == identity.plate_hash,
            OtpChallenge.superseded_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .limit(1)
    )
    return challenge


async def _find_match(
    session: AsyncSession, identity: _Identity
) -> tuple[Vehicle, Customer] | None:
    row = (
        await session.execute(
            select(Vehicle, Customer)
            .join(Customer, Customer.id == Vehicle.customer_id)
            .where(
                Vehicle.plate_hash == identity.plate_hash,
                Customer.phone_hash == identity.phone_hash,
            )
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    vehicle, customer = row
    return vehicle, customer


async def deliver_sms(container: Container, message: SmsMessage) -> None:
    """Tâche post-commit : envoi puis mise à jour du journal (SPECS §11.3)."""
    result = await container.sms_sender.send(message)
    async with container.session_factory() as session:
        log = await session.get(NotificationLog, message.notification_log_id)
        if log is not None:
            log.status = NotificationStatus(result.status)
            log.provider_message_id = result.provider_message_id
            log.error_code = result.error_code
            log.error_message = (result.error_message or "")[:1000] or None
            if result.status == "SENT":
                log.sent_at = datetime.now(UTC)
            await session.commit()


async def request_otp(
    session: AsyncSession,
    *,
    plate_raw: str,
    phone_raw: str,
    ip: str,
    container: Container,
    background: BackgroundTasks | None,
    now: datetime,
) -> None:
    """SPECS §8.2, étape 1. Réponse et chemin identiques que le couple existe ou non."""
    identity = _identity(container, plate_raw, phone_raw)
    settings = container.settings

    try:
        await enforce(session, _send_rules(container, identity, ip), now)
    except RateLimited as exc:
        session.add(_attempt(OtpKind.SEND, identity, ip, OtpOutcome.RATE_LIMITED))
        await session.commit()
        raise exc.to_app_error() from exc

    latest = await _latest_challenge(session, identity)
    if (
        latest is not None
        and latest.consumed_at is None
        and latest.locked_at is None
        and latest.expires_at > now
        and now - latest.created_at < timedelta(seconds=settings.otp_resend_cooldown_seconds)
    ):
        session.add(_attempt(OtpKind.SEND, identity, ip, OtpOutcome.COOLDOWN, latest.id))
        await session.commit()
        return

    match = await _find_match(session, identity)
    code = generate_otp_code(settings.otp_length)
    challenge_id = uuid.uuid4()
    ttl = timedelta(seconds=settings.otp_ttl_seconds)
    challenge = OtpChallenge(
        id=challenge_id,
        phone_hash=identity.phone_hash,
        plate_hash=identity.plate_hash,
        customer_id=match[1].id if match else None,
        vehicle_id=match[0].id if match else None,
        code_hash=hash_otp(container.otp_pepper, challenge_id, code),
        expires_at=now + ttl,
        max_attempts=settings.otp_max_verify_attempts,
        request_ip=ip,
    )
    await session.execute(
        update(OtpChallenge)
        .where(
            OtpChallenge.phone_hash == identity.phone_hash,
            OtpChallenge.plate_hash == identity.plate_hash,
            OtpChallenge.superseded_at.is_(None),
        )
        .values(superseded_at=now)
    )
    session.add(challenge)
    await session.flush()

    if match is not None:
        _vehicle, customer = match
        log = NotificationLog(
            channel=NotificationChannel.SMS,
            provider=container.sms_sender.provider_name,
            template_key=NotificationTemplate.OTP_CODE.value,
            customer_id=customer.id,
            recipient_masked=mask_phone(identity.phone_normalized),
            payload={},
            status=NotificationStatus.PENDING,
        )
        session.add(log)
        await session.flush()
        variables = {"code": code, "ttl_minutes": str(max(settings.otp_ttl_seconds // 60, 1))}
        rendered = render(
            NotificationTemplate.OTP_CODE.value, customer.preferred_language, **variables
        )
        message = SmsMessage(
            to_e164=identity.phone_normalized,
            template_key=NotificationTemplate.OTP_CODE.value,
            body=rendered.body,
            variables=variables,
            notification_log_id=log.id,
        )
        if background is not None:
            background.add_task(deliver_sms, container, message)
        else:
            await deliver_sms(container, message)

    session.add(_attempt(OtpKind.SEND, identity, ip, OtpOutcome.ISSUED, challenge_id))
    await session.commit()


async def verify_otp(
    session: AsyncSession,
    *,
    plate_raw: str,
    phone_raw: str,
    code: str,
    device: DeviceIn,
    ip: str,
    user_agent: str | None,
    container: Container,
    codec: TokenCodec,
    now: datetime,
) -> CustomerSession:
    """SPECS §8.2, étape 2. Tous les échecs renvoient ``INVALID_OR_EXPIRED_CODE``."""
    identity = _identity(container, plate_raw, phone_raw)
    settings = container.settings

    try:
        await enforce(session, _verify_rules(container, identity, ip), now)
    except RateLimited as exc:
        session.add(_attempt(OtpKind.VERIFY, identity, ip, OtpOutcome.RATE_LIMITED))
        await session.commit()
        raise exc.to_app_error() from exc

    challenge = await _latest_challenge(session, identity)
    outcome = OtpOutcome.SUCCESS
    if challenge is None:
        outcome = OtpOutcome.NO_CHALLENGE
        # Même coût cryptographique que la comparaison réelle.
        hash_otp(container.otp_pepper, uuid.uuid4(), code)
    elif challenge.consumed_at is not None or challenge.locked_at is not None:
        outcome = OtpOutcome.LOCKED
    elif challenge.expires_at <= now:
        outcome = OtpOutcome.EXPIRED
    else:
        matches = verify_otp_hash(container.otp_pepper, challenge.id, code, challenge.code_hash)
        if not matches or challenge.is_phantom:
            outcome = OtpOutcome.WRONG_CODE
            challenge.verify_attempts += 1
            if challenge.verify_attempts >= challenge.max_attempts:
                challenge.locked_at = now

    if outcome != OtpOutcome.SUCCESS:
        session.add(
            _attempt(OtpKind.VERIFY, identity, ip, outcome, challenge.id if challenge else None)
        )
        await session.commit()
        raise GENERIC_CODE_ERROR

    assert challenge is not None and challenge.customer_id is not None
    challenge.consumed_at = now
    customer = await session.get(Customer, challenge.customer_id)
    if customer is None:
        raise GENERIC_CODE_ERROR

    device_row = CustomerDevice(
        customer_id=customer.id,
        platform=device.platform,
        device_name=device.device_name,
        last_seen_at=now,
    )
    session.add(device_row)
    await session.flush()
    if device.push_token:
        await _assign_push_token(session, device_row, device.push_token, now)

    issued = await issue_refresh(
        session,
        subject_type=SubjectType.CUSTOMER,
        family_id=device_row.id,
        ttl=timedelta(days=settings.refresh_token_ttl_customer_days),
        now=now,
        customer_id=customer.id,
        device_id=device_row.id,
        ip=ip,
        user_agent=user_agent,
    )
    session.add(_attempt(OtpKind.VERIFY, identity, ip, OtpOutcome.SUCCESS, challenge.id))
    await session.commit()

    access_token, expires_in = _issue_access(codec, settings, customer, device_row)
    return CustomerSession(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=issued.token,
        customer=customer,
        device=device_row,
    )


def _issue_access(
    codec: TokenCodec, settings: Settings, customer: Customer, device: CustomerDevice
) -> tuple[str, int]:
    return codec.issue(
        subject=customer.id,
        typ="customer",
        role=Role.CLIENT,
        ttl_seconds=settings.access_token_ttl_customer_seconds,
        device_id=device.id,
    )


async def login_with_password(
    session: AsyncSession,
    *,
    plate_raw: str,
    phone_raw: str,
    password: str,
    device: DeviceIn,
    ip: str,
    user_agent: str | None,
    container: Container,
    codec: TokenCodec,
    now: datetime,
) -> CustomerSession:
    """Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP
    de SPECS §7.3/§8.2 (aucune passerelle SMS retenue pour le démarrage), décision du
    propriétaire du projet. Tous les échecs renvoient ``INVALID_CREDENTIALS`` (identité
    plaque + téléphone inconnue, ou mot de passe incorrect, ou aucun mot de passe attribué)."""
    identity = _identity(container, plate_raw, phone_raw)
    settings = container.settings
    hasher = get_password_hasher(settings)

    try:
        await enforce(session, _password_login_rules(container, identity, ip), now)
    except RateLimited as exc:
        session.add(
            CustomerLoginAttempt(
                phone_hash=identity.phone_hash, ip=ip, outcome=CustomerLoginOutcome.RATE_LIMITED
            )
        )
        await session.commit()
        raise exc.to_app_error() from exc

    match = await _find_match(session, identity)
    customer = match[1] if match is not None else None
    # Hash vérifié même si le client/mot de passe n'existe pas (hash factice) : temps constant.
    password_hash = customer.password_hash if customer is not None else None
    if not hasher.verify(password_hash, password) or customer is None:
        session.add(
            CustomerLoginAttempt(
                phone_hash=identity.phone_hash, ip=ip, outcome=CustomerLoginOutcome.BAD_CREDENTIALS
            )
        )
        await session.commit()
        raise GENERIC_LOGIN_ERROR

    assert password_hash is not None  # garanti par `hasher.verify(...)` ci-dessus
    if hasher.needs_rehash(password_hash):
        customer.password_hash = hasher.hash(password)

    device_row = CustomerDevice(
        customer_id=customer.id,
        platform=device.platform,
        device_name=device.device_name,
        last_seen_at=now,
    )
    session.add(device_row)
    await session.flush()
    if device.push_token:
        await _assign_push_token(session, device_row, device.push_token, now)

    issued = await issue_refresh(
        session,
        subject_type=SubjectType.CUSTOMER,
        family_id=device_row.id,
        ttl=timedelta(days=settings.refresh_token_ttl_customer_days),
        now=now,
        customer_id=customer.id,
        device_id=device_row.id,
        ip=ip,
        user_agent=user_agent,
    )
    session.add(
        CustomerLoginAttempt(
            phone_hash=identity.phone_hash, ip=ip, outcome=CustomerLoginOutcome.SUCCESS
        )
    )
    await session.commit()

    access_token, expires_in = _issue_access(codec, settings, customer, device_row)
    return CustomerSession(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=issued.token,
        customer=customer,
        device=device_row,
    )


async def _assign_push_token(
    session: AsyncSession, device: CustomerDevice, push_token: str, now: datetime
) -> None:
    """Un jeton push n'appartient qu'à un appareil actif : l'ancien porteur le perd."""
    await session.execute(
        update(CustomerDevice)
        .where(
            CustomerDevice.push_token == push_token,
            CustomerDevice.id != device.id,
            CustomerDevice.revoked_at.is_(None),
        )
        .values(push_token=None, push_token_updated_at=now)
    )
    device.push_token = push_token
    device.push_token_updated_at = now
    device.push_disabled_reason = None
    await session.flush()


async def refresh(
    session: AsyncSession,
    *,
    plain_token: str,
    ip: str,
    user_agent: str | None,
    container: Container,
    codec: TokenCodec,
    now: datetime,
) -> CustomerSession:
    settings = container.settings
    try:
        issued, _old = await rotate_refresh(
            session,
            plain_token=plain_token,
            subject_type=SubjectType.CUSTOMER,
            ttl=timedelta(days=settings.refresh_token_ttl_customer_days),
            now=now,
            ip=ip,
            user_agent=user_agent,
        )
    except InvalidRefreshToken as exc:
        raise AppError("INVALID_REFRESH_TOKEN", str(exc)) from exc
    assert issued.row.customer_id is not None and issued.row.device_id is not None
    customer = await session.get(Customer, issued.row.customer_id)
    device = await session.get(CustomerDevice, issued.row.device_id)
    if customer is None or device is None or device.revoked_at is not None:
        raise AppError("INVALID_REFRESH_TOKEN", "device revoked")
    device.last_seen_at = now
    await session.commit()
    access_token, expires_in = _issue_access(codec, settings, customer, device)
    return CustomerSession(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=issued.token,
        customer=customer,
        device=device,
    )


async def logout(session: AsyncSession, *, plain_token: str, now: datetime) -> None:
    """Idempotent : révoque le jeton et l'appareil, efface le jeton push."""
    row = await revoke_token(session, plain_token, RevocationReason.LOGOUT, now)
    if row is not None and row.device_id is not None:
        await revoke_devices(
            session, device_ids=[row.device_id], reason=RevocationReason.LOGOUT, now=now
        )
    await session.commit()


async def update_device(
    session: AsyncSession, *, device: CustomerDevice, data: DeviceUpdateIn, now: datetime
) -> None:
    if "push_token" in data.model_fields_set:
        if data.push_token:
            await _assign_push_token(session, device, data.push_token, now)
        else:
            device.push_token = None
            device.push_token_updated_at = now
    if data.device_name is not None:
        device.device_name = data.device_name
    await session.commit()


async def revoke_access(session: AsyncSession, *, customer_id: uuid.UUID, now: datetime) -> None:
    """Réinitialisation par le super admin : tous les appareils, toutes les sessions,
    tous les challenges en cours (SPECS §7.6, P22)."""
    customer = await session.get(Customer, customer_id)
    if customer is None:
        raise not_found("customer")
    await revoke_all_for_customer(session, customer_id, RevocationReason.ADMIN_RESET, now)
    await revoke_devices(
        session, customer_id=customer_id, reason=RevocationReason.ADMIN_RESET, now=now
    )
    await session.execute(
        update(OtpChallenge)
        .where(
            OtpChallenge.customer_id == customer_id,
            OtpChallenge.consumed_at.is_(None),
            OtpChallenge.locked_at.is_(None),
        )
        .values(locked_at=now)
    )
    await session.commit()
    logger.info("customer.access_revoked", extra={"customer_id": str(customer_id)})
