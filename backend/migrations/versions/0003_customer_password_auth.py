"""Authentification client par mot de passe (écart signalé, PROGRESS.md 2026-09-13) : en plus
de l'OTP de SPECS §4.3/§7.3/§8.2, décision du propriétaire du projet (aucune passerelle SMS
retenue pour le démarrage). Table ``customer_login_attempt`` append-only, symétrique de
``staff_login_attempt``.

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels = None
depends_on = None

_OUTCOMES = ("SUCCESS", "BAD_CREDENTIALS", "RATE_LIMITED")


def _app_role() -> str:
    name: str = context.config.attributes.get("app_role_name") or "sasconnect_app"
    return name


def upgrade() -> None:
    op.add_column("customer", sa.Column("password_hash", sa.Text(), nullable=True))

    op.create_table(
        "customer_login_attempt",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("phone_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("ip", postgresql.INET(), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum(*_OUTCOMES, name="outcome", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "outcome IN ('SUCCESS', 'BAD_CREDENTIALS', 'RATE_LIMITED')",
            name=op.f("ck_customer_login_attempt_outcome_enum"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_login_attempt")),
    )
    op.create_index(
        "ix_customer_login_attempt_phone",
        "customer_login_attempt",
        ["phone_hash", "occurred_at"],
        unique=False,
    )
    op.create_index(
        "ix_customer_login_attempt_ip",
        "customer_login_attempt",
        ["ip", "occurred_at"],
        unique=False,
    )
    op.execute(f'GRANT SELECT, INSERT ON customer_login_attempt TO "{_app_role()}"')


def downgrade() -> None:
    op.drop_index("ix_customer_login_attempt_ip", table_name="customer_login_attempt")
    op.drop_index("ix_customer_login_attempt_phone", table_name="customer_login_attempt")
    op.drop_table("customer_login_attempt")
    op.drop_column("customer", "password_hash")
