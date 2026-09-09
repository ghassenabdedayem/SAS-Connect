"""Dépendances FastAPI : session, conteneur, IP client, principals authentifiés.

Contrôle d'autorisation **serveur, sur chaque route** (SPECS §3.2, §8.1) :
- staff : signature JWT + ``typ=staff`` + relecture de ``app_user.status`` en base ;
- client : signature JWT + ``typ=customer`` + relecture de ``customer_device.revoked_at``.
Une révocation est donc effective immédiatement (D-16).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Container
from app.core.errors import AppError
from app.core.security import AccessClaims, TokenCodec, TokenError, TokenType
from app.db.models import AppUser, Customer, CustomerDevice
from app.domain.enums import STAFF_ROLES, Role, UserStatus
from app.services import app_settings

LAST_SEEN_REFRESH = timedelta(hours=1)


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with get_container(request).session_factory() as session:
        yield session


def client_ip(request: Request) -> str:
    settings = get_container(request).settings
    if settings.trusted_proxy:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "0.0.0.0"


def user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


def get_token_codec(container: Annotated[Container, Depends(get_container)]) -> TokenCodec:
    return TokenCodec(container.jwt_key, container.settings.jwt_issuer)


SessionDep = Annotated[AsyncSession, Depends(get_session)]
ContainerDep = Annotated[Container, Depends(get_container)]
ClientIpDep = Annotated[str, Depends(client_ip)]
UserAgentDep = Annotated[str | None, Depends(user_agent)]
TokenCodecDep = Annotated[TokenCodec, Depends(get_token_codec)]


@dataclass(frozen=True)
class StaffPrincipal:
    user: AppUser
    claims: AccessClaims


@dataclass(frozen=True)
class CustomerPrincipal:
    customer: Customer
    device: CustomerDevice
    claims: AccessClaims


def _bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AppError("UNAUTHENTICATED", "missing bearer token")
    return token.strip()


def _decode(request: Request, codec: TokenCodec, expected: TokenType) -> AccessClaims:
    try:
        return codec.decode(_bearer_token(request), expected)
    except TokenError as exc:
        raise AppError("UNAUTHENTICATED", str(exc)) from exc


async def current_staff(
    request: Request, session: SessionDep, codec: TokenCodecDep
) -> StaffPrincipal:
    claims = _decode(request, codec, "staff")
    user = await session.get(AppUser, claims.subject)
    if user is None or user.role not in STAFF_ROLES:
        raise AppError("UNAUTHENTICATED", "unknown user")
    if user.status != UserStatus.ACTIF:
        raise AppError(
            "ACCOUNT_NOT_ACTIVE",
            "account is not active",
            status=401,
            details={"status": user.status.value},
        )
    return StaffPrincipal(user=user, claims=claims)


def require_staff(*roles: Role) -> Callable[..., Awaitable[StaffPrincipal]]:
    """Fabrique de dépendance : rôle parmi ``roles`` (tous les rôles staff si vide)."""
    allowed = frozenset(roles) or STAFF_ROLES

    async def dependency(
        principal: Annotated[StaffPrincipal, Depends(current_staff)],
    ) -> StaffPrincipal:
        if principal.user.role not in allowed:
            raise AppError("FORBIDDEN", "insufficient role")
        return principal

    return dependency


async def current_customer(
    request: Request, session: SessionDep, codec: TokenCodecDep
) -> CustomerPrincipal:
    claims = _decode(request, codec, "customer")
    if claims.device_id is None:
        raise AppError("UNAUTHENTICATED", "missing device claim")
    device = await session.get(CustomerDevice, claims.device_id)
    if device is None or device.revoked_at is not None or device.customer_id != claims.subject:
        raise AppError("UNAUTHENTICATED", "device revoked")
    customer = await session.get(Customer, claims.subject)
    if customer is None:
        raise AppError("UNAUTHENTICATED", "unknown customer")
    now = datetime.now(UTC)
    if device.last_seen_at < now - LAST_SEEN_REFRESH:
        device.last_seen_at = now
        await session.commit()
    return CustomerPrincipal(customer=customer, device=device, claims=claims)


StaffDep = Annotated[StaffPrincipal, Depends(require_staff())]
SuperAdminDep = Annotated[StaffPrincipal, Depends(require_staff(Role.SUPER_ADMIN))]
CustomerDep = Annotated[CustomerPrincipal, Depends(current_customer)]


async def require_payment_module(session: SessionDep) -> None:
    """Garde de module : le statut de règlement est désactivable par le super admin
    (SPECS §4.4 bis). Une écriture sur un module désactivé répond 403 ``MODULE_DISABLED``."""
    if not await app_settings.payment_module_enabled(session):
        raise AppError("MODULE_DISABLED", "payment module is disabled")


PaymentModuleDep = Annotated[None, Depends(require_payment_module)]
