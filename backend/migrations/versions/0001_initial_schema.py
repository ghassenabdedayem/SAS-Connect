"""Schéma initial complet — SPECS.md §4 (16 tables), §4.5 (rôles et privilèges).

Révision : 0001
Date : 2026-09-08

Contenu :
- extensions ``pg_trgm`` et ``unaccent``, fonction ``immutable_unaccent`` ;
- 16 tables avec types définitifs (colonnes chiffrées et hash déterministes incluses) ;
- index d'expression trigramme sur le nom du client ;
- triggers : historique append-only (4 tables), dossier clos immuable sauf règlement ;
- rôle applicatif (créé s'il n'existe pas) et privilèges : aucun DELETE, aucun UPDATE sur
  l'historique.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORDER_STATUSES = (
    "DIAGNOSTIC",
    "DEVIS",
    "COMMANDE_PIECES",
    "TOLERIE",
    "PEINTURE",
    "MECANIQUE_ELECTRIQUE",
    "CONTROLE_QUALITE",
    "LAVAGE",
    "PRETE",
)
PAYMENT_STATUSES = ("NON_REGLE", "ACOMPTE_VERSE", "REGLE")
REVOCATION_REASONS = ("LOGOUT", "ROTATION", "TOKEN_REUSE", "ADMIN_RESET", "USER_DEACTIVATED")

MUTABLE_TABLES = (
    "customer",
    "vehicle",
    "repair_order",
    "repair_order_step",
    "app_user",
    "customer_device",
    "refresh_token",
    "otp_challenge",
    "notification_log",
    "reference_sequence",
)
APPEND_ONLY_TABLES = (
    "status_history",
    "release_window_history",
    "payment_status_history",
    "step_applicability_history",
    "otp_attempt",
    "staff_login_attempt",
)
HISTORY_TRIGGER_TABLES = (
    "status_history",
    "release_window_history",
    "payment_status_history",
    "step_applicability_history",
)


def _in(values: Sequence[str]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _enum(name: str, values: Sequence[str]) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, length=32)


def _app_role() -> tuple[str, str]:
    attrs = context.config.attributes
    name = attrs.get("app_role_name") or "sasconnect_app"
    password = attrs.get("app_role_password") or ""
    return name, password


def _uuid_pk() -> sa.Column:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _ts(name: str, *, nullable: bool = True, default_now: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default_now else None,
        nullable=nullable,
    )


def upgrade() -> None:
    role_name, role_password = _app_role()

    # --- Extensions et fonctions -------------------------------------------------------------
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION immutable_unaccent(text) RETURNS text
        LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $$ SELECT public.unaccent('public.unaccent', $1) $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_history_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'table % is append-only: % refused', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_closed_order_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.closed_at IS NOT NULL AND (
                NEW.vehicle_id IS DISTINCT FROM OLD.vehicle_id
                OR NEW.reference IS DISTINCT FROM OLD.reference
                OR NEW.entry_date IS DISTINCT FROM OLD.entry_date
                OR NEW.current_status IS DISTINCT FROM OLD.current_status
                OR NEW.release_min IS DISTINCT FROM OLD.release_min
                OR NEW.release_max IS DISTINCT FROM OLD.release_max
                OR NEW.closed_at IS DISTINCT FROM OLD.closed_at
                OR NEW.closed_by_user_id IS DISTINCT FROM OLD.closed_by_user_id
                OR NEW.closure_reason IS DISTINCT FROM OLD.closure_reason
                OR NEW.created_by_user_id IS DISTINCT FROM OLD.created_by_user_id
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
            ) THEN
                RAISE EXCEPTION 'closed repair_order % is immutable (only payment_status may change)',
                    OLD.reference USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END
        $$
        """
    )

    # --- Rôle applicatif (SPECS §4.5) ----------------------------------------------------------
    escaped_password = role_password.replace("'", "''")
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role_name}') THEN
                EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L', '{role_name}', '{escaped_password}');
            END IF;
        END
        $$
        """
    )

    # --- Tables ------------------------------------------------------------------------------
    op.create_table(
        "app_user",
        _uuid_pk(),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", _enum("role", ("CLIENT", "AGENT", "SUPER_ADMIN")), nullable=False),
        sa.Column(
            "status",
            _enum("status", ("EN_ATTENTE_VALIDATION", "ACTIF", "DESACTIVE")),
            nullable=False,
        ),
        sa.Column("validated_by_user_id", sa.Uuid(), nullable=True),
        _ts("validated_at"),
        sa.Column("deactivated_by_user_id", sa.Uuid(), nullable=True),
        _ts("deactivated_at"),
        _ts("last_login_at"),
        _ts("created_at", nullable=False, default_now=True),
        _ts("updated_at", nullable=False, default_now=True),
        sa.CheckConstraint("role IN ('AGENT', 'SUPER_ADMIN')", name=op.f("ck_app_user_role_enum")),
        sa.CheckConstraint(
            "status IN ('EN_ATTENTE_VALIDATION', 'ACTIF', 'DESACTIVE')",
            name=op.f("ck_app_user_status_enum"),
        ),
        sa.CheckConstraint(
            "username ~ '^[a-z0-9][a-z0-9._-]{2,31}$'", name=op.f("ck_app_user_username_format")
        ),
        sa.CheckConstraint(
            "(validated_at IS NULL) = (validated_by_user_id IS NULL)",
            name=op.f("ck_app_user_validation_pair"),
        ),
        sa.ForeignKeyConstraint(
            ["deactivated_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_app_user_deactivated_by_user_id"),
        ),
        sa.ForeignKeyConstraint(
            ["validated_by_user_id"], ["app_user.id"], name=op.f("fk_app_user_validated_by_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_user")),
        sa.UniqueConstraint("username", name=op.f("uq_app_user_username")),
    )
    op.create_index("ix_app_user_status", "app_user", ["status"], unique=False)

    op.create_table(
        "reference_sequence",
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("last_number", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("year", name=op.f("pk_reference_sequence")),
    )

    op.create_table(
        "staff_login_attempt",
        _uuid_pk(),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("ip", postgresql.INET(), nullable=False),
        sa.Column(
            "outcome",
            _enum(
                "outcome",
                ("SUCCESS", "BAD_CREDENTIALS", "NOT_ACTIVE", "RATE_LIMITED", "REGISTERED"),
            ),
            nullable=False,
        ),
        _ts("occurred_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "outcome IN ('SUCCESS', 'BAD_CREDENTIALS', 'NOT_ACTIVE', 'RATE_LIMITED', 'REGISTERED')",
            name=op.f("ck_staff_login_attempt_outcome_enum"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_login_attempt")),
    )
    op.create_index(
        "ix_staff_login_attempt_ip", "staff_login_attempt", ["ip", "occurred_at"], unique=False
    )
    op.create_index(
        "ix_staff_login_attempt_user",
        "staff_login_attempt",
        ["username", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "customer",
        _uuid_pk(),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("phone_encrypted", sa.Text(), nullable=False),
        sa.Column("phone_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("preferred_language", sa.String(length=5), server_default="fr", nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        _ts("created_at", nullable=False, default_now=True),
        _ts("updated_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "preferred_language IN ('fr', 'ar')", name=op.f("ck_customer_preferred_language_enum")
        ),
        sa.CheckConstraint(
            "length(btrim(first_name)) > 0", name=op.f("ck_customer_first_name_not_blank")
        ),
        sa.CheckConstraint(
            "length(btrim(last_name)) > 0", name=op.f("ck_customer_last_name_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["app_user.id"], name=op.f("fk_customer_created_by_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer")),
    )
    op.create_index(op.f("ix_customer_phone_hash"), "customer", ["phone_hash"], unique=False)
    op.execute(
        """
        CREATE INDEX ix_customer_name_trgm ON customer
        USING gin (immutable_unaccent(lower(last_name || ' ' || first_name)) gin_trgm_ops)
        """
    )

    op.create_table(
        "customer_device",
        _uuid_pk(),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("platform", _enum("platform", ("IOS", "ANDROID")), nullable=False),
        sa.Column("device_name", sa.String(length=80), nullable=True),
        sa.Column("push_token", sa.Text(), nullable=True),
        _ts("push_token_updated_at"),
        sa.Column(
            "push_disabled_reason",
            _enum("push_disabled_reason", ("DEVICE_NOT_REGISTERED", "INVALID_TOKEN")),
            nullable=True,
        ),
        _ts("last_seen_at", nullable=False, default_now=True),
        _ts("revoked_at"),
        sa.Column("revoked_reason", _enum("revoked_reason", REVOCATION_REASONS), nullable=True),
        _ts("created_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "platform IN ('IOS', 'ANDROID')", name=op.f("ck_customer_device_platform_enum")
        ),
        sa.CheckConstraint(
            "push_disabled_reason IN ('DEVICE_NOT_REGISTERED', 'INVALID_TOKEN')",
            name=op.f("ck_customer_device_push_disabled_reason_enum"),
        ),
        sa.CheckConstraint(
            f"revoked_reason IN ({_in(REVOCATION_REASONS)})",
            name=op.f("ck_customer_device_revoked_reason_enum"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customer.id"], name=op.f("fk_customer_device_customer_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_device")),
    )
    op.create_index(
        op.f("ix_customer_device_customer_id"), "customer_device", ["customer_id"], unique=False
    )
    op.create_index(
        "uq_customer_device_push_token_active",
        "customer_device",
        ["push_token"],
        unique=True,
        postgresql_where=sa.text("push_token IS NOT NULL AND revoked_at IS NULL"),
    )

    op.create_table(
        "vehicle",
        _uuid_pk(),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("plate_encrypted", sa.Text(), nullable=False),
        sa.Column("plate_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("make", sa.String(length=60), nullable=False),
        sa.Column("model", sa.String(length=60), nullable=False),
        sa.Column("color", sa.String(length=40), nullable=True),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        _ts("created_at", nullable=False, default_now=True),
        _ts("updated_at", nullable=False, default_now=True),
        sa.CheckConstraint("year BETWEEN 1950 AND 2100", name=op.f("ck_vehicle_year_range")),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["app_user.id"], name=op.f("fk_vehicle_created_by_user_id")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customer.id"], name=op.f("fk_vehicle_customer_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle")),
        sa.UniqueConstraint("plate_hash", name=op.f("uq_vehicle_plate_hash")),
    )
    op.create_index(op.f("ix_vehicle_customer_id"), "vehicle", ["customer_id"], unique=False)

    op.create_table(
        "otp_challenge",
        _uuid_pk(),
        sa.Column("phone_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("plate_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("vehicle_id", sa.Uuid(), nullable=True),
        sa.Column("code_hash", sa.CHAR(length=64), nullable=False),
        _ts("expires_at", nullable=False),
        sa.Column(
            "verify_attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("max_attempts", sa.SmallInteger(), nullable=False),
        _ts("consumed_at"),
        _ts("locked_at"),
        _ts("superseded_at"),
        sa.Column("request_ip", postgresql.INET(), nullable=True),
        _ts("created_at", nullable=False, default_now=True),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customer.id"], name=op.f("fk_otp_challenge_customer_id")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"], ["vehicle.id"], name=op.f("fk_otp_challenge_vehicle_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_otp_challenge")),
    )
    op.create_index(
        "ix_otp_challenge_lookup",
        "otp_challenge",
        ["phone_hash", "plate_hash", "created_at"],
        unique=False,
    )

    op.create_table(
        "refresh_token",
        _uuid_pk(),
        sa.Column("subject_type", _enum("subject_type", ("STAFF", "CUSTOMER")), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.CHAR(length=64), nullable=False),
        _ts("expires_at", nullable=False),
        _ts("last_used_at"),
        sa.Column("replaced_by_id", sa.Uuid(), nullable=True),
        _ts("revoked_at"),
        sa.Column("revoked_reason", _enum("revoked_reason", REVOCATION_REASONS), nullable=True),
        sa.Column("created_ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        _ts("created_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "(subject_type = 'STAFF' AND user_id IS NOT NULL "
            "AND customer_id IS NULL AND device_id IS NULL) "
            "OR (subject_type = 'CUSTOMER' AND customer_id IS NOT NULL "
            "AND device_id IS NOT NULL AND user_id IS NULL)",
            name=op.f("ck_refresh_token_subject"),
        ),
        sa.CheckConstraint(
            f"revoked_reason IN ({_in(REVOCATION_REASONS)})",
            name=op.f("ck_refresh_token_revoked_reason_enum"),
        ),
        sa.CheckConstraint(
            "subject_type IN ('STAFF', 'CUSTOMER')", name=op.f("ck_refresh_token_subject_type_enum")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customer.id"], name=op.f("fk_refresh_token_customer_id")
        ),
        sa.ForeignKeyConstraint(
            ["device_id"], ["customer_device.id"], name=op.f("fk_refresh_token_device_id")
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"], ["refresh_token.id"], name=op.f("fk_refresh_token_replaced_by_id")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["app_user.id"], name=op.f("fk_refresh_token_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_token")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_token_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_token_customer_id"), "refresh_token", ["customer_id"], unique=False
    )
    op.create_index(
        op.f("ix_refresh_token_family_id"), "refresh_token", ["family_id"], unique=False
    )
    op.create_index(op.f("ix_refresh_token_user_id"), "refresh_token", ["user_id"], unique=False)

    op.create_table(
        "repair_order",
        _uuid_pk(),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("reference", sa.String(length=20), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("current_status", _enum("current_status", ORDER_STATUSES), nullable=False),
        sa.Column(
            "payment_status",
            _enum("payment_status", PAYMENT_STATUSES),
            server_default="NON_REGLE",
            nullable=False,
        ),
        sa.Column("release_min", sa.Date(), nullable=True),
        sa.Column("release_max", sa.Date(), nullable=True),
        _ts("closed_at"),
        sa.Column("closed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("closure_reason", _enum("closure_reason", ("RESTITUE", "ANNULE")), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        _ts("created_at", nullable=False, default_now=True),
        _ts("updated_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "closure_reason IN ('RESTITUE', 'ANNULE')",
            name=op.f("ck_repair_order_closure_reason_enum"),
        ),
        sa.CheckConstraint(
            f"current_status IN ({_in(ORDER_STATUSES)})",
            name=op.f("ck_repair_order_current_status_enum"),
        ),
        sa.CheckConstraint(
            f"payment_status IN ({_in(PAYMENT_STATUSES)})",
            name=op.f("ck_repair_order_payment_status_enum"),
        ),
        sa.CheckConstraint(
            "(closed_at IS NULL) = (closure_reason IS NULL) "
            "AND (closed_at IS NULL) = (closed_by_user_id IS NULL)",
            name=op.f("ck_repair_order_closure_consistency"),
        ),
        sa.CheckConstraint(
            "(release_min IS NULL) = (release_max IS NULL)",
            name=op.f("ck_repair_order_release_window_pair"),
        ),
        sa.CheckConstraint(
            "release_min <= release_max", name=op.f("ck_repair_order_release_window_order")
        ),
        sa.ForeignKeyConstraint(
            ["closed_by_user_id"], ["app_user.id"], name=op.f("fk_repair_order_closed_by_user_id")
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_repair_order_created_by_user_id"),
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"], ["vehicle.id"], name=op.f("fk_repair_order_vehicle_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_repair_order")),
        sa.UniqueConstraint("reference", name=op.f("uq_repair_order_reference")),
    )
    op.create_index(
        "ix_repair_order_open_release_max",
        "repair_order",
        ["release_max"],
        unique=False,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_index(
        "ix_repair_order_open_status",
        "repair_order",
        ["current_status"],
        unique=False,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_index(
        op.f("ix_repair_order_vehicle_id"), "repair_order", ["vehicle_id"], unique=False
    )
    op.create_index(
        "uq_repair_order_vehicle_open",
        "repair_order",
        ["vehicle_id"],
        unique=True,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.execute(
        """
        CREATE TRIGGER trg_repair_order_closure_immutable
        BEFORE UPDATE ON repair_order
        FOR EACH ROW EXECUTE FUNCTION forbid_closed_order_mutation()
        """
    )

    op.create_table(
        "notification_log",
        _uuid_pk(),
        sa.Column("channel", _enum("channel", ("SMS", "PUSH")), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("template_key", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("repair_order_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_masked", sa.String(length=64), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "status",
            _enum("status", ("PENDING", "SENT", "DELIVERED", "FAILED", "UNREGISTERED")),
            nullable=False,
        ),
        sa.Column("provider_message_id", sa.String(length=128), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, default_now=True),
        _ts("sent_at"),
        _ts("updated_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "channel IN ('SMS', 'PUSH')", name=op.f("ck_notification_log_channel_enum")
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'SENT', 'DELIVERED', 'FAILED', 'UNREGISTERED')",
            name=op.f("ck_notification_log_status_enum"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customer.id"], name=op.f("fk_notification_log_customer_id")
        ),
        sa.ForeignKeyConstraint(
            ["device_id"], ["customer_device.id"], name=op.f("fk_notification_log_device_id")
        ),
        sa.ForeignKeyConstraint(
            ["repair_order_id"],
            ["repair_order.id"],
            name=op.f("fk_notification_log_repair_order_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_log")),
    )
    op.create_index(
        "ix_notification_log_customer",
        "notification_log",
        ["customer_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_notification_log_order",
        "notification_log",
        ["repair_order_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_notification_log_status_time",
        "notification_log",
        ["status", "created_at"],
        unique=False,
    )

    op.create_table(
        "otp_attempt",
        _uuid_pk(),
        sa.Column("kind", _enum("kind", ("SEND", "VERIFY")), nullable=False),
        sa.Column("phone_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("ip", postgresql.INET(), nullable=False),
        sa.Column("challenge_id", sa.Uuid(), nullable=True),
        sa.Column(
            "outcome",
            _enum(
                "outcome",
                (
                    "ISSUED",
                    "COOLDOWN",
                    "SUCCESS",
                    "WRONG_CODE",
                    "EXPIRED",
                    "LOCKED",
                    "NO_CHALLENGE",
                    "RATE_LIMITED",
                ),
            ),
            nullable=False,
        ),
        _ts("occurred_at", nullable=False, default_now=True),
        sa.CheckConstraint("kind IN ('SEND', 'VERIFY')", name=op.f("ck_otp_attempt_kind_enum")),
        sa.CheckConstraint(
            "outcome IN ('ISSUED', 'COOLDOWN', 'SUCCESS', 'WRONG_CODE', 'EXPIRED', "
            "'LOCKED', 'NO_CHALLENGE', 'RATE_LIMITED')",
            name=op.f("ck_otp_attempt_outcome_enum"),
        ),
        sa.ForeignKeyConstraint(
            ["challenge_id"], ["otp_challenge.id"], name=op.f("fk_otp_attempt_challenge_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_otp_attempt")),
    )
    op.create_index("ix_otp_attempt_ip", "otp_attempt", ["ip", "kind", "occurred_at"], unique=False)
    op.create_index(
        "ix_otp_attempt_phone", "otp_attempt", ["phone_hash", "kind", "occurred_at"], unique=False
    )

    op.create_table(
        "payment_status_history",
        _uuid_pk(),
        sa.Column("repair_order_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", _enum("from_status", PAYMENT_STATUSES), nullable=False),
        sa.Column("to_status", _enum("to_status", PAYMENT_STATUSES), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("author_user_id", sa.Uuid(), nullable=False),
        _ts("occurred_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            f"from_status IN ({_in(PAYMENT_STATUSES)})",
            name=op.f("ck_payment_status_history_from_status_enum"),
        ),
        sa.CheckConstraint(
            f"to_status IN ({_in(PAYMENT_STATUSES)})",
            name=op.f("ck_payment_status_history_to_status_enum"),
        ),
        sa.CheckConstraint(
            "from_status <> to_status", name=op.f("ck_payment_status_history_actual_change")
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["app_user.id"],
            name=op.f("fk_payment_status_history_author_user_id"),
        ),
        sa.ForeignKeyConstraint(
            ["repair_order_id"],
            ["repair_order.id"],
            name=op.f("fk_payment_status_history_repair_order_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_status_history")),
    )
    op.create_index(
        "ix_payment_status_history_order_time",
        "payment_status_history",
        ["repair_order_id", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "release_window_history",
        _uuid_pk(),
        sa.Column("repair_order_id", sa.Uuid(), nullable=False),
        sa.Column("min_before", sa.Date(), nullable=True),
        sa.Column("max_before", sa.Date(), nullable=True),
        sa.Column("min_after", sa.Date(), nullable=False),
        sa.Column("max_after", sa.Date(), nullable=False),
        sa.Column("author_user_id", sa.Uuid(), nullable=False),
        _ts("occurred_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "min_after <= max_after", name=op.f("ck_release_window_history_after_order")
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["app_user.id"],
            name=op.f("fk_release_window_history_author_user_id"),
        ),
        sa.ForeignKeyConstraint(
            ["repair_order_id"],
            ["repair_order.id"],
            name=op.f("fk_release_window_history_repair_order_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_release_window_history")),
    )
    op.create_index(
        "ix_release_window_history_order_time",
        "release_window_history",
        ["repair_order_id", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "repair_order_step",
        _uuid_pk(),
        sa.Column("repair_order_id", sa.Uuid(), nullable=False),
        sa.Column("step", _enum("step", ORDER_STATUSES), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("is_conditional", sa.Boolean(), nullable=False),
        sa.Column("applicable", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        _ts("updated_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            f"step IN ({_in(ORDER_STATUSES)})", name=op.f("ck_repair_order_step_step_enum")
        ),
        sa.CheckConstraint(
            "is_conditional OR applicable",
            name=op.f("ck_repair_order_step_mandatory_step_applicable"),
        ),
        sa.CheckConstraint(
            "position BETWEEN 1 AND 9", name=op.f("ck_repair_order_step_position_range")
        ),
        sa.ForeignKeyConstraint(
            ["repair_order_id"],
            ["repair_order.id"],
            name=op.f("fk_repair_order_step_repair_order_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_repair_order_step")),
        sa.UniqueConstraint("repair_order_id", "position", name="uq_repair_order_step_position"),
        sa.UniqueConstraint("repair_order_id", "step", name="uq_repair_order_step_step"),
    )

    op.create_table(
        "status_history",
        _uuid_pk(),
        sa.Column("repair_order_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", _enum("from_status", ORDER_STATUSES), nullable=True),
        sa.Column("to_status", _enum("to_status", ORDER_STATUSES), nullable=False),
        sa.Column(
            "transition_type",
            _enum(
                "transition_type",
                ("CREATION", "PROGRESSION", "CORRECTION_ADMIN", "CLOTURE", "ANNULATION"),
            ),
            nullable=False,
        ),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("author_user_id", sa.Uuid(), nullable=False),
        _ts("occurred_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            f"from_status IN ({_in(ORDER_STATUSES)})",
            name=op.f("ck_status_history_from_status_enum"),
        ),
        sa.CheckConstraint(
            f"to_status IN ({_in(ORDER_STATUSES)})", name=op.f("ck_status_history_to_status_enum")
        ),
        sa.CheckConstraint(
            "transition_type IN ('CREATION', 'PROGRESSION', 'CORRECTION_ADMIN', "
            "'CLOTURE', 'ANNULATION')",
            name=op.f("ck_status_history_transition_type_enum"),
        ),
        sa.CheckConstraint(
            "transition_type NOT IN ('CORRECTION_ADMIN', 'ANNULATION') "
            "OR length(btrim(comment)) >= 1",
            name=op.f("ck_status_history_comment_required"),
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"], ["app_user.id"], name=op.f("fk_status_history_author_user_id")
        ),
        sa.ForeignKeyConstraint(
            ["repair_order_id"],
            ["repair_order.id"],
            name=op.f("fk_status_history_repair_order_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_history")),
    )
    op.create_index(
        "ix_status_history_order_time",
        "status_history",
        ["repair_order_id", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "step_applicability_history",
        _uuid_pk(),
        sa.Column("repair_order_id", sa.Uuid(), nullable=False),
        sa.Column("step", _enum("step", ORDER_STATUSES), nullable=False),
        sa.Column("applicable_before", sa.Boolean(), nullable=False),
        sa.Column("applicable_after", sa.Boolean(), nullable=False),
        sa.Column("phase", _enum("phase", ("DIAGNOSTIC", "CORRECTION_ADMIN")), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("author_user_id", sa.Uuid(), nullable=False),
        _ts("occurred_at", nullable=False, default_now=True),
        sa.CheckConstraint(
            "phase <> 'CORRECTION_ADMIN' OR length(btrim(comment)) >= 1",
            name=op.f("ck_step_applicability_history_comment_required"),
        ),
        sa.CheckConstraint(
            "phase IN ('DIAGNOSTIC', 'CORRECTION_ADMIN')",
            name=op.f("ck_step_applicability_history_phase_enum"),
        ),
        sa.CheckConstraint(
            f"step IN ({_in(ORDER_STATUSES)})",
            name=op.f("ck_step_applicability_history_step_enum"),
        ),
        sa.CheckConstraint(
            "applicable_before <> applicable_after",
            name=op.f("ck_step_applicability_history_actual_change"),
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["app_user.id"],
            name=op.f("fk_step_applicability_history_author_user_id"),
        ),
        sa.ForeignKeyConstraint(
            ["repair_order_id"],
            ["repair_order.id"],
            name=op.f("fk_step_applicability_history_repair_order_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_step_applicability_history")),
    )
    op.create_index(
        "ix_step_applicability_history_order_time",
        "step_applicability_history",
        ["repair_order_id", "occurred_at"],
        unique=False,
    )

    # --- Triggers append-only (SPECS §4.1, D-06) ----------------------------------------------
    for table in HISTORY_TRIGGER_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_append_only
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION forbid_history_mutation()
            """
        )

    # --- Privilèges du rôle applicatif (SPECS §4.5) --------------------------------------------
    op.execute(f'GRANT USAGE ON SCHEMA public TO "{role_name}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON {", ".join(MUTABLE_TABLES)} TO "{role_name}"')
    op.execute(f'GRANT SELECT, INSERT ON {", ".join(APPEND_ONLY_TABLES)} TO "{role_name}"')


def downgrade() -> None:
    role_name, _ = _app_role()
    op.execute(f'REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM "{role_name}"')
    op.execute(f'REVOKE USAGE ON SCHEMA public FROM "{role_name}"')
    # Le rôle lui-même est conservé : il est partagé par toutes les bases du cluster.

    op.drop_index(
        "ix_step_applicability_history_order_time", table_name="step_applicability_history"
    )
    op.drop_table("step_applicability_history")
    op.drop_index("ix_status_history_order_time", table_name="status_history")
    op.drop_table("status_history")
    op.drop_table("repair_order_step")
    op.drop_index("ix_release_window_history_order_time", table_name="release_window_history")
    op.drop_table("release_window_history")
    op.drop_index("ix_payment_status_history_order_time", table_name="payment_status_history")
    op.drop_table("payment_status_history")
    op.drop_index("ix_otp_attempt_phone", table_name="otp_attempt")
    op.drop_index("ix_otp_attempt_ip", table_name="otp_attempt")
    op.drop_table("otp_attempt")
    op.drop_index("ix_notification_log_status_time", table_name="notification_log")
    op.drop_index("ix_notification_log_order", table_name="notification_log")
    op.drop_index("ix_notification_log_customer", table_name="notification_log")
    op.drop_table("notification_log")
    op.drop_index(
        "uq_repair_order_vehicle_open",
        table_name="repair_order",
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.drop_index(op.f("ix_repair_order_vehicle_id"), table_name="repair_order")
    op.drop_index(
        "ix_repair_order_open_status",
        table_name="repair_order",
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.drop_index(
        "ix_repair_order_open_release_max",
        table_name="repair_order",
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.drop_table("repair_order")
    op.drop_index(op.f("ix_refresh_token_user_id"), table_name="refresh_token")
    op.drop_index(op.f("ix_refresh_token_family_id"), table_name="refresh_token")
    op.drop_index(op.f("ix_refresh_token_customer_id"), table_name="refresh_token")
    op.drop_table("refresh_token")
    op.drop_index("ix_otp_challenge_lookup", table_name="otp_challenge")
    op.drop_table("otp_challenge")
    op.drop_index(op.f("ix_vehicle_customer_id"), table_name="vehicle")
    op.drop_table("vehicle")
    op.drop_index(
        "uq_customer_device_push_token_active",
        table_name="customer_device",
        postgresql_where=sa.text("push_token IS NOT NULL AND revoked_at IS NULL"),
    )
    op.drop_index(op.f("ix_customer_device_customer_id"), table_name="customer_device")
    op.drop_table("customer_device")
    op.execute("DROP INDEX IF EXISTS ix_customer_name_trgm")
    op.drop_index(op.f("ix_customer_phone_hash"), table_name="customer")
    op.drop_table("customer")
    op.drop_index("ix_staff_login_attempt_user", table_name="staff_login_attempt")
    op.drop_index("ix_staff_login_attempt_ip", table_name="staff_login_attempt")
    op.drop_table("staff_login_attempt")
    op.drop_table("reference_sequence")
    op.drop_index("ix_app_user_status", table_name="app_user")
    op.drop_table("app_user")

    op.execute("DROP FUNCTION IF EXISTS forbid_closed_order_mutation()")
    op.execute("DROP FUNCTION IF EXISTS forbid_history_mutation()")
    op.execute("DROP FUNCTION IF EXISTS immutable_unaccent(text)")
