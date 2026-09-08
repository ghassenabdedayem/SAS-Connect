"""``GET /health`` (SPECS §7.3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> Any:
    container = request.app.state.container
    version = container.settings.app_version
    try:
        async with container.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - toute panne de base donne 503, sans détail
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "unavailable", "version": version},
        )
    return {"status": "ok", "database": "ok", "version": version}
