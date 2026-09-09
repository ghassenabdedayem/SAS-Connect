"""Réglages applicatifs : table ``app_setting`` et interrupteur du module de règlement.

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels = None
depends_on = None


def _app_role() -> str:
    name: str = context.config.attributes.get("app_role_name") or "sasconnect_app"
    return name


def upgrade() -> None:
    op.create_table(
        "app_setting",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Boolean(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name="pk_app_setting"),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"], ["app_user.id"], name="fk_app_setting_updated_by_user_id"
        ),
    )
    # Valeur initiale : activé, pour ne rien changer au comportement d'une base existante.
    # Le super admin le désactive depuis le back-office (SPECS §7.6).
    op.execute(
        "INSERT INTO app_setting (key, value) VALUES ('payment_module_enabled', true) "
        "ON CONFLICT (key) DO NOTHING"
    )
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON app_setting TO "{_app_role()}"')


def downgrade() -> None:
    op.drop_table("app_setting")
