"""Authentification agent / super admin : inscription, connexion, rafraîchissement,
déconnexion (SPECS §7.3, §8.3, §8.4)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.auth import StaffLoginIn, StaffRegisterIn
from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import TokenCodec, get_password_hasher
from app.db.models import AppUser, StaffLoginAttempt
from app.domain.enums import RevocationReason, Role, StaffLoginOutcome, SubjectType, UserStatus
from app.services.rate_limit import RateLimited, WindowRule, enforce
from app.services.tokens import (
    InvalidRefreshToken,
    issue_refresh,
    revoke_family,
    revoke_token,
    rotate_refresh,
)

FIFTEEN_MINUTES = 15 * 60
ONE_DAY = 24 * 60 * 60
_FAILURE_OUTCOMES = (
    StaffLoginOutcome.BAD_CREDENTIALS,
    StaffLoginOutcome.NOT_ACTIVE,
    StaffLoginOutcome.RATE_LIMITED,
)


@dataclass(frozen=True)
class StaffSession:
    access_token: str
    expires_in: int
    user: AppUser
    refresh_token: str
    refresh_expires_at: datetime


def _record(session: AsyncSession, username: str, ip: str, outcome: StaffLoginOutcome) -> None:
    session.add(StaffLoginAttempt(username=username[:32], ip=ip, outcome=outcome))


def _login_rules(settings: Settings, username: str, ip: str) -> list[WindowRule]:
    return [
        WindowRule(
            name="staff_login_per_user_15m",
            limit=settings.staff_login_limit_per_user_15m,
            window_seconds=FIFTEEN_MINUTES,
            where=and_(
                StaffLoginAttempt.username == username,
                StaffLoginAttempt.outcome.in_(_FAILURE_OUTCOMES),
            ),
            occurred_at=StaffLoginAttempt.occurred_at,
        ),
        WindowRule(
            name="staff_login_per_ip_15m",
            limit=settings.staff_login_limit_per_ip_15m,
            window_seconds=FIFTEEN_MINUTES,
            where=and_(
                StaffLoginAttempt.ip == ip, StaffLoginAttempt.outcome.in_(_FAILURE_OUTCOMES)
            ),
            occurred_at=StaffLoginAttempt.occurred_at,
        ),
    ]


def _issue_access(codec: TokenCodec, settings: Settings, user: AppUser) -> tuple[str, int]:
    return codec.issue(
        subject=user.id,
        typ="staff",
        role=user.role,
        ttl_seconds=settings.access_token_ttl_staff_seconds,
    )


async def register(
    session: AsyncSession, *, data: StaffRegisterIn, ip: str, settings: Settings, now: datetime
) -> AppUser:
    rule = WindowRule(
        name="staff_register_per_ip_24h",
        limit=settings.staff_register_limit_per_ip_24h,
        window_seconds=ONE_DAY,
        where=and_(
            StaffLoginAttempt.ip == ip, StaffLoginAttempt.outcome == StaffLoginOutcome.REGISTERED
        ),
        occurred_at=StaffLoginAttempt.occurred_at,
    )
    try:
        await enforce(session, [rule], now)
    except RateLimited as exc:
        raise exc.to_app_error() from exc

    if not settings.password_min_length <= len(data.password) <= settings.password_max_length:
        raise AppError(
            "VALIDATION_ERROR",
            "password length out of bounds",
            details={
                "errors": [
                    {
                        "field": "password",
                        "reason": f"between {settings.password_min_length} and "
                        f"{settings.password_max_length} characters",
                    }
                ]
            },
        )
    existing = await session.scalar(select(AppUser.id).where(AppUser.username == data.username))
    if existing is not None:
        raise AppError("USERNAME_TAKEN", "username already exists")

    user = AppUser(
        username=data.username,
        full_name=data.full_name,
        password_hash=get_password_hasher(settings).hash(data.password),
        role=Role.AGENT,
        status=UserStatus.EN_ATTENTE_VALIDATION,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("USERNAME_TAKEN", "username already exists") from exc
    _record(session, data.username, ip, StaffLoginOutcome.REGISTERED)
    await session.commit()
    return user


async def login(
    session: AsyncSession,
    *,
    data: StaffLoginIn,
    ip: str,
    user_agent: str | None,
    settings: Settings,
    codec: TokenCodec,
    now: datetime,
) -> StaffSession:
    try:
        await enforce(session, _login_rules(settings, data.username, ip), now)
    except RateLimited as exc:
        _record(session, data.username, ip, StaffLoginOutcome.RATE_LIMITED)
        await session.commit()
        raise exc.to_app_error() from exc

    user = await session.scalar(select(AppUser).where(AppUser.username == data.username))
    hasher = get_password_hasher(settings)
    # Le hash est vérifié même si le compte n'existe pas (hash factice) : temps constant.
    if not hasher.verify(user.password_hash if user else None, data.password) or user is None:
        _record(session, data.username, ip, StaffLoginOutcome.BAD_CREDENTIALS)
        await session.commit()
        raise AppError("INVALID_CREDENTIALS", "invalid username or password")

    if user.status != UserStatus.ACTIF:
        _record(session, data.username, ip, StaffLoginOutcome.NOT_ACTIVE)
        await session.commit()
        raise AppError(
            "ACCOUNT_NOT_ACTIVE",
            "account is not active",
            status=403,
            details={"status": user.status.value},
        )

    if hasher.needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(data.password)
    user.last_login_at = now
    issued = await issue_refresh(
        session,
        subject_type=SubjectType.STAFF,
        family_id=uuid.uuid4(),
        ttl=timedelta(days=settings.refresh_token_ttl_staff_days),
        now=now,
        user_id=user.id,
        ip=ip,
        user_agent=user_agent,
    )
    _record(session, data.username, ip, StaffLoginOutcome.SUCCESS)
    await session.commit()
    access_token, expires_in = _issue_access(codec, settings, user)
    return StaffSession(
        access_token=access_token,
        expires_in=expires_in,
        user=user,
        refresh_token=issued.token,
        refresh_expires_at=issued.row.expires_at,
    )


async def refresh(
    session: AsyncSession,
    *,
    plain_token: str,
    ip: str,
    user_agent: str | None,
    settings: Settings,
    codec: TokenCodec,
    now: datetime,
) -> StaffSession:
    try:
        issued, _old = await rotate_refresh(
            session,
            plain_token=plain_token,
            subject_type=SubjectType.STAFF,
            ttl=timedelta(days=settings.refresh_token_ttl_staff_days),
            now=now,
            ip=ip,
            user_agent=user_agent,
        )
    except InvalidRefreshToken as exc:
        raise AppError("INVALID_REFRESH_TOKEN", str(exc)) from exc

    user = await session.get(AppUser, issued.row.user_id) if issued.row.user_id else None
    if user is None or user.status != UserStatus.ACTIF:
        await revoke_family(session, issued.row.family_id, RevocationReason.USER_DEACTIVATED, now)
        await session.commit()
        raise AppError("INVALID_REFRESH_TOKEN", "account is not active")
    await session.commit()
    access_token, expires_in = _issue_access(codec, settings, user)
    return StaffSession(
        access_token=access_token,
        expires_in=expires_in,
        user=user,
        refresh_token=issued.token,
        refresh_expires_at=issued.row.expires_at,
    )


async def logout(session: AsyncSession, *, plain_token: str, now: datetime) -> None:
    await revoke_token(session, plain_token, RevocationReason.LOGOUT, now)
    await session.commit()
