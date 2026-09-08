"""Normalisation des immatriculations et des téléphones (SPECS.md §9.1, §9.2) et masques de
journalisation (§8.5). Module pur.

Aucune expression régulière de validation stricte sur la plaque : seule règle, 2 à 20 caractères
et au moins un chiffre après normalisation. La normalisation ne réordonne pas les groupes.
"""

from __future__ import annotations

import re
import unicodedata

from app.domain.errors import NormalizationError

# Chiffres arabes-indiens (U+0660–U+0669) et arabes-indiens étendus (U+06F0–U+06F9) → ASCII.
_DIGIT_MAP: dict[int, str] = {
    **{0x0660 + i: str(i) for i in range(10)},
    **{0x06F0 + i: str(i) for i in range(10)},
}
# Tatweel et diacritiques arabes (harakat).
_ARABIC_MARKS = re.compile(r"[ـً-ْ]")
TUNIS_WORD = "تونس"
_TUN_TOKEN = re.compile(r"TUN")
# Tout ce qui n'est ni [A-Z0-9] ni une lettre arabe (U+0621–U+064A) est supprimé.
_PLATE_KEEP = re.compile(r"[^A-Z0-9ء-ي]")
_HAS_DIGIT = re.compile(r"[0-9]")

PLATE_MIN_LENGTH = 2
PLATE_MAX_LENGTH = 20

_PHONE_SEPARATORS = re.compile(r"[\s.\-()  ]")
_E164 = re.compile(r"^\+[1-9][0-9]{6,14}$")
_LOCAL_8_DIGITS = re.compile(r"^[0-9]{8}$")
_TN_WITHOUT_PLUS = re.compile(r"^216[0-9]{8}$")
TUNISIA_PREFIX = "+216"


def normalize_plate(raw: str) -> str:
    """Forme canonique d'une immatriculation, pour comparaison et hash uniquement.

    Étapes (SPECS §9.1) : NFKC + trim ; chiffres arabes → ASCII ; suppression tatweel et
    diacritiques ; majuscules latines ; ``تونس`` → ``TU`` ; ``TUN`` → ``TU`` [Q-08] ;
    suppression de tout séparateur ; contrôle de longueur et présence d'un chiffre.
    """
    value = unicodedata.normalize("NFKC", raw or "").strip()
    value = value.translate(_DIGIT_MAP)
    value = _ARABIC_MARKS.sub("", value)
    value = value.upper()
    value = value.replace(TUNIS_WORD, "TU")
    value = _TUN_TOKEN.sub("TU", value)
    value = _PLATE_KEEP.sub("", value)
    if not (PLATE_MIN_LENGTH <= len(value) <= PLATE_MAX_LENGTH):
        raise NormalizationError("plate", "plate must contain 2 to 20 significant characters")
    if not _HAS_DIGIT.search(value):
        raise NormalizationError("plate", "plate must contain at least one digit")
    return value


def normalize_phone(raw: str) -> str:
    """Numéro au format E.164 (SPECS §9.2). Accepte les saisies locales à 8 chiffres."""
    value = unicodedata.normalize("NFKC", raw or "").strip()
    value = value.translate(_DIGIT_MAP)
    value = _PHONE_SEPARATORS.sub("", value)
    if value.startswith("00"):
        value = "+" + value[2:]
    if _LOCAL_8_DIGITS.match(value):
        value = TUNISIA_PREFIX + value
    elif _TN_WITHOUT_PLUS.match(value):
        value = "+" + value
    if not _E164.match(value):
        raise NormalizationError("phone", "phone must be a valid E.164 number or 8 local digits")
    return value


def mask_phone(phone_e164: str) -> str:
    """``+21620123456`` → ``+216*****456`` : indicatif (3 chiffres), astérisques, 3 derniers."""
    if not phone_e164:
        return "***"
    digits = phone_e164.lstrip("+")
    if len(digits) <= 6:
        return "+" + "*" * len(digits)
    head, tail = digits[:3], digits[-3:]
    return f"+{head}{'*' * (len(digits) - 6)}{tail}"


def mask_plate(plate: str) -> str:
    """Deux premiers caractères significatifs puis ``***``."""
    compact = "".join(ch for ch in (plate or "") if not ch.isspace())
    if not compact:
        return "***"
    return f"{compact[:2]}***"
