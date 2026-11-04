"""Jeu de démonstration idempotent et réaliste (SPECS spec_BE_10, prompt C §5).

- 1 super admin ``admin``, 1 agent actif ``amel``, 1 agent en attente ``karim`` ;
- 9 clients dont trois avec deux véhicules ; 12 véhicules ; 12 dossiers (9 ouverts, un par
  étape du processus) dont trois avec des étapes conditionnelles non applicables, trois en
  retard, deux restitués, un annulé, une correction admin, une fourchette modifiée ;
- tout passe par les services (donc par le domaine) avec des horodatages antidatés.

Idempotence : si le client témoin existe déjà, le seed ne réinsère rien (les comptes staff sont
créés s'ils manquent). Mots de passe : ``SEED_ADMIN_PASSWORD`` / ``SEED_AGENT_PASSWORD`` ou
valeurs de démonstration ci-dessous.
"""

from __future__ import annotations

import asyncio
import os
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.orders import CustomerIn, OrderCreateIn, OrderFieldsIn, VehicleIn
from app.core.config import Settings, check_startup_guards, get_settings
from app.core.container import Container, build_container
from app.core.security import get_password_hasher
from app.db.models import AppUser, Customer
from app.domain.enums import OrderStatus, PaymentStatus, Role, UserStatus
from app.domain.normalization import normalize_phone
from app.services import repair_orders, workflow_actions
from app.services.clock import local_today

DEMO_ADMIN_PASSWORD = "Admin-Demo-2026!"
DEMO_AGENT_PASSWORD = "Agent-Demo-2026!"
WITNESS_PHONE = "20 123 456"


@dataclass
class Scenario:
    first_name: str
    last_name: str
    phone: str
    plate: str
    make: str
    model: str
    color: str | None
    year: int | None
    steps: int  # nombre de progressions
    entry_days_ago: int
    release: tuple[int, int] | None  # décalages en jours par rapport à la date d'entrée
    not_applicable: list[OrderStatus] = field(default_factory=list)
    payment: PaymentStatus | None = None
    correction: tuple[OrderStatus, str] | None = None
    release_update: tuple[int, int] | None = None
    close: bool = False
    cancel: str | None = None


SCENARIOS: list[Scenario] = [
    Scenario(
        "Amine",
        "Ben Salah",
        WITNESS_PHONE,
        "123 TU 4567",
        "Peugeot",
        "208",
        "Gris",
        2019,
        3,
        6,
        (10, 14),
        [OrderStatus.PEINTURE, OrderStatus.MECANIQUE_ELECTRIQUE],
    ),
    Scenario(
        "Amine",
        "Ben Salah",
        WITNESS_PHONE,
        "88 TU 9012",
        "Renault",
        "Clio",
        "Rouge",
        2016,
        8,
        21,
        (12, 15),
        [],
        PaymentStatus.REGLE,
        None,
        None,
        True,
    ),
    Scenario(
        "Héla",
        "Chaâbane",
        "22 333 444",
        "245 TU 1188",
        "Volkswagen",
        "Polo",
        "Blanc",
        2021,
        0,
        1,
        None,
    ),
    Scenario(
        "Sami", "Jridi", "98 765 432", "17 TU 5501", "Kia", "Picanto", "Bleu", 2018, 1, 3, (9, 12)
    ),
    Scenario(
        "Nadia",
        "Mahfoudh",
        "55 010 203",
        "301 TU 7777",
        "Hyundai",
        "i10",
        "Noir",
        2020,
        2,
        25,
        (7, 10),
        [],
        PaymentStatus.ACOMPTE_VERSE,
    ),
    Scenario(
        "Walid",
        "Gharbi",
        "27 444 555",
        "RS 4821",
        "Toyota",
        "Hilux",
        "Blanc",
        2022,
        4,
        30,
        (14, 18),
        [OrderStatus.TOLERIE],
        PaymentStatus.ACOMPTE_VERSE,
    ),
    Scenario(
        "Ines",
        "Karray",
        "52 606 707",
        "19 TU 2244",
        "Fiat",
        "Tipo",
        "Gris",
        2019,
        5,
        12,
        (10, 13),
        [],
        None,
        (OrderStatus.PEINTURE, "Retouche peinture à reprendre : défaut constaté au contrôle"),
    ),
    Scenario(
        "Mohamed",
        "Trabelsi",
        "24 808 909",
        "412 TU 3390",
        "Citroën",
        "C3",
        "Bleu",
        2017,
        6,
        15,
        (9, 11),
        [],
        None,
        None,
        (13, 16),
    ),
    Scenario(
        "Salma",
        "Bouazizi",
        "29 121 314",
        "66 TU 4455",
        "Dacia",
        "Sandero",
        "Beige",
        2023,
        7,
        10,
        (7, 9),
    ),
    Scenario(
        "Youssef",
        "Hamdi",
        "21 515 161",
        "205 TU 6001",
        "Seat",
        "Ibiza",
        "Rouge",
        2015,
        7,
        9,
        (5, 8),
        [OrderStatus.PEINTURE],
        PaymentStatus.REGLE,
    ),
    Scenario(
        "Héla",
        "Chaâbane",
        "22 333 444",
        "99 TU 1010",
        "Volkswagen",
        "Golf",
        "Gris",
        2014,
        8,
        40,
        (10, 12),
        [],
        PaymentStatus.REGLE,
        None,
        None,
        True,
    ),
    Scenario(
        "Sami",
        "Jridi",
        "98 765 432",
        "7 TU 8080",
        "Peugeot",
        "301",
        "Blanc",
        2013,
        1,
        35,
        None,
        [],
        None,
        None,
        None,
        False,
        "Client parti chez un autre réparateur",
    ),
]


async def ensure_user(
    session: AsyncSession,
    settings: Settings,
    username: str,
    full_name: str,
    role: Role,
    status: UserStatus,
    password: str,
) -> AppUser:
    user = await session.scalar(select(AppUser).where(AppUser.username == username))
    if user is not None:
        return user
    user = AppUser(
        username=username,
        full_name=full_name,
        password_hash=get_password_hasher(settings).hash(password),
        role=role,
        status=status,
    )
    session.add(user)
    await session.flush()
    if status == UserStatus.ACTIF:
        user.validated_by_user_id = user.id
        user.validated_at = datetime.now(UTC)
    await session.commit()
    return user


async def seed(container: Container) -> str:
    settings = container.settings
    async with container.session_factory() as session:
        admin = await ensure_user(
            session,
            settings,
            "admin",
            "Gérant SAS Auto",
            Role.SUPER_ADMIN,
            UserStatus.ACTIF,
            os.environ.get("SEED_ADMIN_PASSWORD", DEMO_ADMIN_PASSWORD),
        )
        agent = await ensure_user(
            session,
            settings,
            "amel",
            "Amel Trabelsi",
            Role.AGENT,
            UserStatus.ACTIF,
            os.environ.get("SEED_AGENT_PASSWORD", DEMO_AGENT_PASSWORD),
        )
        await ensure_user(
            session,
            settings,
            "karim",
            "Karim Sassi",
            Role.AGENT,
            UserStatus.EN_ATTENTE_VALIDATION,
            os.environ.get("SEED_AGENT_PASSWORD", DEMO_AGENT_PASSWORD),
        )
        if agent.validated_by_user_id == agent.id:
            agent.validated_by_user_id = admin.id
            await session.commit()

        witness_hash = container.pii.phone_hash(normalize_phone(WITNESS_PHONE))
        if await session.scalar(select(Customer.id).where(Customer.phone_hash == witness_hash)):
            return "Seed déjà appliqué : aucune donnée réinsérée."

        today = local_today(settings)
        now = datetime.now(UTC)
        customers: dict[str, Customer] = {}
        for scenario in SCENARIOS:
            entry = today - timedelta(days=scenario.entry_days_ago)
            start = now - timedelta(days=scenario.entry_days_ago, hours=2)
            phone_key = normalize_phone(scenario.phone)
            existing = customers.get(phone_key)
            customer_in = (
                {"id": existing.id}
                if existing
                else CustomerIn(
                    first_name=scenario.first_name,
                    last_name=scenario.last_name,
                    phone=scenario.phone,
                )
            )
            release = None
            if scenario.release:
                release = (
                    entry + timedelta(days=scenario.release[0]),
                    entry + timedelta(days=scenario.release[1]),
                )
            data = OrderCreateIn.model_validate(
                {
                    "customer": customer_in
                    if isinstance(customer_in, dict)
                    else customer_in.model_dump(),
                    "vehicle": VehicleIn(
                        plate=scenario.plate,
                        make=scenario.make,
                        model=scenario.model,
                        color=scenario.color,
                        year=scenario.year,
                    ).model_dump(),
                    "order": OrderFieldsIn(
                        entry_date=entry,
                        release_min=release[0] if release else None,
                        release_max=release[1] if release else None,
                        not_applicable_steps=scenario.not_applicable,
                    ).model_dump(),
                }
            )
            bundle, _temporary_password = await repair_orders.create_order(
                session, data, agent, settings, start
            )
            customers[phone_key] = bundle.customer
            order_id = bundle.order.id
            moment = start
            for _ in range(scenario.steps):
                moment += timedelta(days=1, hours=3)
                current = (await repair_orders.load_bundle(session, order_id)).order.current_status
                await workflow_actions.advance(
                    session, order_id=order_id, actor=agent, expected_status=current, now=moment
                )
            if scenario.correction:
                moment += timedelta(hours=5)
                await workflow_actions.correct_status(
                    session,
                    order_id=order_id,
                    actor=admin,
                    to_status=scenario.correction[0],
                    comment=scenario.correction[1],
                    now=moment,
                )
            if scenario.release_update:
                moment += timedelta(hours=6)
                await workflow_actions.set_release_window(
                    session,
                    order_id=order_id,
                    actor=agent,
                    release_min=entry + timedelta(days=scenario.release_update[0]),
                    release_max=entry + timedelta(days=scenario.release_update[1]),
                    now=moment,
                )
            if scenario.payment:
                moment += timedelta(hours=1)
                await workflow_actions.change_payment_status(
                    session,
                    order_id=order_id,
                    actor=agent,
                    payment_status=scenario.payment,
                    comment=None,
                    now=moment,
                )
            if scenario.close:
                moment += timedelta(days=1)
                await workflow_actions.close(
                    session,
                    order_id=order_id,
                    actor=agent,
                    comment="Clés remises au client",
                    now=moment,
                )
            if scenario.cancel:
                moment += timedelta(days=1)
                await workflow_actions.cancel(
                    session, order_id=order_id, actor=admin, comment=scenario.cancel, now=moment
                )
        return (
            f"Seed appliqué : {len(customers)} clients, {len(SCENARIOS)} véhicules et dossiers. "
            f"Comptes : admin / {os.environ.get('SEED_ADMIN_PASSWORD', DEMO_ADMIN_PASSWORD)}, "
            f"amel / {os.environ.get('SEED_AGENT_PASSWORD', DEMO_AGENT_PASSWORD)}, "
            "karim (en attente)."
        )


async def run() -> str:
    settings = get_settings()
    check_startup_guards(settings)
    container = build_container(settings)
    try:
        return await seed(container)
    finally:
        await container.engine.dispose()


def main() -> int:
    print(asyncio.run(run()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
