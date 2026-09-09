"""``GET /app-config`` — modules actifs, lisible par les frontends web et mobile
(SPECS §4.4 bis). Ne renvoie que des booléens d'affichage, aucune donnée métier."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.api.schemas.common import AppConfigOut
from app.services import app_settings

router = APIRouter(tags=["config"])


@router.get("/app-config", response_model=AppConfigOut)
async def app_config(session: SessionDep) -> AppConfigOut:
    values = await app_settings.get_all(session)
    return AppConfigOut(payment_module_enabled=values["payment_module_enabled"])
