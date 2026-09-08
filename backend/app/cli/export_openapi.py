"""Exporte le schéma OpenAPI figé vers ``shared/api/openapi.json`` (prompt C, bloc 2).

Le client TypeScript des deux frontends est généré à partir de ce fichier (``make api-client``).
Toute modification de l'API doit régénérer le schéma, puis le client, par une action explicite.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.core.config import ROOT_DIR
from app.main import create_app
from tests.settings_factory import make_settings

DEFAULT_OUTPUT = ROOT_DIR / "shared" / "api" / "openapi.json"


def export(output: Path) -> Path:
    # L'application est construite avec des réglages neutres : aucune base n'est contactée.
    app = create_app(make_settings(app_env="local", dev_otp_exposure_enabled=False))
    schema = app.openapi()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exporte openapi.json.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="échoue si le fichier existant diffère du schéma courant",
    )
    args = parser.parse_args(argv)
    if args.check:
        current = (
            json.dumps(
                create_app(
                    make_settings(app_env="local", dev_otp_exposure_enabled=False)
                ).openapi(),
                indent=2,
                ensure_ascii=False,
            )
            + "\n"
        )
        existing = args.output.read_text(encoding="utf-8") if args.output.exists() else ""
        if current != existing:
            print(f"{args.output} n'est pas à jour : lancez `make openapi`.")
            return 1
        print("openapi.json à jour.")
        return 0
    path = export(args.output)
    print(f"Schéma OpenAPI écrit dans {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
