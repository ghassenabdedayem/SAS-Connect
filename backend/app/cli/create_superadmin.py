"""Crée le premier super admin (SPECS §8.3, D-30).

Mot de passe lu dans ``SASCONNECT_SUPERADMIN_PASSWORD`` ou demandé au terminal (jamais en
argument de ligne de commande, jamais en dur).
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import check_startup_guards, get_settings
from app.core.security import PasswordHasher
from app.db.models import AppUser
from app.db.session import create_engine, create_session_factory
from app.domain.enums import Role, UserStatus

PASSWORD_ENV = "SASCONNECT_SUPERADMIN_PASSWORD"


def _read_password(min_length: int, max_length: int) -> str:
    password = os.environ.get(PASSWORD_ENV)
    if password is None:
        password = getpass.getpass("Mot de passe du super admin : ")
        confirm = getpass.getpass("Confirmation : ")
        if password != confirm:
            raise SystemExit("Les deux saisies diffèrent.")
    if not min_length <= len(password) <= max_length:
        raise SystemExit(
            f"Le mot de passe doit faire entre {min_length} et {max_length} caractères."
        )
    return password


async def create_superadmin(username: str, full_name: str, password: str) -> uuid.UUID:
    settings = get_settings()
    check_startup_guards(settings)
    hasher = PasswordHasher.from_settings(settings)
    engine = create_engine(settings.database_url.get_secret_value())
    try:
        async with create_session_factory(engine)() as session:
            existing = await session.scalar(select(AppUser).where(AppUser.username == username))
            if existing is not None:
                raise SystemExit(f"L'identifiant {username!r} existe déjà.")
            now = datetime.now(UTC)
            user_id = uuid.uuid4()
            session.add(
                AppUser(
                    id=user_id,
                    username=username,
                    full_name=full_name,
                    password_hash=hasher.hash(password),
                    role=Role.SUPER_ADMIN,
                    status=UserStatus.ACTIF,
                    validated_by_user_id=user_id,
                    validated_at=now,
                )
            )
            await session.commit()
            return user_id
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crée un compte SUPER_ADMIN actif.")
    parser.add_argument("--username", required=True, help="identifiant (minuscules, 3..32)")
    parser.add_argument("--full-name", required=True, help="nom affiché comme auteur")
    args = parser.parse_args(argv)
    settings = get_settings()
    password = _read_password(settings.password_min_length, settings.password_max_length)
    username = args.username.strip().lower()
    user_id = asyncio.run(create_superadmin(username, args.full_name.strip(), password))
    print(f"Super admin {username!r} créé (id {user_id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
