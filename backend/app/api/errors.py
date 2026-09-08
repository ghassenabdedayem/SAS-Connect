"""Enveloppe d'erreur unique (SPECS §7.1) et table code → statut HTTP (SPECS §7.8)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.errors import DomainError

logger = logging.getLogger(__name__)

_HTTP_STATUS_CODE: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    415: "UNSUPPORTED_MEDIA_TYPE",
    429: "RATE_LIMITED",
    503: "SERVICE_UNAVAILABLE",
}

ERROR_STATUS: dict[str, int] = {
    "BAD_REQUEST": 400,
    "UNAUTHENTICATED": 401,
    "ACCOUNT_NOT_ACTIVE": 401,
    "INVALID_CREDENTIALS": 401,
    "INVALID_OR_EXPIRED_CODE": 401,
    "INVALID_REFRESH_TOKEN": 401,
    "FORBIDDEN": 403,
    "APPLICABILITY_LOCKED": 403,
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
    """Erreur applicative portant un code stable de SPECS §7.8."""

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


def _request_id(request: Request) -> str | None:
    state = request.scope.get("state") or {}
    return state.get("request_id")


def _envelope(
    request: Request,
    *,
    code: str,
    message: str,
    details: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "details": details or {},
        "request_id": _request_id(request),
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content=_envelope(request, code=exc.code, message=exc.message, details=exc.details),
            headers=exc.headers,
        )

    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        status = ERROR_STATUS.get(exc.code, 409)
        return JSONResponse(
            status_code=status,
            content=_envelope(request, code=exc.code, message=str(exc), details=exc.details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_STATUS_CODE.get(exc.status_code, f"HTTP_{exc.status_code}")
        detail = exc.detail if isinstance(exc.detail, str) else code.lower()
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(request, code=code, message=detail, details=None),
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(p) for p in err.get("loc", ()) if p != "body"),
                "reason": err.get("msg", "invalid"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_envelope(
                request,
                code="VALIDATION_ERROR",
                message="request validation failed",
                details={"errors": errors},
            ),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error", extra={"path": request.url.path})
        return JSONResponse(
            status_code=500,
            content=_envelope(
                request, code="INTERNAL_ERROR", message="internal error", details=None
            ),
        )
