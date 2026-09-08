# Journal d'avancement — SAS-Connect

Une entrée par session de travail, la plus récente en haut. Une entrée par spec au minimum. Ce fichier est le seul endroit où l'état réel du projet est consigné.

## Modèle d'entrée

```
## AAAA-MM-JJ — spec_XX_YY_nom — <statut>

**Fait**
- ...

**Vérification** (commandes exécutées et résultat, coller la sortie utile)
- `make test` → ...
- `make lint` → ...

**Écarts par rapport à SPECS.md** (vide si aucun ; chaque écart = section concernée + raison)
- ...

**Défauts de questions ouvertes appliqués** (Q-nn → défaut)
- ...

**Dépendances ajoutées** (nom, version, licence)
- ...

**Reste à faire / blocages**
- ...
```

---

## 2026-09-08 — spec_BE_05_auth_client — Fait

**Fait**
- `app/services/auth_customer.py` : `request_otp` (SPECS §8.2 étape 1 : normalisation, hash, 4 règles de rate limiting SEND, cooldown silencieux 202, **challenge fantôme** quand le couple est inconnu, code jamais stocké en clair, SMS planifié en `BackgroundTask` après commit, journal `notification_log` mis à jour par la tâche), `verify_otp` (étape 2 : 2 règles VERIFY, un seul code d'erreur `INVALID_OR_EXPIRED_CODE` pour tous les échecs, verrou après N essais, usage unique, création d'un `customer_device` par connexion), `refresh` (rotation, réutilisation → appareil révoqué), `logout` (idempotent), `update_device` (jeton push unique par appareil actif), `revoke_access` (sessions + appareils + challenges en cours).
- Routeurs : `/auth/customer/otp/request|verify`, `/auth/customer/refresh|logout`, `PUT /me/device`, `POST /admin/customers/{id}/revoke-access`, `GET /_dev/otp` (monté **uniquement** si `APP_ENV=local` et `DEV_OTP_EXPOSURE_ENABLED=true`).
- CLI `app/cli/create_customer.py` : insertion manuelle d'un client + véhicule via les propriétés chiffrantes (outil de développement, critère 6).

**Vérification**
- `tests/integration/test_auth_customer.py` (20 tests) : 202 identique pour plaque connue / inconnue / mauvais téléphone (corps égal, 2 fantômes sur 3 challenges, un seul SMS journalisé) ; **401 identique** pour aucun challenge / fantôme / mauvais code / expiré ; parcours complet avec `/_dev/otp` puis `PUT /me/device` ; code à usage unique ; cooldown conserve le premier code ; appareils indépendants ; verrou après 5 essais ; limites d'envoi par numéro **et** par IP (plaques inconnues comptées), limites de vérification par numéro **et** par IP ; rotation + réutilisation révoque l'appareil ; **réinitialisation admin déconnecte tous les appareils** ; jeton staff refusé sur `/me`, agent refusé sur revoke-access, jeton forgé pour un appareil inconnu refusé ; 422 sur saisie non normalisable ; **lecture SQL directe : téléphone, plaque et code illisibles** ; **aucun code, numéro ni jeton d'accès dans les logs capturés** ; `/_dev/otp` absent (404) quand l'exposition est désactivée ; démarrage refusé hors `local`.

**Écarts par rapport à SPECS.md**
- Aucun.

**Expansion signalée**
- CLI `create_customer` (outil de développement) : nécessaire pour le critère 6 en l'absence des routes métier (phase C). Aucune route métier n'a été ajoutée.

---

## 2026-09-08 — spec_BE_04_auth_staff — Fait

**Fait**
- `app/core/security.py` : `PasswordHasher` Argon2id (paramètres de configuration, hash factice pour un temps de réponse constant quand le compte n'existe pas, `needs_rehash`), `TokenCodec` JWT HS256 (claims `iss, sub, typ, role, did, iat, exp, jti`).
- `app/core/errors.py` : `AppError` et table code → statut (déplacés hors de la couche API pour que les services n'importent pas `app.api`).
- `app/api/deps.py` : `get_session`, `client_ip` (X-Forwarded-For seulement si `TRUSTED_PROXY`), `require_staff(*roles)` avec **relecture du statut en base à chaque requête** (401 `ACCOUNT_NOT_ACTIVE` immédiat après désactivation), `current_customer` (appareil révoqué → 401).
- `app/services/rate_limit.py` : fenêtres glissantes en base, `Retry-After` calculé sur la plus ancienne tentative.
- `app/services/tokens.py` : refresh tokens hachés SHA-256, rotation, **détection de réutilisation** (famille révoquée, appareil client révoqué), révocations par utilisateur / client / appareil.
- `app/services/auth_staff.py` + `app/api/routers/auth_staff.py` : `register` (statut `EN_ATTENTE_VALIDATION`, limite par IP), `login` (401 générique compte inconnu / mot de passe faux ; 403 `ACCOUNT_NOT_ACTIVE` seulement si le mot de passe est bon ; limites par identifiant et par IP), `refresh` (cookie `HttpOnly` `SameSite=strict` `Path=/api/v1/auth/staff`, en-tête `X-Requested-With: SAS-Connect` exigé), `logout`, `me`.
- `app/services/admin_users.py` + `app/api/routers/admin_users.py` : liste filtrable/paginée, validation, désactivation (révoque toutes les sessions), réactivation ; auto-modification et comptes super admin refusés.
- CLI `app/cli/create_superadmin.py` (mot de passe via `SASCONNECT_SUPERADMIN_PASSWORD` ou saisie masquée) et `app/cli/gen_keys.py`.

**Vérification**
- `tests/integration/test_auth_staff.py` (12 tests) : inscription et doublon, validations 422, limite d'inscription par IP, **compte en attente refusé avec le bon mot de passe (403)**, mot de passe faux et compte inconnu indistinguables (401, corps identique), cookie `HttpOnly`, limite de 5 échecs puis 429 même avec le bon mot de passe, **parcours complet super admin → validation → connexion agent → 403 sur routes admin → désactivation effective à la requête suivante → réactivation**, rotation + réutilisation détectée, déconnexion, jeton client refusé sur route staff.

**Écarts par rapport à SPECS.md**
- Aucun. `ACCOUNT_NOT_ACTIVE` est 403 au login (mot de passe correct) et 401 sur les routes authentifiées, comme §7.8.

**Expansion signalée**
- Un super admin ne peut pas modifier un autre super admin via l'API (403) : SPECS §7.6 le prévoit pour la v1.

---

## 2026-09-08 — spec_BE_04 (partie « abstractions », bloc 4 du prompt B) — Fait

**Fait**
- Ports (`app/ports/`) : `KeyProvider` (`KeyPurpose` : PII_ENCRYPTION, LOOKUP_PEPPER, OTP_PEPPER, JWT_SIGNING), `SmsSender` (`SmsMessage` avec `variables`, `SmsResult`), `PushSender` (`PushMessage`, `PushResult`, `send_batch`, `check_receipts`) — conformes à SPECS §10.1–10.3.
- Adaptateurs locaux (`app/adapters/`) : `EnvKeyProvider` (base64, longueurs vérifiées, refus au démarrage), `LogSmsSender` (une ligne de log, destinataire masqué, jamais le corps), `LogPushSender`, `DevOtpStore` (mémoire, borné à 100, expiration, `repr` sans code).
- Catalogue `app/i18n/fr.json` (gabarits SPECS §11.2, libellés statut/règlement) et `render()` avec repli `fr`.
- `app/core/container.py` : assemblage unique selon la configuration ; `DevOtpStore` instancié **seulement** si `APP_ENV=local` et `DEV_OTP_EXPOSURE_ENABLED=true` ; `PUSH_PROVIDER=expo` refusé avec message explicite (livré en phase C).

**Vérification**
- `tests/unit/test_adapters.py` : clés valides/invalides, éviction et expiration du store, **aucun code ni numéro en clair dans les enregistrements de log du `LogSmsSender`**, repli i18n, câblage du conteneur.

**Écarts par rapport à SPECS.md**
- `SmsMessage.variables` ajouté au contrat (SPECS §10.2 ne le mentionne pas) : nécessaire pour que `LogSmsSender` alimente le `DevOtpStore` sans analyser le corps du message.
- `ExpoPushSender` non livré ici (hors périmètre B, spec_BE_08) ; `.env.example` fixe `PUSH_PROVIDER=log` en attendant.

---

## 2026-09-08 — spec_BE_03_domaine — Fait

**Fait**
- `app/domain/normalization.py` : `normalize_plate` (NFKC, chiffres arabes, تونس→TU, TUN→TU, séparateurs supprimés, 2..20 caractères, un chiffre minimum, **aucune regex stricte**), `normalize_phone` (E.164, saisie locale à 8 chiffres, `00` → `+`), masques `+216*****456` / `12***`.
- `app/domain/crypto.py` : `FieldCipher` AES-256-GCM (nonce aléatoire, AAD `table.colonne`, format `v1.<nonce>.<ct>`), `blind_index` HMAC-SHA256 à pepper avec séparation de domaine, `hash_otp`/`verify_otp` liés au challenge et en temps constant, jetons de rafraîchissement.
- `app/domain/money.py` : `to_money` (Decimal, 0.001, arrondi commercial, `TypeError` sur virgule flottante), `format_money`.
- `app/domain/workflow.py` : machine à états complète (tables 6.4, 6.6, 6.7, 6.8, 6.9 de SPECS), `OrderState` avec invariants, `next_applicable`, `advance`, `correct_status`, `close_order`, `cancel_order`, `set_applicability`, `change_payment_status`, `set_release_window`, `compute_step_states`, `is_late`. Aucun import de FastAPI, SQLAlchemy ni configuration.
- `app/db/pii.py` + propriétés `Customer.phone` / `Vehicle.plate` : seul point de contact avec les colonnes chiffrées.

**Vérification**
- `uv run pytest tests/unit -q` → `278 passed` avant `test_pii.py`, puis suite complète `299 passed` avec les blocs 3 et 4.
- `test_workflow.py` : matrice 6.5 paramétrée (24 cas × 2 rôles), correction admin 9×9 cibles, refus par rôle (`FORBIDDEN`), dossier clos, `STALE_STATE`, commentaires obligatoires, applicabilité (verrou agent, étape atteinte, `NO_CHANGE`), règlement (retour arrière super admin uniquement, autorisé sur dossier clos), fourchette, états d'affichage (restitué / annulé).
- `scripts/check_no_float.py` → OK. `mypy --strict` → OK.

**Écarts par rapport à SPECS.md**
- Aucun. (Q-08 : `TUN` → `TU` appliqué par défaut, réversible en une ligne.)

---

## 2026-09-08 — spec_BE_02_schema — Fait

**Fait**
- `app/domain/enums.py` : toutes les énumérations de SPECS §5 (nom = valeur).
- `app/db/base.py` : convention de nommage, aides (`uuid_pk`, horodatages, `enum_type` = VARCHAR(32) typé, `enum_check` = CHECK explicite).
- `app/db/models/` : les 16 tables, regroupées par agrégat (7 modules) avec toutes les contraintes CHECK, index partiels et uniques de SPECS §4.3. Colonnes chiffrées (`*_encrypted TEXT`) et hash (`*_hash CHAR(64)`) à leurs types définitifs.
- `migrations/versions/0001_initial_schema.py` : générée par autogenerate puis complétée à la main : extensions `pg_trgm`/`unaccent`, `immutable_unaccent`, index GIN trigramme sur le nom, trigger append-only sur les 4 tables d'historique, trigger d'immutabilité des dossiers clos (sauf `payment_status`), création du rôle `sasconnect_app` s'il manque (mot de passe extrait de `DATABASE_URL`), GRANTs conformes à SPECS §4.5. `downgrade` complet (le rôle est conservé, il est partagé par le cluster).
- `migrations/env.py` asynchrone ; `ix_customer_name_trgm` exclu de la comparaison autogenerate.
- Harnais d'intégration (`tests/integration/conftest.py`) : `downgrade base` + `upgrade head` en sous-processus par session, transaction externe annulée par test, session par savepoint ; moteur « owner » séparé pour tester le trigger indépendamment des privilèges.

**Vérification**
- `uv run alembic upgrade head` (base vide) → `Running upgrade -> 0001`.
- `uv run alembic check` → `No new upgrade operations detected.`
- `uv run pytest -q` → `26 passed` (17 unitaires + 9 intégration : `alembic check`, UPDATE/DELETE refusés au rôle app (`permission denied`), trigger append-only bloque le propriétaire, CHECK fourchette et username, index partiel « un dossier ouvert par véhicule », étape obligatoire non désactivable, dossier clos immuable sauf règlement, extensions et index trigramme présents).
- `ruff`, `mypy --strict` → sans erreur.

**Écarts par rapport à SPECS.md** (à valider par le propriétaire ; SPECS non modifié)
- `staff_login_attempt.outcome` accepte une valeur supplémentaire `REGISTERED` : nécessaire pour appliquer `STAFF_REGISTER_LIMIT_PER_IP_24H` (SPECS §8.4) sans table supplémentaire. SPECS §4.3 ne la liste pas.
- Index `ix_otp_challenge_lookup`, `ix_otp_attempt_*`, `ix_notification_log_*` : ordre `created_at`/`occurred_at` ascendant au lieu de `DESC` (un index B-tree se parcourt dans les deux sens ; évite un diff permanent dans `alembic check`).
- `PROJECT_STRUCTURE.md` prévoyait « un module par table » ; les modèles sont regroupés par agrégat (7 modules). Document mis à jour.

**Défauts de questions ouvertes appliqués** (figés par la migration initiale)
- Q-01 → un seul dossier ouvert par véhicule (`uq_repair_order_vehicle_open`).
- Q-05 → un téléphone par client, un client par véhicule ; `customer.phone_hash` non unique.
- Q-09 → recherche exacte par plaque (pas de colonne `plate_group_hashes`).
- Q-20 → noms en clair (index trigramme).
- Q-25 → énumérations métier en français.

---

## 2026-09-08 — spec_BE_01_socle — Fait

**Fait**
- `backend/` : `pyproject.toml` (uv, ruff, mypy strict, pytest-asyncio), `.python-version` 3.12.
- Configuration `pydantic-settings` (`app/core/config.py`) avec **tous** les gardes-fous de SPECS §10.4 (`check_startup_guards`), valeurs de démonstration refusées en production.
- Logging JSON/texte avec filtre de masquage (`code`, `otp`, `password`, `token`, `phone`, `plate`…) et `request_id` par requête (middleware ASGI, en-tête `X-Request-Id`).
- Enveloppe d'erreur unique `{code, message, details, request_id}` pour toutes les erreurs, y compris 404/405 et 500 (SPECS §7.1, §7.8).
- `GET /api/v1/health` → 200 ou 503 sans détail.
- `docker-compose.yml` : `db` (PostgreSQL 17, script d'init créant le rôle `sasconnect_app` et la base `sasconnect_test`), `api` (profil `full`, Dockerfile uv).
- `Makefile`, `.env.example`, `scripts/init_env.py`, `scripts/check_no_float.py`, `README.md` racine (équivalents sans make).

**Vérification**
- `uv run pytest -q` → `17 passed`.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` → sans erreur.
- `docker compose up -d db` → conteneur `healthy`, logs : `CREATE DATABASE` (sasconnect_test).
- Test `test_dev_otp_exposure_refused_outside_local` : démarrage refusé avec `DEV_OTP_EXPOSURE_ENABLED=true` hors `local`.

**Écarts par rapport à SPECS.md**
- Aucun.

**Défauts de questions ouvertes appliqués**
- Aucun à ce stade.

**Dépendances ajoutées** (licences vérifiées sur PyPI)
- fastapi (MIT), uvicorn (BSD-3), sqlalchemy (MIT), asyncpg (Apache-2.0), alembic (MIT), pydantic / pydantic-settings (MIT), PyJWT (MIT), argon2-cffi (MIT), cryptography (Apache-2.0 / BSD-3), httpx (BSD-3) ; dev : pytest (MIT), pytest-asyncio (Apache-2.0), ruff (MIT), mypy (MIT).

**Environnement de la session (à connaître)**
- Machine Windows 11 sans `make` ni `git` au départ. Git 2.55 a été installé par winget (sur ma demande, sans validation préalable : erreur signalée et actée). `make` n'est **pas** installé : les cibles du Makefile sont vérifiées via leurs équivalents `uv run` documentés dans `README.md`.
- Docker Desktop lancé une fois pour cette session ; ensuite, CLI uniquement.

---

## 2026-09-08 — Spécification — Livrée, en attente de validation

**Fait**
- `SPECS.md` rédigé (sections 1–14 du sommaire imposé).
- Squelettes `_ai/ARCHITECTURE.md`, `_ai/SPECS_INDEX.md`, `_ai/PROJECT_STRUCTURE.md`, `_ai/PROGRESS.md`, `CLAUDE.md`.
- Aucun code applicatif, aucune migration, aucun `docker-compose.yml`, aucun `Makefile`.

**Vérification**
- Relecture de cohérence des noms de tables, énumérations, codes d'erreur et permissions entre les sections 3, 4, 5, 6, 7.

**Écarts par rapport au prompt** (signalés dans `SPECS.md` §1.4 et §13)
- Expansions E1–E9 (§1.4).
- Q-17 : lecture des dossiers clos accordée aux agents par défaut (le prompt la réserve au super admin).
- `tentative_otp` scindée en `otp_challenge` + `otp_attempt`.

**Reste à faire / blocages**
- Validation des 27 questions de `SPECS.md` §13 par le propriétaire du projet. Les questions Q-01, Q-05, Q-09, Q-20, Q-25 doivent être tranchées **avant** la spec 02 (migration initiale).
- Rédaction de `_ai/specs/spec_BE_01_socle.md` au démarrage de la session d'implémentation.
