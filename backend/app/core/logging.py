"""Journalisation : format JSON ou texte, identifiant de requête, masquage des champs sensibles.

Règle SPECS §8.2 / §8.5 : aucun code OTP, mot de passe, jeton, téléphone ou plaque en clair dans
les logs. Le masquage ci-dessous est une défense en profondeur ; la règle première est que le code
ne passe jamais ces valeurs au logger.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "code",
        "otp",
        "otp_code",
        "password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "secret",
        "phone",
        "plate",
        "body",
    }
)

_STANDARD_ATTRS = frozenset(
    vars(logging.makeLogRecord({})).keys() | {"message", "asctime", "request_id"}
)

MASK = "***"


_QUERY_PARAM_MASK = re.compile(r"(?i)\b(phone|plate|code|token)=[^&\s\"']+")


def _mask_text(value: str) -> str:
    """Masque les paramètres de requête sensibles (ex. journal d'accès uvicorn de ``/_dev/otp``)."""
    return _QUERY_PARAM_MASK.sub(lambda m: f"{m.group(1)}={MASK}", value)


class MaskingFilter(logging.Filter):
    """Remplace par ``***`` toute valeur d'attribut ``extra`` dont le nom est sensible, et les
    paramètres de requête sensibles dans les messages et leurs arguments."""

    def filter(self, record: logging.LogRecord) -> bool:
        for key in list(record.__dict__.keys()):
            if key.lower() in SENSITIVE_KEYS:
                setattr(record, key, MASK)
        if isinstance(record.args, dict):
            record.args = {
                k: (MASK if str(k).lower() in SENSITIVE_KEYS else _mask_any(v))
                for k, v in record.args.items()
            }
        elif isinstance(record.args, tuple):
            record.args = tuple(_mask_any(v) for v in record.args)
        if isinstance(record.msg, str):
            record.msg = _mask_text(record.msg)
        record.request_id = request_id_var.get()
        return True


def _mask_any(value: Any) -> Any:
    return _mask_text(value) if isinstance(value, str) else value


def _extra_fields(record: logging.LogRecord) -> dict[str, Any]:
    return {k: v for k, v in record.__dict__.items() if k not in _STANDARD_ATTRS}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None),
        }
        payload.update(_extra_fields(record))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        rid = getattr(record, "request_id", None) or "-"
        extras = _extra_fields(record)
        extras_txt = " ".join(f"{k}={v}" for k, v in extras.items())
        base = f"{record.levelname:<8} [{rid}] {record.name}: {record.getMessage()}"
        if extras_txt:
            base = f"{base} {extras_txt}"
        if record.exc_info:
            base = f"{base}\n{self.formatException(record.exc_info)}"
        return base


def configure_logging(settings: Settings) -> None:
    root = logging.getLogger()
    root.setLevel(settings.log_level.upper())
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if settings.log_format == "json" else TextFormatter())
    handler.addFilter(MaskingFilter())
    root.addHandler(handler)
    # Les loggers uvicorn gardent leur niveau mais passent par notre handler.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
