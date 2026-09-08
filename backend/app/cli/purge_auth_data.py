"""Purge des tables d'authentification (SPECS §4.6) — rôle propriétaire uniquement.

Supprime les challenges OTP, les tentatives et les refresh tokens expirés ou révoqués plus
anciens que le seuil. Les tables d'historique métier ne sont jamais touchées.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import create_engine

_DURATION = re.compile(r"^(\d+)([dh])$")


def parse_duration(value: str) -> timedelta:
    match = _DURATION.match(value)
    if not match:
        raise argparse.ArgumentTypeError("format attendu : 90d ou 48h")
    amount, unit = int(match.group(1)), match.group(2)
    return timedelta(days=amount) if unit == "d" else timedelta(hours=amount)


async def purge(older_than: timedelta) -> dict[str, int]:
    settings = get_settings()
    threshold = datetime.now(UTC) - older_than
    engine = create_engine(settings.migration_database_url.get_secret_value())
    counts: dict[str, int] = {}
    try:
        async with engine.begin() as conn:
            statements = {
                "otp_attempt": "DELETE FROM otp_attempt WHERE occurred_at < :t",
                "otp_challenge": (
                    "DELETE FROM otp_challenge WHERE created_at < :t AND id NOT IN "
                    "(SELECT challenge_id FROM otp_attempt WHERE challenge_id IS NOT NULL)"
                ),
                "staff_login_attempt": "DELETE FROM staff_login_attempt WHERE occurred_at < :t",
                "refresh_token": (
                    "DELETE FROM refresh_token WHERE (expires_at < :t OR revoked_at < :t) "
                    "AND id NOT IN (SELECT replaced_by_id FROM refresh_token "
                    "WHERE replaced_by_id IS NOT NULL)"
                ),
            }
            for table, sql in statements.items():
                result = await conn.execute(text(sql), {"t": threshold})
                counts[table] = int(result.rowcount or 0)
    finally:
        await engine.dispose()
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Purge des données d'authentification anciennes.")
    parser.add_argument("--older-than", type=parse_duration, default=timedelta(days=90))
    args = parser.parse_args(argv)
    counts = asyncio.run(purge(args.older_than))
    for table, count in counts.items():
        print(f"{table}: {count} ligne(s) supprimée(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
