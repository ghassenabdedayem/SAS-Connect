"""Refresh tokens : émission, rotation avec détection de réutilisation, révocation
(SPECS §8.1, D-14). Partagé par les parcours staff et client."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, Result, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CustomerDevice, RefreshToken
from app.domain.crypto import generate_refresh_token, hash_refresh_token
from app.domain.enums import RevocationReason, SubjectType


class InvalidRefreshToken(Exception):
    """Jeton inconnu, expiré, révoqué, du mauvais type, ou réutilisé après rotation."""


def _rowcount(result: Result[Any]) -> int:
    return int(cast(CursorResult[Any], result).rowcount or 0)


@dataclass(frozen=True)
class IssuedRefresh:
    token: str
    row: RefreshToken


async def issue_refresh(
    session: AsyncSession,
    *,
    subject_type: SubjectType,
    family_id: uuid.UUID,
    ttl: timedelta,
    now: datetime,
    user_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    device_id: uuid.UUID | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> IssuedRefresh:
    token = generate_refresh_token()
    row = RefreshToken(
        subject_type=subject_type,
        user_id=user_id,
        customer_id=customer_id,
        device_id=device_id,
        family_id=family_id,
        token_hash=hash_refresh_token(token),
        expires_at=now + ttl,
        created_ip=ip,
        user_agent=(user_agent or "")[:255] or None,
    )
    session.add(row)
    await session.flush()
    return IssuedRefresh(token=token, row=row)


async def find_by_token(session: AsyncSession, plain_token: str) -> RefreshToken | None:
    return (
        await session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(plain_token))
        )
    ).scalar_one_or_none()


async def rotate_refresh(
    session: AsyncSession,
    *,
    plain_token: str,
    subject_type: SubjectType,
    ttl: timedelta,
    now: datetime,
    ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[IssuedRefresh, RefreshToken]:
    """Remplace le jeton présenté par un nouveau. Un jeton déjà tourné ou révoqué qui est
    représenté trahit un vol : toute la famille (et l'appareil client) est révoquée."""
    row = await find_by_token(session, plain_token)
    if row is None or row.subject_type != subject_type:
        raise InvalidRefreshToken("unknown token")
    if row.revoked_at is not None or row.replaced_by_id is not None:
        await revoke_family(session, row.family_id, RevocationReason.TOKEN_REUSE, now)
        if row.device_id is not None:
            await revoke_devices(
                session, device_ids=[row.device_id], reason=RevocationReason.TOKEN_REUSE, now=now
            )
        await session.commit()
        raise InvalidRefreshToken("token reuse detected")
    if row.expires_at <= now:
        raise InvalidRefreshToken("token expired")
    if row.device_id is not None:
        device = await session.get(CustomerDevice, row.device_id)
        if device is None or device.revoked_at is not None:
            raise InvalidRefreshToken("device revoked")

    issued = await issue_refresh(
        session,
        subject_type=subject_type,
        family_id=row.family_id,
        ttl=ttl,
        now=now,
        user_id=row.user_id,
        customer_id=row.customer_id,
        device_id=row.device_id,
        ip=ip,
        user_agent=user_agent,
    )
    row.replaced_by_id = issued.row.id
    row.revoked_at = now
    row.revoked_reason = RevocationReason.ROTATION
    row.last_used_at = now
    await session.flush()
    return issued, row


async def revoke_token(
    session: AsyncSession, plain_token: str, reason: RevocationReason, now: datetime
) -> RefreshToken | None:
    row = await find_by_token(session, plain_token)
    if row is not None and row.revoked_at is None:
        row.revoked_at = now
        row.revoked_reason = reason
        await session.flush()
    return row


async def revoke_family(
    session: AsyncSession, family_id: uuid.UUID, reason: RevocationReason, now: datetime
) -> int:
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )
    return _rowcount(result)


async def revoke_all_for_user(
    session: AsyncSession, user_id: uuid.UUID, reason: RevocationReason, now: datetime
) -> int:
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )
    return _rowcount(result)


async def revoke_all_for_customer(
    session: AsyncSession, customer_id: uuid.UUID, reason: RevocationReason, now: datetime
) -> int:
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.customer_id == customer_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )
    return _rowcount(result)


async def revoke_devices(
    session: AsyncSession,
    *,
    device_ids: list[uuid.UUID] | None = None,
    customer_id: uuid.UUID | None = None,
    reason: RevocationReason,
    now: datetime,
) -> int:
    statement = update(CustomerDevice).where(CustomerDevice.revoked_at.is_(None))
    if device_ids is not None:
        statement = statement.where(CustomerDevice.id.in_(device_ids))
    if customer_id is not None:
        statement = statement.where(CustomerDevice.customer_id == customer_id)
    result = await session.execute(
        statement.values(revoked_at=now, revoked_reason=reason, push_token=None)
    )
    return _rowcount(result)
