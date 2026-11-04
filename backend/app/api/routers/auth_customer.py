"""``/auth/customer`` — OTP, rafraîchissement, déconnexion (SPECS §7.3, §8.2)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Response, status

from app.api.deps import ClientIpDep, ContainerDep, SessionDep, TokenCodecDep, UserAgentDep
from app.api.schemas.auth import (
    CustomerPasswordLoginIn,
    CustomerRef,
    CustomerTokenOut,
    OtpRequestIn,
    OtpVerifyIn,
    RefreshIn,
)
from app.api.schemas.common import MessageOut
from app.services import auth_customer

router = APIRouter(prefix="/auth/customer", tags=["auth-customer"])

SENT_IF_MATCH = MessageOut(message_key="auth.otp.sent_if_match")


def _session_out(customer_session: auth_customer.CustomerSession) -> CustomerTokenOut:
    return CustomerTokenOut(
        access_token=customer_session.access_token,
        expires_in=customer_session.expires_in,
        refresh_token=customer_session.refresh_token,
        device_id=customer_session.device.id,
        customer=CustomerRef.model_validate(customer_session.customer),
    )


@router.post("/otp/request", status_code=status.HTTP_202_ACCEPTED, response_model=MessageOut)
async def request_otp(
    data: OtpRequestIn,
    background: BackgroundTasks,
    session: SessionDep,
    container: ContainerDep,
    ip: ClientIpDep,
) -> MessageOut:
    await auth_customer.request_otp(
        session,
        plate_raw=data.plate,
        phone_raw=data.phone,
        ip=ip,
        container=container,
        background=background,
        now=datetime.now(UTC),
    )
    return SENT_IF_MATCH


@router.post("/otp/verify", response_model=CustomerTokenOut)
async def verify_otp(
    data: OtpVerifyIn,
    session: SessionDep,
    container: ContainerDep,
    codec: TokenCodecDep,
    ip: ClientIpDep,
    agent: UserAgentDep,
) -> CustomerTokenOut:
    customer_session = await auth_customer.verify_otp(
        session,
        plate_raw=data.plate,
        phone_raw=data.phone,
        code=data.code,
        device=data.device,
        ip=ip,
        user_agent=agent,
        container=container,
        codec=codec,
        now=datetime.now(UTC),
    )
    return _session_out(customer_session)


@router.post("/login", response_model=CustomerTokenOut)
async def login(
    data: CustomerPasswordLoginIn,
    session: SessionDep,
    container: ContainerDep,
    codec: TokenCodecDep,
    ip: ClientIpDep,
    agent: UserAgentDep,
) -> CustomerTokenOut:
    """Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP
    ci-dessus (aucune passerelle SMS retenue pour le démarrage), décision du propriétaire."""
    customer_session = await auth_customer.login_with_password(
        session,
        plate_raw=data.plate,
        phone_raw=data.phone,
        password=data.password,
        device=data.device,
        ip=ip,
        user_agent=agent,
        container=container,
        codec=codec,
        now=datetime.now(UTC),
    )
    return _session_out(customer_session)


@router.post("/refresh", response_model=CustomerTokenOut)
async def refresh(
    data: RefreshIn,
    session: SessionDep,
    container: ContainerDep,
    codec: TokenCodecDep,
    ip: ClientIpDep,
    agent: UserAgentDep,
) -> CustomerTokenOut:
    customer_session = await auth_customer.refresh(
        session,
        plain_token=data.refresh_token,
        ip=ip,
        user_agent=agent,
        container=container,
        codec=codec,
        now=datetime.now(UTC),
    )
    return _session_out(customer_session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshIn, session: SessionDep) -> Response:
    await auth_customer.logout(session, plain_token=data.refresh_token, now=datetime.now(UTC))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
