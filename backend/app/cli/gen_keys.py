"""Génère quatre clés aléatoires (base64, 32 octets) prêtes à coller dans ``.env``."""

from __future__ import annotations

import base64
import secrets

NAMES = ("PII_ENCRYPTION_KEY", "LOOKUP_HASH_PEPPER", "OTP_HASH_PEPPER", "JWT_SIGNING_KEY")


def main() -> None:
    for name in NAMES:
        print(f"{name}={base64.b64encode(secrets.token_bytes(32)).decode()}")


if __name__ == "__main__":
    main()
