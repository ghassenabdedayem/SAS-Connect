"""Hachage des mots de passe (Argon2id) et jetons d'accès JWT (SPECS §8.1, §8.3)."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Literal

import jwt
from argon2 import PasswordHasher as _Argon2Hasher
from argon2 import Type as _Argon2Type
from argon2 import exceptions as argon2_exceptions

from app.core.config import Settings
from app.domain.enums import Role

TokenType = Literal["staff", "customer"]
JWT_ALGORITHM = "HS256"


class TokenError(Exception):
    """Jeton absent, invalide, expiré ou de mauvais type."""


class PasswordHasher:
    def __init__(self, *, time_cost: int, memory_kib: int, parallelism: int) -> None:
        self._hasher = _Argon2Hasher(
            time_cost=time_cost,
            memory_cost=memory_kib,
            parallelism=parallelism,
            hash_len=32,
            salt_len=16,
            type=_Argon2Type.ID,
        )
        # Hash factice vérifié quand le compte n'existe pas : temps de réponse constant.
        self._dummy_hash = self._hasher.hash(secrets.token_urlsafe(24))

    @classmethod
    def from_settings(cls, settings: Settings) -> PasswordHasher:
        return cls(
            time_cost=settings.argon2_time_cost,
            memory_kib=settings.argon2_memory_kib,
            parallelism=settings.argon2_parallelism,
        )

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str | None, password: str) -> bool:
        """Renvoie ``False`` sans distinguer « compte inconnu » de « mot de passe faux »."""
        candidate = password_hash or self._dummy_hash
        try:
            self._hasher.verify(candidate, password)
        except (
            argon2_exceptions.VerifyMismatchError,
            argon2_exceptions.VerificationError,
            argon2_exceptions.InvalidHashError,
        ):
            return False
        return password_hash is not None

    def needs_rehash(self, password_hash: str) -> bool:
        return self._hasher.check_needs_rehash(password_hash)


@lru_cache(maxsize=4)
def _cached_hasher(time_cost: int, memory_kib: int, parallelism: int) -> PasswordHasher:
    return PasswordHasher(time_cost=time_cost, memory_kib=memory_kib, parallelism=parallelism)


def get_password_hasher(settings: Settings) -> PasswordHasher:
    """Un hacheur par jeu de paramètres, construit une seule fois (le hash factice coûte
    ~100 ms)."""
    return _cached_hasher(
        settings.argon2_time_cost, settings.argon2_memory_kib, settings.argon2_parallelism
    )


@dataclass(frozen=True)
class AccessClaims:
    subject: uuid.UUID
    typ: TokenType
    role: Role
    device_id: uuid.UUID | None
    jti: str
    expires_at: datetime


class TokenCodec:
    def __init__(self, key: bytes, issuer: str) -> None:
        self._key = key
        self._issuer = issuer

    def issue(
        self,
        *,
        subject: uuid.UUID,
        typ: TokenType,
        role: Role,
        ttl_seconds: int,
        device_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> tuple[str, int]:
        issued_at = now or datetime.now(UTC)
        payload: dict[str, object] = {
            "iss": self._issuer,
            "sub": str(subject),
            "typ": typ,
            "role": role.value,
            "iat": int(issued_at.timestamp()),
            "exp": int((issued_at + timedelta(seconds=ttl_seconds)).timestamp()),
            "jti": uuid.uuid4().hex,
        }
        if device_id is not None:
            payload["did"] = str(device_id)
        token = jwt.encode(payload, self._key, algorithm=JWT_ALGORITHM)
        return token, ttl_seconds

    def decode(self, token: str, expected_typ: TokenType) -> AccessClaims:
        try:
            payload = jwt.decode(
                token,
                self._key,
                algorithms=[JWT_ALGORITHM],
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "jti", "iss"]},
            )
        except jwt.PyJWTError as exc:
            raise TokenError("invalid or expired token") from exc
        if payload.get("typ") != expected_typ:
            raise TokenError("wrong token type")
        try:
            role = Role(payload["role"])
            subject = uuid.UUID(payload["sub"])
            device_id = uuid.UUID(payload["did"]) if payload.get("did") else None
        except (KeyError, ValueError) as exc:
            raise TokenError("malformed token claims") from exc
        return AccessClaims(
            subject=subject,
            typ=expected_typ,
            role=role,
            device_id=device_id,
            jti=str(payload["jti"]),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=UTC),
        )
