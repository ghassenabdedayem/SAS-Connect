"""Schémas d'authentification staff et client (SPECS §7.3, §7.4)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.schemas.common import AuthorRef
from app.domain.enums import DevicePlatform, Role, UserStatus

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")


# --- Staff -------------------------------------------------------------------------------------


class StaffRegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)

    @field_validator("username")
    @classmethod
    def _normalize_username(cls, value: str) -> str:
        lowered = value.strip().lower()
        if not USERNAME_RE.match(lowered):
            raise ValueError("username must match ^[a-z0-9][a-z0-9._-]{2,31}$")
        return lowered

    @field_validator("full_name")
    @classmethod
    def _strip_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("full_name is too short")
        return cleaned


class StaffLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.strip().lower()


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    full_name: str
    role: Role
    status: UserStatus
    validated_at: datetime | None
    validated_by: AuthorRef | None
    deactivated_at: datetime | None
    last_login_at: datetime | None
    created_at: datetime


class StaffRegisterOut(BaseModel):
    id: uuid.UUID
    username: str
    status: UserStatus


class StaffTokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserView


# --- Client ------------------------------------------------------------------------------------


class OtpRequestIn(BaseModel):
    plate: str = Field(min_length=1, max_length=20)
    phone: str = Field(min_length=1, max_length=32)


class DeviceIn(BaseModel):
    platform: DevicePlatform
    device_name: str | None = Field(default=None, max_length=80)
    push_token: str | None = Field(default=None, max_length=255)


class OtpVerifyIn(OtpRequestIn):
    code: str = Field(pattern=r"^[0-9]{4,8}$")
    device: DeviceIn


# Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP de
# SPECS §7.3/§8.2 (aucune passerelle SMS retenue pour le démarrage), décision du propriétaire.
class CustomerPasswordLoginIn(OtpRequestIn):
    password: str = Field(min_length=1, max_length=128)
    device: DeviceIn


class CustomerRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    first_name: str
    last_name: str
    preferred_language: str


class CustomerTokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_token: str
    device_id: uuid.UUID
    customer: CustomerRef


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=256)


class DeviceUpdateIn(BaseModel):
    push_token: str | None = Field(default=None, max_length=255)
    device_name: str | None = Field(default=None, max_length=80)


class DevOtpOut(BaseModel):
    phone: str
    code: str
    issued_at: datetime
    expires_at: datetime
