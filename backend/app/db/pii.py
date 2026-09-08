"""Contexte de chiffrement des données personnelles (SPECS §9.3, §9.4).

Configuré une fois au démarrage à partir du :class:`KeyProvider` ; utilisé par les propriétés
``Customer.phone`` et ``Vehicle.plate``. Aucune autre partie du code ne manipule les colonnes
``*_encrypted`` / ``*_hash``.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.crypto import (
    AAD_CUSTOMER_PHONE,
    AAD_VEHICLE_PLATE,
    FieldCipher,
    phone_index,
    plate_index,
)
from app.domain.normalization import normalize_phone, normalize_plate


@dataclass(frozen=True)
class PiiContext:
    cipher: FieldCipher
    lookup_pepper: bytes

    def encrypt_phone(self, raw: str) -> tuple[str, str]:
        """Téléphone **normalisé** chiffré + hash de recherche."""
        normalized = normalize_phone(raw)
        return self.cipher.encrypt(normalized, AAD_CUSTOMER_PHONE), self.phone_hash(normalized)

    def encrypt_plate(self, raw: str) -> tuple[str, str]:
        """Saisie d'origine (trim) chiffrée + hash de la forme normalisée."""
        normalized = normalize_plate(raw)
        original = raw.strip()
        return self.cipher.encrypt(original, AAD_VEHICLE_PLATE), self.plate_hash(normalized)

    def decrypt_phone(self, token: str) -> str:
        return self.cipher.decrypt(token, AAD_CUSTOMER_PHONE)

    def decrypt_plate(self, token: str) -> str:
        return self.cipher.decrypt(token, AAD_VEHICLE_PLATE)

    def phone_hash(self, normalized_phone: str) -> str:
        return phone_index(self.lookup_pepper, normalized_phone)

    def plate_hash(self, normalized_plate: str) -> str:
        return plate_index(self.lookup_pepper, normalized_plate)

    def phone_hash_from_raw(self, raw: str) -> str:
        return self.phone_hash(normalize_phone(raw))

    def plate_hash_from_raw(self, raw: str) -> str:
        return self.plate_hash(normalize_plate(raw))


_context: PiiContext | None = None


def configure_pii(cipher: FieldCipher, lookup_pepper: bytes) -> PiiContext:
    global _context
    _context = PiiContext(cipher=cipher, lookup_pepper=lookup_pepper)
    return _context


def reset_pii() -> None:
    global _context
    _context = None


def pii() -> PiiContext:
    if _context is None:
        raise RuntimeError("PII context is not configured (call configure_pii at startup)")
    return _context
