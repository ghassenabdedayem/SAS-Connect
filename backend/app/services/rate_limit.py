"""Rate limiting à fenêtres glissantes, calculé en base (SPECS §8.4, D-12).

Chaque règle compte les lignes d'une table de tentatives qui satisfont un prédicat dans une
fenêtre glissante. Le dépassement lève :class:`RateLimited` avec le délai ``Retry-After``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.errors import AppError


class RateLimited(Exception):
    def __init__(self, retry_after: int, rule: str) -> None:
        super().__init__(f"rate limit exceeded ({rule})")
        self.retry_after = retry_after
        self.rule = rule

    def to_app_error(self) -> AppError:
        """429 avec ``Retry-After`` (SPECS §7.1)."""
        return AppError(
            "RATE_LIMITED",
            f"too many attempts ({self.rule})",
            details={"retry_after": self.retry_after},
            headers={"Retry-After": str(self.retry_after)},
        )


@dataclass(frozen=True)
class WindowRule:
    name: str
    limit: int
    window_seconds: int
    where: ColumnElement[bool]
    occurred_at: InstrumentedAttribute[datetime]


async def enforce(session: AsyncSession, rules: Sequence[WindowRule], now: datetime) -> None:
    """Vérifie toutes les règles ; lève avec le plus long délai d'attente parmi celles dépassées."""
    retry_after = 0
    violated: str | None = None
    for rule in rules:
        if rule.limit <= 0:
            continue
        since = now - timedelta(seconds=rule.window_seconds)
        count = await session.scalar(
            select(func.count()).where(rule.where, rule.occurred_at > since)
        )
        if count is None or count < rule.limit:
            continue
        oldest = await session.scalar(
            select(func.min(rule.occurred_at)).where(rule.where, rule.occurred_at > since)
        )
        wait = rule.window_seconds
        if oldest is not None:
            wait = ceil((oldest + timedelta(seconds=rule.window_seconds) - now).total_seconds())
        wait = max(wait, 1)
        if wait > retry_after:
            retry_after, violated = wait, rule.name
    if violated is not None:
        raise RateLimited(retry_after, violated)
