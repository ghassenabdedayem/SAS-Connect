"""Fournisseur de clés (SPECS §10.1)."""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol


class KeyPurpose(StrEnum):
    PII_ENCRYPTION = "PII_ENCRYPTION"  # 32 octets, AES-256-GCM
    LOOKUP_PEPPER = "LOOKUP_PEPPER"  # >= 32 octets
    OTP_PEPPER = "OTP_PEPPER"  # >= 32 octets
    JWT_SIGNING = "JWT_SIGNING"  # >= 32 octets


class KeyProvider(Protocol):
    def get_key(self, purpose: KeyPurpose) -> bytes:
        """Appelé une fois par usage au démarrage ; le résultat reste en mémoire du processus."""
        ...
