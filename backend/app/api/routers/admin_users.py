"""``/admin/users`` — gestion des comptes staff, réservé au super admin (SPECS §7.6)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import ContainerDep, SessionDep, SuperAdminDep
from app.api.schemas.auth import UserView
from app.api.schemas.common import Page, PageParams
from app.api.schemas.orders import StaffUserCreateIn
from app.domain.enums import UserStatus
from app.services import admin_users

router = APIRouter(prefix="/admin/users", tags=["admin"])


@router.get("", response_model=Page[UserView])
async def list_users(
    session: SessionDep,
    _: SuperAdminDep,
    page: Annotated[PageParams, Depends()],
    status: Annotated[list[UserStatus] | None, Query()] = None,
) -> Page[UserView]:
    rows, total = await admin_users.list_users(session, statuses=status or [], page=page)
    items = [await admin_users.to_user_view(session, row) for row in rows]
    return Page(items=items, total=total, page=page.page, page_size=page.page_size)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=UserView)
async def create_user(
    data: StaffUserCreateIn, session: SessionDep, container: ContainerDep, principal: SuperAdminDep
) -> UserView:
    """Création directe d'un agent actif (décision du 2026-09-09, Q-10)."""
    user = await admin_users.create_agent(
        session, data=data, actor=principal.user, settings=container.settings, now=datetime.now(UTC)
    )
    return await admin_users.to_user_view(session, user)


@router.post("/{user_id}/validate", response_model=UserView)
async def validate_user(
    user_id: uuid.UUID, session: SessionDep, principal: SuperAdminDep
) -> UserView:
    user = await admin_users.validate_user(
        session, target_id=user_id, actor=principal.user, now=datetime.now(UTC)
    )
    return await admin_users.to_user_view(session, user)


@router.post("/{user_id}/deactivate", response_model=UserView)
async def deactivate_user(
    user_id: uuid.UUID, session: SessionDep, principal: SuperAdminDep
) -> UserView:
    user = await admin_users.deactivate_user(
        session, target_id=user_id, actor=principal.user, now=datetime.now(UTC)
    )
    return await admin_users.to_user_view(session, user)


@router.post("/{user_id}/reactivate", response_model=UserView)
async def reactivate_user(
    user_id: uuid.UUID, session: SessionDep, principal: SuperAdminDep
) -> UserView:
    user = await admin_users.reactivate_user(
        session, target_id=user_id, actor=principal.user, now=datetime.now(UTC)
    )
    return await admin_users.to_user_view(session, user)
