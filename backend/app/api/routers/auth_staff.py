"""``/auth/staff`` — inscription, connexion, rafraîchissement (cookie ``HttpOnly``),
déconnexion, profil courant (SPECS §7.3, §8.3)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response, status

from app.api.deps import (
    ClientIpDep,
    ContainerDep,
    SessionDep,
    StaffDep,
    TokenCodecDep,
    UserAgentDep,
)
from app.api.schemas.auth import (
    StaffLoginIn,
    StaffRegisterIn,
    StaffRegisterOut,
    StaffTokenOut,
    UserView,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.services import admin_users, auth_staff

router = APIRouter(prefix="/auth/staff", tags=["auth-staff"])

COOKIE_NAME = "sas_refresh"
COOKIE_PATH = "/api/v1/auth/staff"
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "SAS-Connect"


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.refresh_token_ttl_staff_days * 24 * 60 * 60,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=settings.cookie_secure
    )


def _require_csrf_header(request: Request) -> None:
    if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise AppError("FORBIDDEN", f"missing {CSRF_HEADER} header")


async def _session_out(
    session: SessionDep, staff_session: auth_staff.StaffSession
) -> StaffTokenOut:
    return StaffTokenOut(
        access_token=staff_session.access_token,
        expires_in=staff_session.expires_in,
        user=await admin_users.to_user_view(session, staff_session.user),
    )


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=StaffRegisterOut)
async def register(
    data: StaffRegisterIn, session: SessionDep, container: ContainerDep, ip: ClientIpDep
) -> StaffRegisterOut:
    user = await auth_staff.register(
        session, data=data, ip=ip, settings=container.settings, now=datetime.now(UTC)
    )
    return StaffRegisterOut(id=user.id, username=user.username, status=user.status)


@router.post("/login", response_model=StaffTokenOut)
async def login(
    data: StaffLoginIn,
    response: Response,
    session: SessionDep,
    container: ContainerDep,
    codec: TokenCodecDep,
    ip: ClientIpDep,
    agent: UserAgentDep,
) -> StaffTokenOut:
    staff_session = await auth_staff.login(
        session,
        data=data,
        ip=ip,
        user_agent=agent,
        settings=container.settings,
        codec=codec,
        now=datetime.now(UTC),
    )
    _set_refresh_cookie(response, staff_session.refresh_token, container.settings)
    return await _session_out(session, staff_session)


@router.post("/refresh", response_model=StaffTokenOut)
async def refresh(
    request: Request,
    response: Response,
    session: SessionDep,
    container: ContainerDep,
    codec: TokenCodecDep,
    ip: ClientIpDep,
    agent: UserAgentDep,
) -> StaffTokenOut:
    _require_csrf_header(request)
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise AppError("INVALID_REFRESH_TOKEN", "missing refresh cookie")
    try:
        staff_session = await auth_staff.refresh(
            session,
            plain_token=token,
            ip=ip,
            user_agent=agent,
            settings=container.settings,
            codec=codec,
            now=datetime.now(UTC),
        )
    except AppError:
        _clear_refresh_cookie(response, container.settings)
        raise
    _set_refresh_cookie(response, staff_session.refresh_token, container.settings)
    return await _session_out(session, staff_session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, session: SessionDep, container: ContainerDep
) -> Response:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        await auth_staff.logout(session, plain_token=token, now=datetime.now(UTC))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response, container.settings)
    return response


@router.get("/me", response_model=UserView)
async def me(session: SessionDep, principal: StaffDep) -> UserView:
    return await admin_users.to_user_view(session, principal.user)
