"""Consulte les reçus Expo des push envoyés récemment et met à jour le journal (SPECS §11.3)."""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.core.config import check_startup_guards, get_settings
from app.core.container import build_container
from app.services.notifications import check_receipts


async def run(hours: int) -> int:
    settings = get_settings()
    check_startup_guards(settings)
    container = build_container(settings)
    try:
        return await check_receipts(container, since_hours=hours)
    finally:
        await container.engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Met à jour les reçus des push Expo.")
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args(argv)
    updated = asyncio.run(run(args.hours))
    print(f"{updated} notification(s) mise(s) à jour.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
