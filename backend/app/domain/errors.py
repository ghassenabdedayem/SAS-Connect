"""Erreurs métier. Chaque erreur porte un ``code`` stable de SPECS.md §7.8 ; la couche API en
déduit le statut HTTP. Le domaine ne connaît pas HTTP."""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    code: str = "DOMAIN_ERROR"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        if code is not None:
            self.code = code
        self.details = details
        super().__init__(message or self.code)


class WorkflowError(DomainError):
    """Transition refusée par la machine à états (SPECS §6)."""


class NormalizationError(DomainError):
    """Saisie non normalisable (SPECS §9.1, §9.2). Toujours mappée en 422 ``VALIDATION_ERROR``."""

    code = "VALIDATION_ERROR"

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(
            f"{field}: {reason}", details={"errors": [{"field": field, "reason": reason}]}
        )
        self.field = field
        self.reason = reason


class PiiDecryptionError(DomainError):
    """Déchiffrement impossible (clé absente ou incorrecte). Jamais de repli silencieux."""

    code = "INTERNAL_ERROR"
