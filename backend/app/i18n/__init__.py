"""Catalogue des gabarits de notification rendus côté serveur (SPECS §11.2).

Seule la langue ``fr`` existe en v1 ; toute autre langue retombe sur ``fr`` avec un
avertissement de log.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

I18N_DIR = Path(__file__).resolve().parent
DEFAULT_LANGUAGE = "fr"


@dataclass(frozen=True)
class RenderedMessage:
    title: str
    body: str


@lru_cache(maxsize=4)
def _catalog(language: str) -> dict[str, Any]:
    path = I18N_DIR / f"{language}.json"
    with path.open(encoding="utf-8") as handle:
        data: dict[str, Any] = json.load(handle)
    return data


def resolve_language(language: str) -> str:
    return language if (I18N_DIR / f"{language}.json").exists() else DEFAULT_LANGUAGE


def render(
    template_key: str, language: str = DEFAULT_LANGUAGE, **variables: str
) -> RenderedMessage:
    lang = resolve_language(language)
    if lang != language:
        logger.warning("i18n.language_fallback", extra={"requested": language, "used": lang})
    entry: dict[str, str] = _catalog(lang)["templates"][template_key]
    return RenderedMessage(
        title=entry.get("title", "").format(**variables),
        body=entry["body"].format(**variables),
    )


def label(section: str, key: str, language: str = DEFAULT_LANGUAGE) -> str:
    """Libellé d'une valeur d'énumération (``status``, ``payment``)."""
    labels: dict[str, str] = _catalog(resolve_language(language))[section]
    return labels.get(key, key)
