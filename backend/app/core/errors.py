"""Erreur applicative portant un code stable de SPECS §7.8, levée par les services et les
dépendances ; la couche API la transforme en réponse HTTP (``app.api.errors``)."""

from __future__ import annotations

from typing import Any

ERROR_STATUS: dict[str, int] = {
    "BAD_REQUEST": 400,
    "UNAUTHENTICATED": 401,
    "ACCOUNT_NOT_ACTIVE": 401,
    "INVALID_CREDENTIALS": 401,
    "INVALID_OR_EXPIRED_CODE": 401,
    "INVALID_REFRESH_TOKEN": 401,
    "FORBIDDEN": 403,
    "APPLICABILITY_LOCKED": 403,
    "MODULE_DISABLED": 403,
    "NOT_FOUND": 404,
    "STALE_STATE": 409,
    "ORDER_CLOSED": 409,
    "ALREADY_AT_LAST_STEP": 409,
    "INVALID_TRANSITION": 409,
    "SAME_STATUS": 409,
    "STEP_NOT_APPLICABLE": 409,
    "STEP_NOT_CONDITIONAL": 409,
    "STEP_ALREADY_REACHED": 409,
    "NO_CHANGE": 409,
    "VEHICLE_HAS_OPEN_ORDER": 409,
    "DUPLICATE_PLATE": 409,
    "USERNAME_TAKEN": 409,
    "INVALID_USER_STATUS": 409,
    "CANNOT_DEACTIVATE_SELF": 409,
    "VALIDATION_ERROR": 422,
    "COMMENT_REQUIRED": 422,
    "RATE_LIMITED": 429,
    "INTERNAL_ERROR": 500,
    "SERVICE_UNAVAILABLE": 503,
}


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        status: int | None = None,
    ) -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code.replace("_", " ").lower()
        self.details = details
        self.headers = headers
        self.status = status or ERROR_STATUS.get(code, 500)


def not_found(what: str = "resource") -> AppError:
    return AppError("NOT_FOUND", f"{what} not found")
