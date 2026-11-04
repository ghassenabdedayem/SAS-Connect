"""Insère manuellement un client et son véhicule (outil de développement, phase B).

Les routes métier (création de fiche) arrivent en phase C ; cette commande permet de tester le
parcours client de bout en bout (critère d'acceptation 6). Elle passe par les propriétés
chiffrantes des modèles : téléphone et plaque sont chiffrés, les hash calculés.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import select

from app.core.config import check_startup_guards, get_settings
from app.core.container import build_container
from app.core.security import get_password_hasher
from app.db.models import AppUser, Customer, Vehicle
from app.domain.crypto import generate_temporary_password
from app.domain.enums import STAFF_ROLES


async def create_customer(args: argparse.Namespace) -> None:
    settings = get_settings()
    check_startup_guards(settings)
    container = build_container(settings)
    try:
        async with container.session_factory() as session:
            author = await session.scalar(
                select(AppUser).where(AppUser.username == args.author.strip().lower())
            )
            if author is None or author.role not in STAFF_ROLES:
                raise SystemExit(f"Auteur staff {args.author!r} introuvable.")
            # Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de
            # l'OTP de SPECS §7.3/§8.2, décision du propriétaire.
            temporary_password = generate_temporary_password()
            customer = Customer(
                first_name=args.first_name.strip(),
                last_name=args.last_name.strip(),
                created_by_user_id=author.id,
                password_hash=get_password_hasher(settings).hash(temporary_password),
            )
            customer.phone = args.phone
            session.add(customer)
            await session.flush()
            vehicle = Vehicle(
                customer_id=customer.id,
                make=args.make.strip(),
                model=args.model.strip(),
                color=(args.color or "").strip() or None,
                year=args.year,
                created_by_user_id=author.id,
            )
            vehicle.plate = args.plate
            session.add(vehicle)
            await session.commit()
            print(f"Client {customer.id} ({customer.full_name}, {customer.phone})")
            print(f"Véhicule {vehicle.id} ({vehicle.plate}, {vehicle.make} {vehicle.model})")
            print(f"Mot de passe temporaire : {temporary_password}")
    finally:
        await container.engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crée un client et un véhicule (développement).")
    parser.add_argument("--author", required=True, help="identifiant d'un compte staff")
    parser.add_argument("--first-name", required=True)
    parser.add_argument("--last-name", required=True)
    parser.add_argument("--phone", required=True, help="ex. 20123456 ou +216 20 123 456")
    parser.add_argument("--plate", required=True, help="ex. '123 TU 4567' ou '123 تونس 4567'")
    parser.add_argument("--make", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--color", default=None)
    parser.add_argument("--year", type=int, default=None)
    args = parser.parse_args(argv)
    asyncio.run(create_customer(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
