"""Copie `.env.example` vers `.env` si ce dernier n'existe pas. Ne remplace jamais un `.env`."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    target = ROOT / ".env"
    source = ROOT / ".env.example"
    if target.exists():
        print(f"{target} existe déjà : rien à faire.")
        return 0
    shutil.copyfile(source, target)
    print(f"{target} créé à partir de {source.name}. Valeurs de démonstration : voir README.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
