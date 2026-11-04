"""Énumérations — valeurs exactes stockées en base (SPECS.md §5).

Règle D-03 : énumérations métier en français (valeurs fixées par le prompt), énumérations
techniques en anglais. Le nom de chaque membre est égal à sa valeur.
"""

from __future__ import annotations

from enum import StrEnum

# --- Métier ---------------------------------------------------------------------------------


class OrderStatus(StrEnum):
    DIAGNOSTIC = "DIAGNOSTIC"
    DEVIS = "DEVIS"
    COMMANDE_PIECES = "COMMANDE_PIECES"
    TOLERIE = "TOLERIE"
    PEINTURE = "PEINTURE"
    MECANIQUE_ELECTRIQUE = "MECANIQUE_ELECTRIQUE"
    CONTROLE_QUALITE = "CONTROLE_QUALITE"
    LAVAGE = "LAVAGE"
    PRETE = "PRETE"


class PaymentStatus(StrEnum):
    NON_REGLE = "NON_REGLE"
    ACOMPTE_VERSE = "ACOMPTE_VERSE"
    REGLE = "REGLE"


PAYMENT_ORDER: dict[PaymentStatus, int] = {
    PaymentStatus.NON_REGLE: 0,
    PaymentStatus.ACOMPTE_VERSE: 1,
    PaymentStatus.REGLE: 2,
}


class Role(StrEnum):
    CLIENT = "CLIENT"
    AGENT = "AGENT"
    SUPER_ADMIN = "SUPER_ADMIN"


STAFF_ROLES: frozenset[Role] = frozenset({Role.AGENT, Role.SUPER_ADMIN})


class UserStatus(StrEnum):
    EN_ATTENTE_VALIDATION = "EN_ATTENTE_VALIDATION"
    ACTIF = "ACTIF"
    DESACTIVE = "DESACTIVE"


class TransitionType(StrEnum):
    CREATION = "CREATION"
    PROGRESSION = "PROGRESSION"
    CORRECTION_ADMIN = "CORRECTION_ADMIN"
    CLOTURE = "CLOTURE"
    ANNULATION = "ANNULATION"


class ClosureReason(StrEnum):
    RESTITUE = "RESTITUE"
    ANNULE = "ANNULE"


class ApplicabilityPhase(StrEnum):
    DIAGNOSTIC = "DIAGNOSTIC"
    CORRECTION_ADMIN = "CORRECTION_ADMIN"


# --- Technique ------------------------------------------------------------------------------


class RevocationReason(StrEnum):
    LOGOUT = "LOGOUT"
    ROTATION = "ROTATION"
    TOKEN_REUSE = "TOKEN_REUSE"
    ADMIN_RESET = "ADMIN_RESET"
    USER_DEACTIVATED = "USER_DEACTIVATED"


class OtpKind(StrEnum):
    SEND = "SEND"
    VERIFY = "VERIFY"


class OtpOutcome(StrEnum):
    # SEND
    ISSUED = "ISSUED"
    COOLDOWN = "COOLDOWN"
    # VERIFY
    SUCCESS = "SUCCESS"
    WRONG_CODE = "WRONG_CODE"
    EXPIRED = "EXPIRED"
    LOCKED = "LOCKED"
    NO_CHALLENGE = "NO_CHALLENGE"
    # les deux
    RATE_LIMITED = "RATE_LIMITED"


class StaffLoginOutcome(StrEnum):
    SUCCESS = "SUCCESS"
    BAD_CREDENTIALS = "BAD_CREDENTIALS"
    NOT_ACTIVE = "NOT_ACTIVE"
    RATE_LIMITED = "RATE_LIMITED"
    # Écart signalé (PROGRESS.md) : SPECS §4.3 ne prévoit pas cette valeur ; elle est nécessaire
    # pour appliquer STAFF_REGISTER_LIMIT_PER_IP_24H (SPECS §8.4) sans table supplémentaire.
    REGISTERED = "REGISTERED"


class CustomerLoginOutcome(StrEnum):
    """Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de
    l'OTP de SPECS §7.3/§8.2 (aucune passerelle SMS retenue pour le démarrage), décision du
    propriétaire du projet."""

    SUCCESS = "SUCCESS"
    BAD_CREDENTIALS = "BAD_CREDENTIALS"
    RATE_LIMITED = "RATE_LIMITED"


class NotificationStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    UNREGISTERED = "UNREGISTERED"


class NotificationChannel(StrEnum):
    SMS = "SMS"
    PUSH = "PUSH"


class DevicePlatform(StrEnum):
    IOS = "IOS"
    ANDROID = "ANDROID"


class PushDisabledReason(StrEnum):
    DEVICE_NOT_REGISTERED = "DEVICE_NOT_REGISTERED"
    INVALID_TOKEN = "INVALID_TOKEN"


class SubjectType(StrEnum):
    STAFF = "STAFF"
    CUSTOMER = "CUSTOMER"


class StepState(StrEnum):
    """Calculé, jamais stocké (SPECS §5.12)."""

    DONE = "DONE"
    CURRENT = "CURRENT"
    UPCOMING = "UPCOMING"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class NotificationTemplate(StrEnum):
    ORDER_CREATED = "ORDER_CREATED"
    STATUS_CHANGED = "STATUS_CHANGED"
    ORDER_READY = "ORDER_READY"
    RELEASE_WINDOW_CHANGED = "RELEASE_WINDOW_CHANGED"
    ORDER_CLOSED = "ORDER_CLOSED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    OTP_CODE = "OTP_CODE"
