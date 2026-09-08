"""Temps : UTC en stockage, ``Africa/Tunis`` pour les dates métier (SPECS §4.1, §10.5)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import Settings


def utcnow() -> datetime:
    return datetime.now(UTC)


def local_today(settings: Settings) -> date:
    return datetime.now(ZoneInfo(settings.display_timezone)).date()


def format_local_date(value: date, settings: Settings) -> str:
    """Format court français pour les textes de notification (ex. ``12 sept.``)."""
    months = [
        "janv.",
        "févr.",
        "mars",
        "avr.",
        "mai",
        "juin",
        "juil.",
        "août",
        "sept.",
        "oct.",
        "nov.",
        "déc.",
    ]
    return f"{value.day} {months[value.month - 1]}"
