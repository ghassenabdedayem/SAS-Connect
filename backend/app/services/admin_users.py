"""Gestion des comptes staff par le super admin (SPECS §7.6, P21)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.auth import USERNAME_RE, UserView
from app.api.schemas.common import AuthorRef, PageParams
from app.api.schemas.orders import StaffUserCreateIn
from app.core.config import Settings
from app.core.errors import AppError, not_found
from app.core.security import get_password_hasher
from app.db.models import AppUser
from app.domain.enums import RevocationReason, Role, UserStatus
from app.services.tokens import revoke_all_for_user


async def to_user_view(session: AsyncSession, user: AppUser) -> UserView:
    validator: AppUser | None = None
    if user.validated_by_user_id is not None:
        validator = await session.get(AppUser, user.validated_by_user_id)
    return UserView(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
        validated_at=user.validated_at,
        validated_by=AuthorRef(id=validator.id, full_name=validator.full_name)
        if validator
        else None,
        deactivated_at=user.deactivated_at,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


async def list_users(
    session: AsyncSession, *, statuses: Sequence[UserStatus], page: PageParams
) -> tuple[list[AppUser], int]:
    base = select(AppUser)
    if statuses:
        base = base.where(AppUser.status.in_(list(statuses)))
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(AppUser.created_at.desc()).offset(page.offset).limit(page.page_size)
        )
    ).scalars()
    return list(rows), int(total or 0)


async def create_agent(
    session: AsyncSession,
    *,
    data: StaffUserCreateIn,
    actor: AppUser,
    settings: Settings,
    now: datetime,
) -> AppUser:
    """Compte ``AGENT`` créé ``ACTIF`` par un super admin, validé par lui (Q-10)."""
    username = data.username.strip().lower()
    if not USERNAME_RE.match(username):
        raise AppError(
            "VALIDATION_ERROR",
            "invalid username",
            details={
                "errors": [
                    {"field": "username", "reason": "must match ^[a-z0-9][a-z0-9._-]{2,31}$"}
                ]
            },
        )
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
    if await session.scalar(select(AppUser.id).where(AppUser.username == username)) is not None:
        raise AppError("USERNAME_TAKEN", "username already exists")
    user = AppUser(
        username=username,
        full_name=data.full_name.strip(),
        password_hash=get_password_hasher(settings).hash(data.password),
        role=Role.AGENT,
        status=UserStatus.ACTIF,
        validated_by_user_id=actor.id,
        validated_at=now,
    )
    session.add(user)
    await session.commit()
    return user


async def count_pending(session: AsyncSession) -> int:
    total = await session.scalar(
        select(func.count()).where(AppUser.status == UserStatus.EN_ATTENTE_VALIDATION)
    )
    return int(total or 0)


async def _load_target(session: AsyncSession, target_id: uuid.UUID, actor: AppUser) -> AppUser:
    target = await session.get(AppUser, target_id)
    if target is None:
        raise not_found("user")
    if target.id == actor.id:
        raise AppError("CANNOT_DEACTIVATE_SELF", "a super admin cannot change their own status")
    if target.role == Role.SUPER_ADMIN:
        raise AppError("FORBIDDEN", "super admin accounts are managed by CLI in v1")
    return target


async def validate_user(
    session: AsyncSession, *, target_id: uuid.UUID, actor: AppUser, now: datetime
) -> AppUser:
    target = await _load_target(session, target_id, actor)
    if target.status != UserStatus.EN_ATTENTE_VALIDATION:
        raise AppError(
            "INVALID_USER_STATUS",
            "only pending accounts can be validated",
            details={"status": target.status.value},
        )
    target.status = UserStatus.ACTIF
    target.validated_by_user_id = actor.id
    target.validated_at = now
    await session.commit()
    return target


async def deactivate_user(
    session: AsyncSession, *, target_id: uuid.UUID, actor: AppUser, now: datetime
) -> AppUser:
    target = await _load_target(session, target_id, actor)
    if target.status == UserStatus.DESACTIVE:
        raise AppError(
            "INVALID_USER_STATUS",
            "account is already deactivated",
            details={"status": target.status.value},
        )
    target.status = UserStatus.DESACTIVE
    target.deactivated_by_user_id = actor.id
    target.deactivated_at = now
    await revoke_all_for_user(session, target.id, RevocationReason.USER_DEACTIVATED, now)
    await session.commit()
    return target


async def reactivate_user(
    session: AsyncSession, *, target_id: uuid.UUID, actor: AppUser, now: datetime
) -> AppUser:
    target = await _load_target(session, target_id, actor)
    if target.status != UserStatus.DESACTIVE:
        raise AppError(
            "INVALID_USER_STATUS",
            "only deactivated accounts can be reactivated",
            details={"status": target.status.value},
        )
    target.status = UserStatus.ACTIF
    target.deactivated_by_user_id = None
    target.deactivated_at = None
    if target.validated_at is None:
        target.validated_by_user_id = actor.id
        target.validated_at = now
    await session.commit()
    return target
