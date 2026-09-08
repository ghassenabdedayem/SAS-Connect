"""Garde-fou SPECS §4.1 / D-31 : aucun `float` dans le domaine (montants en Decimal uniquement).

Exécuté par `make lint`. Échoue si le mot-clé `float` apparaît dans `backend/app/domain`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DOMAIN_DIR = Path(__file__).resolve().parents[1] / "backend" / "app" / "domain"
PATTERN = re.compile(r"\bfloat\b")


def main() -> int:
    offenders: list[str] = []
    for path in sorted(DOMAIN_DIR.rglob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if PATTERN.search(line) and "noqa: no-float" not in line:
                offenders.append(f"{path.relative_to(DOMAIN_DIR.parent.parent)}:{lineno}: {line.strip()}")
    if offenders:
        print("float interdit dans app/domain (SPECS §4.1) :")
        print("\n".join(offenders))
        return 1
    print("check_no_float : OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
