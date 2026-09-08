"""``/_dev/otp`` — lecture du dernier code OTP émis, **développement local uniquement**
(SPECS §7.7, §10.4). Ce routeur n'est monté que si ``settings.dev_otp_exposure_active``."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import ContainerDep
from app.api.schemas.auth import DevOtpOut
from app.core.errors import not_found
from app.domain.normalization import normalize_phone

router = APIRouter(prefix="/_dev", tags=["dev"])


@router.get("/otp", response_model=DevOtpOut)
async def read_otp(
    container: ContainerDep, phone: str = Query(min_length=1, max_length=32)
) -> DevOtpOut:
    store = container.dev_otp_store
    if store is None:
        raise not_found("otp")
    entry = store.get(normalize_phone(phone))
    if entry is None:
        raise not_found("otp")
    return DevOtpOut(
        phone=entry.phone, code=entry.code, issued_at=entry.issued_at, expires_at=entry.expires_at
    )
