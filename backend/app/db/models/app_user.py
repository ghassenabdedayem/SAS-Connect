"""Table ``app_user`` (SPECS §4.3) : agents et super admins. Le client n'est pas un app_user."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    Base,
    created_at_column,
    enum_check,
    enum_type,
    fk,
    updated_at_column,
    uuid_pk,
)
from app.domain.enums import Role, UserStatus

USERNAME_PATTERN = r"^[a-z0-9][a-z0-9._-]{2,31}$"


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = uuid_pk()
    username: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[Role] = mapped_column(enum_type(Role, "role"), nullable=False)
    status: Mapped[UserStatus] = mapped_column(enum_type(UserStatus, "status"), nullable=False)
    validated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(fk("app_user.id"))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(fk("app_user.id"))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        CheckConstraint(f"username ~ '{USERNAME_PATTERN}'", name="username_format"),
        enum_check("role", values=[Role.AGENT.value, Role.SUPER_ADMIN.value]),
        enum_check("status", UserStatus),
        CheckConstraint(
            "(validated_at IS NULL) = (validated_by_user_id IS NULL)", name="validation_pair"
        ),
        Index("ix_app_user_status", "status"),
    )
