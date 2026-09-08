"""Référence lisible du dossier : ``AAAA-NNNN`` (SPECS D-27, Q-02 défaut)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def next_reference(session: AsyncSession, today: date) -> str:
    """Incrément atomique du compteur annuel (``INSERT … ON CONFLICT DO UPDATE``)."""
    number = await session.scalar(
        text(
            "INSERT INTO reference_sequence (year, last_number) VALUES (:year, 1) "
            "ON CONFLICT (year) DO UPDATE SET last_number = reference_sequence.last_number + 1 "
            "RETURNING last_number"
        ),
        {"year": today.year},
    )
    return f"{today.year}-{int(number or 1):04d}"
