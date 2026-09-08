# Structure du projet — SAS-Connect

> Structure **cible**. Les répertoires sont créés par les specs indiquées. Tenir ce fichier à jour à chaque spec qui ajoute ou déplace un répertoire.

```
SAS-Connect/
├── SPECS.md                      Spécification fondatrice — source de vérité
├── CLAUDE.md                     Instructions pour les agents de code
├── README.md                     Démarrage local en 10 minutes (spec 10/16)
├── docker-compose.yml            db (PostgreSQL 17) [+ api] (spec 01)
├── Makefile                      up, down, dev, migrate, seed, test, lint, gen-keys, create-superadmin, dev-otp, check-push-receipts (spec 01)
├── .env.example                  Valeurs de démonstration, jamais de secret réel (spec 01)
├── _ai/
│   ├── ARCHITECTURE.md
│   ├── SPECS_INDEX.md
│   ├── PROJECT_STRUCTURE.md
│   ├── PROGRESS.md
│   └── specs/                    Un fichier par spec, rédigé avant implémentation
│       ├── spec_BE_01_socle.md
│       └── ...
│
├── backend/                      (spec 01)
│   ├── pyproject.toml            uv, ruff, mypy strict, pytest
│   ├── alembic.ini
│   ├── migrations/
│   │   ├── env.py                Utilise MIGRATION_DATABASE_URL
│   │   └── versions/
│   │       └── 0001_initial_schema.py        (spec 02)
│   ├── app/
│   │   ├── main.py               Assemblage, gardes-fous, montage des routeurs
│   │   ├── core/
│   │   │   ├── config.py         Settings pydantic-settings + validations de démarrage
│   │   │   ├── logging.py        JSON/texte, request_id, filtre de masquage
│   │   │   ├── security.py       JWT (émission/vérification), Argon2id
│   │   │   └── container.py      Sélection des adapters selon la config
│   │   ├── domain/               PUR — aucune dépendance framework
│   │   │   ├── enums.py          OrderStatus, PaymentStatus, TransitionType, ... (SPECS §5)
│   │   │   ├── workflow.py       Machine à états (SPECS §6)
│   │   │   ├── normalization.py  normalize_plate, normalize_phone, masques (SPECS §9.1–9.2)
│   │   │   ├── crypto.py         FieldCipher AES-GCM, blind index HMAC, hash OTP (SPECS §9.3–9.4)
│   │   │   ├── money.py          Type Decimal 3 décimales (SPECS §4.1)
│   │   │   └── errors.py         Erreurs métier → codes SPECS §7.8
│   │   ├── ports/
│   │   │   ├── key_provider.py
│   │   │   ├── sms_sender.py
│   │   │   └── push_sender.py
│   │   ├── adapters/
│   │   │   ├── env_key_provider.py
│   │   │   ├── log_sms_sender.py
│   │   │   ├── dev_otp_store.py
│   │   │   ├── expo_push_sender.py
│   │   │   └── log_push_sender.py
│   │   ├── db/
│   │   │   ├── base.py           Base déclarative, convention de nommage, aides de colonnes
│   │   │   ├── session.py
│   │   │   ├── pii.py            Contexte de chiffrement des colonnes téléphone / plaque
│   │   │   ├── models/           Un module par agrégat : app_user, customer (+device), vehicle,
│   │   │   │                     repair_order (+step, +reference_sequence), history (4 tables),
│   │   │   │                     auth (refresh_token, otp_*, staff_login_attempt), notification
│   │   │   └── repositories/     Requêtes ; aucune logique métier
│   │   ├── services/
│   │   │   ├── auth_staff.py
│   │   │   ├── auth_customer.py
│   │   │   ├── rate_limit.py
│   │   │   ├── repair_orders.py
│   │   │   ├── workflow_actions.py
│   │   │   ├── customers.py
│   │   │   ├── notifications.py
│   │   │   └── admin.py
│   │   ├── api/
│   │   │   ├── deps.py           require_staff, require_customer, session
│   │   │   ├── errors.py         Mapping exceptions → réponse {code, message, details, request_id}
│   │   │   ├── schemas/          DTO Pydantic (SPECS §7.2)
│   │   │   └── routers/
│   │   │       ├── health.py
│   │   │       ├── auth_customer.py
│   │   │       ├── auth_staff.py
│   │   │       ├── me.py
│   │   │       ├── repair_orders.py
│   │   │       ├── customers.py
│   │   │       ├── vehicles.py
│   │   │       ├── admin.py
│   │   │       └── dev.py        Monté uniquement en local avec exposition OTP
│   │   ├── i18n/
│   │   │   └── fr.json           Gabarits de notification (SPECS §11.2)
│   │   └── cli/
│   │       ├── create_superadmin.py
│   │       ├── seed.py
│   │       ├── purge_auth_data.py
│   │       └── check_push_receipts.py
│   └── tests/
│       ├── conftest.py           Base réelle, transaction par test, doubles des ports
│       ├── unit/                 domain/ (sans base)
│       ├── integration/          routes, services, contraintes SQL, privilèges
│       └── fixtures/             Vecteurs de plaques et téléphones
│
├── web/                          (spec 11)
│   ├── package.json
│   ├── vite.config.ts            Proxy /api → backend
│   ├── tailwind.config.*
│   └── src/
│       ├── main.tsx
│       ├── app/                  Router, layout, guards par rôle
│       ├── api/                  Client HTTP, types, hooks TanStack Query
│       ├── auth/                 Store access token, refresh, écrans login/inscription
│       ├── features/
│       │   ├── orders/           Liste, avancement, création, fiche (spec 12)
│       │   ├── customers/
│       │   ├── vehicles/
│       │   └── admin/            Vue d'ensemble, comptes, journal (spec 13)
│       ├── components/           UI partagée (stepper, feuille de confirmation, saisie plaque)
│       ├── i18n/
│       │   ├── index.ts
│       │   └── fr.json
│       └── lib/                  Dates Africa/Tunis, formatage téléphone
│
└── mobile/                       (spec 14)
    ├── package.json
    ├── app.json / app.config.ts  projectId EAS
    ├── .env.development          EXPO_PUBLIC_API_URL, EXPO_PUBLIC_DEV_OTP_ENABLED
    ├── app/                      Expo Router
    │   ├── _layout.tsx
    │   ├── (auth)/login.tsx, otp.tsx
    │   └── (app)/index.tsx, orders/[id].tsx, vehicles/[id].tsx, settings.tsx
    └── src/
        ├── api/
        ├── store/                Zustand (auth, appareil, jeton push)
        ├── notifications/        Permission, enregistrement, réception, deep link (spec 15)
        ├── components/           Stepper, badge règlement, bandeau estimation
        ├── i18n/
        │   └── fr.json
        └── lib/
```

## Conventions de placement

- Un agrégat = un module dans `backend/app/db/models/` (les tables enfants vivent avec leur racine).
- Une route = un routeur par ressource ; aucun routeur ne contient de logique métier.
- Tout ce qui est pur va dans `domain/` et se teste sans base.
- Les catalogues i18n `fr.json` existent en trois exemplaires (backend pour les push, web, mobile) : ils ne partagent pas leurs clés, sauf `status.<valeur>` et `payment.<valeur>` qui doivent porter les mêmes libellés.
