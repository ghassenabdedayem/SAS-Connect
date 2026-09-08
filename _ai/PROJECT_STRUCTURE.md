# Structure du projet — SAS-Connect

État réel à la fin de la phase B (2026-09-08). Les entrées marquées *(phase C)* sont prévues, pas créées.

```
SAS-Connect/
├── SPECS.md                      Spécification fondatrice — source de vérité
├── CLAUDE.md                     Instructions pour les agents de code
├── README.md                     Démarrage local, équivalents sans make
├── docker-compose.yml            db (PostgreSQL 17) ; api (profil `full`)
├── docker/db/init/01-roles-and-test-db.sh   Rôle sasconnect_app + base sasconnect_test
├── Makefile                      init, up, down, dev, migrate, migrate-check, test, lint, gen-keys,
│                                 create-superadmin, dev-customer, dev-otp (+ cibles phase C)
├── .env.example                  Valeurs de démonstration (refusées en production)
├── scripts/
│   ├── init_env.py               Copie .env.example → .env
│   └── check_no_float.py         Interdit `float` dans app/domain
├── _ai/
│   ├── ARCHITECTURE.md
│   ├── SPECS_INDEX.md
│   ├── PROJECT_STRUCTURE.md
│   ├── PROGRESS.md
│   └── specs/                    (phase C) un fichier par spec, rédigé avant implémentation
│
└── backend/
    ├── pyproject.toml            uv, ruff, mypy strict, pytest-asyncio
    ├── .python-version           3.12
    ├── Dockerfile
    ├── alembic.ini
    ├── migrations/
    │   ├── env.py                Async ; URL = MIGRATION_DATABASE_URL ; rôle app depuis DATABASE_URL
    │   ├── script.py.mako
    │   └── versions/0001_initial_schema.py
    ├── app/
    │   ├── main.py               create_app (factory uvicorn)
    │   ├── core/
    │   │   ├── config.py         Settings + check_startup_guards
    │   │   ├── logging.py        JSON/texte, MaskingFilter, request_id_var
    │   │   ├── request_id.py     Middleware ASGI
    │   │   ├── errors.py         AppError, table code → statut
    │   │   ├── security.py       PasswordHasher (Argon2id), TokenCodec (JWT HS256)
    │   │   └── container.py      Assemblage des ports/adapters, PII, moteur
    │   ├── domain/               PUR
    │   │   ├── enums.py          SPECS §5
    │   │   ├── workflow.py       SPECS §6
    │   │   ├── normalization.py  SPECS §9.1–9.2 + masques
    │   │   ├── crypto.py         SPECS §9.3–9.4
    │   │   ├── money.py          Decimal 3 décimales
    │   │   └── errors.py
    │   ├── ports/                key_provider.py, sms_sender.py, push_sender.py
    │   ├── adapters/             env_key_provider.py, log_sms_sender.py, log_push_sender.py, dev_otp_store.py
    │   ├── db/
    │   │   ├── base.py           Convention de nommage, aides (enum_type, enum_check, uuid_pk…)
    │   │   ├── session.py
    │   │   ├── pii.py            Contexte de chiffrement (propriétés Customer.phone / Vehicle.plate)
    │   │   └── models/           app_user, customer (+device), vehicle, repair_order (+step, +reference_sequence),
    │   │                         history (4 tables), auth (refresh_token, otp_*, staff_login_attempt), notification
    │   ├── services/
    │   │   ├── rate_limit.py     Fenêtres glissantes en base
    │   │   ├── tokens.py         Refresh tokens : émission, rotation, révocations
    │   │   ├── auth_staff.py
    │   │   ├── auth_customer.py
    │   │   └── admin_users.py
    │   ├── api/
    │   │   ├── deps.py           get_session, client_ip, require_staff, current_customer
    │   │   ├── errors.py         Handlers → enveloppe {code, message, details, request_id}
    │   │   ├── schemas/          common.py (Page, AuthorRef, MessageOut), auth.py
    │   │   └── routers/          health, auth_staff, auth_customer, me (PUT /device), admin_users,
    │   │                         admin_customers (revoke-access), dev (/_dev/otp, local uniquement)
    │   ├── i18n/fr.json          Gabarits de notification, libellés statut/règlement
    │   └── cli/                  gen_keys, create_superadmin, create_customer (dev)
    └── tests/
        ├── settings_factory.py   make_settings (aucune lecture de .env)
        ├── unit/                 config_guards, socle, normalization, crypto, money, workflow, pii, adapters
        └── integration/          conftest (migrations en sous-processus, savepoint par test, app/client),
                                  factories, test_schema, test_auth_staff, test_auth_customer

web/     (phase C)   mobile/  (phase C)
```

## Conventions de placement

- Un agrégat = un module dans `backend/app/db/models/` (les tables enfants vivent avec leur racine).
- Une route = un routeur par ressource ; aucun routeur ne contient de logique métier.
- Tout ce qui est pur va dans `domain/` et se teste sans base.
- Les services lèvent `AppError` (`app/core/errors.py`) ou des `DomainError` ; la couche API les traduit.
- Les catalogues i18n `fr.json` existeront en trois exemplaires (backend pour les push, web, mobile) : ils ne partagent pas leurs clés, sauf `status.<valeur>` et `payment.<valeur>` qui doivent porter les mêmes libellés.
