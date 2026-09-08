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
