"""``/me/device`` — jeton push de l'appareil courant (SPECS §7.4, P03).

Les autres routes ``/me`` (véhicules, dossiers) relèvent de la phase C (spec_BE_09).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Response, status

from app.api.deps import CustomerDep, SessionDep
from app.api.schemas.auth import DeviceUpdateIn
from app.services import auth_customer

router = APIRouter(prefix="/me", tags=["me"])


@router.put("/device", status_code=status.HTTP_204_NO_CONTENT)
async def update_device(
    data: DeviceUpdateIn, session: SessionDep, principal: CustomerDep
) -> Response:
    await auth_customer.update_device(
        session, device=principal.device, data=data, now=datetime.now(UTC)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
