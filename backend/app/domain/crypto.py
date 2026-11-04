"""Primitives cryptographiques (SPECS.md §9.3, §9.4). Module pur.

Deux mécanismes à ne jamais confondre :
- **chiffrement réversible** (AES-256-GCM) pour téléphone et plaque : :class:`FieldCipher` ;
- **hash déterministe à pepper** (HMAC-SHA256) pour retrouver une fiche sans déchiffrer :
  :func:`blind_index` ; et hash à sens unique du code OTP : :func:`hash_otp`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.domain.errors import PiiDecryptionError

KEY_VERSION = "v1"
NONCE_BYTES = 12
AES_KEY_BYTES = 32
MIN_PEPPER_BYTES = 32

AAD_CUSTOMER_PHONE = "customer.phone"
AAD_VEHICLE_PLATE = "vehicle.plate"

DOMAIN_PHONE = "phone"
DOMAIN_PLATE = "plate"
_BLIND_INDEX_PREFIX = "sasconnect:{domain}:v1:"


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


class FieldCipher:
    """AES-256-GCM avec nonce aléatoire et AAD ``table.colonne``.

    Format stocké : ``v1.<base64url(nonce)>.<base64url(ciphertext‖tag)>``.
    """

    def __init__(self, key: bytes) -> None:
        if len(key) != AES_KEY_BYTES:
            raise ValueError(f"AES-256-GCM key must be {AES_KEY_BYTES} bytes")
        self._aead = AESGCM(key)

    def encrypt(self, plaintext: str, aad: str) -> str:
        nonce = os.urandom(NONCE_BYTES)
        ciphertext = self._aead.encrypt(nonce, plaintext.encode("utf-8"), aad.encode("utf-8"))
        return f"{KEY_VERSION}.{_b64url_encode(nonce)}.{_b64url_encode(ciphertext)}"

    def decrypt(self, token: str, aad: str) -> str:
        try:
            version, nonce_b64, ciphertext_b64 = token.split(".", 2)
            if version != KEY_VERSION:
                raise PiiDecryptionError(f"unsupported key version {version!r}")
            nonce = _b64url_decode(nonce_b64)
            ciphertext = _b64url_decode(ciphertext_b64)
            plaintext = self._aead.decrypt(nonce, ciphertext, aad.encode("utf-8"))
        except PiiDecryptionError:
            raise
        except (ValueError, InvalidTag) as exc:
            raise PiiDecryptionError("PII decryption failed") from exc
        return plaintext.decode("utf-8")


def blind_index(pepper: bytes, domain: str, normalized_value: str) -> str:
    """HMAC-SHA256 hexadécimal (64 caractères) d'une valeur **déjà normalisée**."""
    if len(pepper) < MIN_PEPPER_BYTES:
        raise ValueError(f"pepper must be at least {MIN_PEPPER_BYTES} bytes")
    message = (_BLIND_INDEX_PREFIX.format(domain=domain) + normalized_value).encode("utf-8")
    return hmac.new(pepper, message, hashlib.sha256).hexdigest()


def phone_index(pepper: bytes, normalized_phone: str) -> str:
    return blind_index(pepper, DOMAIN_PHONE, normalized_phone)


def plate_index(pepper: bytes, normalized_plate: str) -> str:
    return blind_index(pepper, DOMAIN_PLATE, normalized_plate)


def generate_otp_code(length: int) -> str:
    """Code numérique à ``length`` chiffres, tirage cryptographique, zéros de tête conservés."""
    if not 4 <= length <= 8:
        raise ValueError("OTP length must be between 4 and 8")
    return str(secrets.randbelow(10**length)).zfill(length)


# Alphabet sans caractères ambigus (0/O, 1/I/l) : le mot de passe est lu à voix haute ou recopié
# par le client depuis l'écran de l'agent.
_TEMP_PASSWORD_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"


def generate_temporary_password(length: int = 10) -> str:
    """Mot de passe client temporaire, tirage cryptographique (écart signalé, PROGRESS.md :
    authentification client par mot de passe, en plus de l'OTP de SPECS §7.3/§8.2)."""
    return "".join(secrets.choice(_TEMP_PASSWORD_ALPHABET) for _ in range(length))


def hash_otp(pepper: bytes, challenge_id: UUID, code: str) -> str:
    """Hash à sens unique du code, lié au challenge (SPECS §9.4)."""
    if len(pepper) < MIN_PEPPER_BYTES:
        raise ValueError(f"pepper must be at least {MIN_PEPPER_BYTES} bytes")
    message = f"{challenge_id}:{code}".encode()
    return hmac.new(pepper, message, hashlib.sha256).hexdigest()


def verify_otp(pepper: bytes, challenge_id: UUID, code: str, expected_hash: str) -> bool:
    """Comparaison en temps constant."""
    return hmac.compare_digest(hash_otp(pepper, challenge_id, code), expected_hash)


def generate_refresh_token() -> str:
    """32 octets aléatoires, base64url (43 caractères)."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    """SHA-256 hexadécimal ; l'entropie du jeton rend le pepper inutile (SPECS §9.4)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
