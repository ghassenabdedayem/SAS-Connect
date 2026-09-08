"""``/admin/customers/{id}/revoke-access`` — réinitialisation d'accès (SPECS §7.6, P22)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Response, status

from app.api.deps import SessionDep, SuperAdminDep
from app.services import auth_customer

router = APIRouter(prefix="/admin/customers", tags=["admin"])


@router.post("/{customer_id}/revoke-access", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_access(customer_id: uuid.UUID, session: SessionDep, _: SuperAdminDep) -> Response:
    await auth_customer.revoke_access(session, customer_id=customer_id, now=datetime.now(UTC))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
