# Architecture — SAS-Connect

État au 2026-09-08 (fin de phase B). Ne jamais contredire `SPECS.md`.

## 1. Vue d'ensemble

```
┌──────────────┐    HTTPS/JSON    ┌───────────────────────┐    asyncpg    ┌────────────┐
│ web/ (React) │ ───────────────▶ │ backend/ (FastAPI)     │ ────────────▶ │ PostgreSQL │
│ atelier+admin│   (phase C)      │                        │  rôle app     │ 17 (Docker)│
└──────────────┘                  │  api → services →      │               └────────────┘
┌──────────────┐    HTTPS/JSON    │  domain ; ports ←      │
│ mobile/ (Expo)│ ──────────────▶ │  adapters              │ ──▶ Push : LogPushSender (Expo en phase C)
│ client        │ ◀── push ────── │                        │ ──▶ SMS  : LogSmsSender (+ DevOtpStore en local)
└──────────────┘   (phase C)      └───────────────────────┘ ──▶ Clés : EnvKeyProvider
```

Trois rôles (`CLIENT`, `AGENT`, `SUPER_ADMIN`), deux types de jeton (`customer`, `staff`), une seule API versionnée `/api/v1`.

## 2. Couches du backend et règle de dépendance

| Couche | Répertoire | Contient | Peut importer |
|---|---|---|---|
| API | `app/api/` | Routeurs, schémas Pydantic (`schemas/`), dépendances (`deps.py` : session, IP, `require_staff`, `current_customer`), mapping erreurs → HTTP (`errors.py`) | `services`, `domain`, `core`, `db` |
| Services | `app/services/` | Cas d'usage transactionnels : `auth_staff`, `auth_customer`, `admin_users`, `tokens` (refresh), `rate_limit` | `domain`, `db`, `ports`, `core`, `api.schemas` (DTO d'entrée uniquement) |
| Domaine | `app/domain/` | **Pur** : `workflow.py`, `normalization.py`, `crypto.py`, `money.py`, `enums.py`, `errors.py` | stdlib et `cryptography` |
| Ports | `app/ports/` | `KeyProvider`, `SmsSender`, `PushSender` | `domain` |
| Adapters | `app/adapters/` | `EnvKeyProvider`, `LogSmsSender`, `LogPushSender`, `DevOtpStore` | `ports`, `core.config`, `domain` |
| DB | `app/db/` | `base.py`, `models/` (7 modules, 16 tables), `pii.py` (contexte de chiffrement), `session.py` | `domain` |
| Core | `app/core/` | `config.py` (+ gardes-fous), `logging.py` (masquage, `request_id`), `errors.py` (`AppError`), `security.py` (Argon2id, JWT), `container.py` (assemblage) | `ports`, `adapters`, `db` |
| Migrations | `migrations/` | Alembic asynchrone ; `0001_initial_schema.py` | `db` |
| CLI | `app/cli/` | `create_superadmin`, `create_customer` (dev), `gen_keys` | tout |

Règle : **les flèches vont vers le bas** (`api → services → domain`). Le domaine n'importe jamais SQLAlchemy, FastAPI ni la configuration. Les adapters ne sont référencés que par `core.container` et par les tests. `AppError` vit dans `core` pour que les services ne dépendent pas de `api`.

## 3. Points d'assemblage

- `app/main.py::create_app(settings)` : gardes-fous (`check_startup_guards`), logging, `build_container` (clés → `configure_pii`, senders, `DevOtpStore` si actif), middleware `request_id`, handlers d'erreur, routeurs. Le routeur `/_dev` n'est inclus que si `settings.dev_otp_exposure_active`.
- Injection par `Depends` ; les tests remplacent `get_session` et `container.session_factory` (une seule connexion, savepoint par test).
- Le hacheur Argon2 est mis en cache par jeu de paramètres (`get_password_hasher`) ; le `TokenCodec` est sans état.

## 4. Invariants garantis par couche

| Invariant | Où | Test |
|---|---|---|
| Historique append-only | Trigger PostgreSQL + privilèges du rôle app + aucun UPDATE/DELETE dans le code | `test_schema.py` |
| Statut courant applicable | `domain/workflow.py` (`OrderState.__post_init__`, gardes) | `test_workflow.py` |
| OTP jamais en clair | `LogSmsSender` (n'écrit pas le corps), `MaskingFilter`, hash HMAC en base, `DevOtpStore` mémoire | `test_adapters.py`, `test_auth_customer.py` |
| Téléphone / plaque chiffrés | Propriétés `Customer.phone` / `Vehicle.plate` → `db/pii.py` → `domain/crypto.py` | `test_pii.py`, `test_auth_customer.py` (SQL direct) |
| Autorisation serveur | `api/deps.py` sur chaque routeur ; relecture du statut / de l'appareil en base à chaque requête | `test_auth_staff.py`, `test_auth_customer.py` |
| Aucune énumération de plaques | Challenge fantôme, même réponse 202, même 401, rate limiting indépendant de la correspondance, SMS après la réponse | `test_auth_customer.py` |
| Rate limiting numéro + IP | `services/rate_limit.py` sur `otp_attempt` / `staff_login_attempt` | idem |
| Démarrage refusé si exposition OTP hors local | `core/config.py::check_startup_guards` | `test_config_guards.py` |

## 5. Flux d'authentification (livrés)

- **Staff** : `POST /auth/staff/login` → access JWT (15 min) + cookie `sas_refresh` (`HttpOnly`, `SameSite=strict`, `Path=/api/v1/auth/staff`). `POST /auth/staff/refresh` exige `X-Requested-With: SAS-Connect`, tourne le jeton, révoque la famille en cas de réutilisation.
- **Client** : `POST /auth/customer/otp/request` (202 toujours) → SMS simulé → `POST /auth/customer/otp/verify` → access JWT (`did` = appareil) + refresh en corps. Un appareil par connexion ; `PUT /me/device` pour le jeton push ; `POST /admin/customers/{id}/revoke-access` coupe tout.

## 6. Frontends (phase C)

- `web/` : SPA. État serveur via TanStack Query ; access token en mémoire ; refresh via cookie et proxy Vite `/api`.
- `mobile/` : Expo Router. Jetons dans `SecureStore`. Intercepteur 401 → refresh → rejeu.

## 7. À compléter en phase C

- [ ] Schéma des transactions de `POST /repair-orders` (spec 06)
- [ ] Déclencheurs de notification et `ExpoPushSender`, reçus (spec 08)
- [ ] Stratégie de génération du client API web/mobile (spec 11/14)
- [ ] `purge-auth-data`, `check-push-receipts` (spec 10)
