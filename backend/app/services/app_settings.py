"""Lecture et écriture des réglages applicatifs (SPECS §4.4 bis, §7.6).

Les réglages sont booléens et lus à chaque requête : une bascule est effective
immédiatement, sans redémarrage ni invalidation de cache.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PAYMENT_MODULE_KEY, AppSetting

#: Valeur retenue quand la ligne est absente (base antérieure à la migration 0002).
DEFAULTS: dict[str, bool] = {PAYMENT_MODULE_KEY: True}


async def get_all(session: AsyncSession) -> dict[str, bool]:
    rows = (await session.execute(select(AppSetting))).scalars().all()
    values = dict(DEFAULTS)
    values.update({row.key: row.value for row in rows if row.key in DEFAULTS})
    return values


async def get(session: AsyncSession, key: str) -> bool:
    row = await session.get(AppSetting, key)
    return row.value if row is not None else DEFAULTS[key]


async def payment_module_enabled(session: AsyncSession) -> bool:
    return await get(session, PAYMENT_MODULE_KEY)


async def set_value(
    session: AsyncSession, key: str, value: bool, *, author_user_id: uuid.UUID, now: datetime
) -> bool:
    row = await session.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value)
        session.add(row)
    row.value = value
    row.updated_by_user_id = author_user_id
    row.updated_at = now
    await session.commit()
    return value
