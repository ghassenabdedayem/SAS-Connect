# SAS-Connect

Suivi de réparation automobile pour les clients de SAS Auto (Sfax). Spécification de référence :
[SPECS.md](SPECS.md). Instructions pour les agents de code : [CLAUDE.md](CLAUDE.md). État du projet :
[_ai/PROGRESS.md](_ai/PROGRESS.md).

## Prérequis

| Outil | Version | Rôle |
|---|---|---|
| Docker Desktop (ou Docker Engine + Compose v2) | ≥ 24 | PostgreSQL 17 |
| uv | ≥ 0.4 | Environnement Python et exécution des commandes backend |
| Python | 3.12 (installé par uv si absent) | Backend |
| GNU Make | optionnel | Raccourcis ; chaque cible a son équivalent ci-dessous |

Node.js et Expo ne sont nécessaires qu'à partir de la phase C (frontends).

## Démarrage en local

```
make init        # copie .env.example vers .env (valeurs de démonstration)
make up          # PostgreSQL dans Docker (crée aussi la base de test sasconnect_test)
make migrate     # applique les migrations Alembic
make create-superadmin username=admin full_name="Gérant"   # mot de passe demandé au terminal
make dev         # API sur http://localhost:8000 (documentation : /api/v1/docs)
make test        # tests backend (base réelle sasconnect_test)
make lint        # ruff, mypy, interdiction de float dans le domaine
```

### Équivalents sans `make`

Toutes les commandes backend s'exécutent depuis `backend/` avec `uv run`.

| Cible | Commande |
|---|---|
| `init` | `uv run --no-project python scripts/init_env.py` (depuis la racine) |
| `up` / `down` | `docker compose up -d db` / `docker compose down` |
| `migrate` | `uv run alembic upgrade head` |
| `migrate-check` | `uv run alembic check` |
| `dev` | `uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000` |
| `test` | `uv run pytest -q` |
| `lint` | `uv run ruff check .` ; `uv run ruff format --check .` ; `uv run mypy` ; `uv run python ../scripts/check_no_float.py` |
| `gen-keys` | `uv run python -m app.cli.gen_keys` |
| `create-superadmin` | `uv run python -m app.cli.create_superadmin --username admin --full-name "Gérant"` |
| `dev-customer` | `uv run python -m app.cli.create_customer --author admin --first-name … --last-name … --phone … --plate … --make … --model …` |
| `dev-otp` | `curl "http://localhost:8000/api/v1/_dev/otp?phone=+21620000001"` |

Sous PowerShell, remplacer `curl` par `curl.exe` (l'alias `curl` de PowerShell est `Invoke-WebRequest`).

## Parcours de test manuel (phase B)

Après `make up` et `make migrate`, avec l'API lancée (`make dev`) :

```
# 1. Premier super admin (mot de passe demandé au terminal, ou via SASCONNECT_SUPERADMIN_PASSWORD)
make create-superadmin username=admin full_name="Gérant"

# 2. Un agent demande un compte, le super admin le valide
curl -X POST localhost:8000/api/v1/auth/staff/register -H "Content-Type: application/json" \
     -d '{"username":"agent1","password":"MotDePasse-Solide-2026","full_name":"Agent Un"}'
curl -X POST localhost:8000/api/v1/auth/staff/login -H "Content-Type: application/json" \
     -d '{"username":"admin","password":"<mot de passe>"}'          # → access_token + cookie
curl -X POST localhost:8000/api/v1/admin/users/<id agent>/validate -H "Authorization: Bearer <access_token>"

# 3. Un client fictif et son véhicule (outil de développement)
make dev-customer author=admin first_name=Amine last_name="Ben Salah" phone=20123456 plate="123 TU 4567" make=Peugeot model=208

# 4. Connexion client : plaque + téléphone → code lu par le mécanisme de développement → jetons
curl -X POST localhost:8000/api/v1/auth/customer/otp/request -H "Content-Type: application/json" \
     -d '{"plate":"123 TU 4567","phone":"20 123 456"}'                # → 202, toujours
make dev-otp phone=20123456                                            # → {"code":"123456",...}
curl -X POST localhost:8000/api/v1/auth/customer/otp/verify -H "Content-Type: application/json" \
     -d '{"plate":"123 TU 4567","phone":"20 123 456","code":"123456","device":{"platform":"ANDROID"}}'
```

`make dev-otp` n'existe qu'en local (`APP_ENV=local` + `DEV_OTP_EXPOSURE_ENABLED=true`) ; toute autre
configuration refuse le démarrage de l'application.

Sous Windows, `scripts/recette_phase_b.ps1` rejoue l'ensemble du parcours (agent, validation, OTP,
rate limiting, révocation) contre l'API locale et affiche les codes HTTP obtenus ; la liste des
douze critères de recette et leur reproduction est dans [_ai/PROGRESS.md](_ai/PROGRESS.md).

## Configuration

Tout passe par `.env` à la racine (lu par Docker Compose et par le backend). `.env.example` contient
des valeurs **de démonstration**, refusées par l'application si `APP_ENV=production`
([SPECS.md §10.4](SPECS.md)). Pour des clés réelles : `make gen-keys`.

Variables notables :

| Variable | Rôle |
|---|---|
| `APP_ENV` | `local` en développement. `DEV_OTP_EXPOSURE_ENABLED=true` n'est accepté qu'avec `local`. |
| `DATABASE_URL` | Rôle applicatif `sasconnect_app` (sans `DELETE`, sans `UPDATE` sur l'historique). |
| `MIGRATION_DATABASE_URL` | Rôle propriétaire `sasconnect_owner` (Alembic, commandes d'administration). |
| `DEV_OTP_EXPOSURE_ENABLED` | Expose le dernier code OTP sur `GET /api/v1/_dev/otp?phone=…` (développement uniquement). |

## Démonstration complète (v1)

```
make seed              # jeu de démonstration idempotent (admin / amel / karim, 12 dossiers)
make dev               # API
make api-client        # Node : génère le client TypeScript depuis shared/api/openapi.json
make web               # back-office sur http://localhost:5173 (proxy /api)
make mobile            # application client (Expo) ; EXPO_PUBLIC_API_URL = IP LAN de l'API
make acceptance        # scénario d'acceptation v1 au niveau API (Windows PowerShell)
```

Comptes du seed : `admin` / `Admin-Demo-2026!` (super admin), `amel` / `Agent-Demo-2026!` (agent actif),
`karim` (agent en attente de validation). Client témoin : plaque `123 TU 4567`, téléphone `20 123 456`.

## Déploiement

Hors périmètre v1 (`SPECS.md` §1.3), ajouté sur décision du propriétaire du projet : voir
[`DEPLOY.md`](DEPLOY.md) (VM GCP unique, Docker Compose, CI/CD GitHub Actions).

## Structure

```
backend/     API FastAPI, domaine, migrations, tests
shared/api/  Schéma OpenAPI figé et client TypeScript partagé
web/         Back-office React (atelier + admin)
mobile/      Application client Expo
scripts/     init_env, check_no_float, recettes PowerShell
_ai/         Architecture, index des specs, structure, journal d'avancement
```

Licence propriétaire, tous droits réservés.
