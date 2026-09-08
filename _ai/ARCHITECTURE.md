# Architecture — SAS-Connect

> Squelette. À compléter par la session d'implémentation, spec par spec. Ne jamais contredire `SPECS.md`.

## 1. Vue d'ensemble

```
┌──────────────┐    HTTPS/JSON    ┌───────────────────────┐    asyncpg    ┌────────────┐
│ web/ (React) │ ───────────────▶ │ backend/ (FastAPI)     │ ────────────▶ │ PostgreSQL │
│ atelier+admin│                  │                        │               │ (Docker)   │
└──────────────┘                  │  api → services →      │               └────────────┘
┌──────────────┐    HTTPS/JSON    │  domain ; ports ←      │
│ mobile/ (Expo)│ ──────────────▶ │  adapters              │ ──▶ Expo Push (réel)
│ client        │ ◀── push ────── │                        │ ──▶ SMS (log local)
└──────────────┘                  └───────────────────────┘ ──▶ Clés (env local)
```

Trois rôles (`CLIENT`, `AGENT`, `SUPER_ADMIN`), deux types de jeton (`customer`, `staff`), une seule API versionnée `/api/v1`.

## 2. Couches du backend et règle de dépendance

| Couche | Répertoire | Contient | Peut importer |
|---|---|---|---|
| API | `app/api/` | Routeurs FastAPI, schémas Pydantic (DTO), dépendances d'auth/rôle, mapping erreurs → HTTP | `services`, `domain`, `core` |
| Services | `app/services/` | Cas d'usage transactionnels : orchestrent domaine + dépôts + ports, écrivent les historiques, créent les `notification_log`, planifient l'envoi post-commit | `domain`, `db`, `ports`, `core` |
| Domaine | `app/domain/` | **Pur** : `workflow.py` (machine à états), `normalization.py`, `crypto.py`, `money.py`, énumérations, erreurs métier | rien d'autre que la stdlib et `cryptography` |
| Ports | `app/ports/` | `Protocol` : `KeyProvider`, `SmsSender`, `PushSender` | `domain` |
| Adapters | `app/adapters/` | `EnvKeyProvider`, `LogSmsSender`, `ExpoPushSender`, `LogPushSender`, `DevOtpStore` | `ports`, `core` |
| DB | `app/db/` | Modèles SQLAlchemy, session async, dépôts (requêtes) | `domain`, `core` |
| Core | `app/core/` | Configuration + gardes-fous de démarrage, logging + masquage, `request_id`, sélection des adapters | `ports`, `adapters` |
| Migrations | `migrations/` | Alembic | `db` |

Règle : **les flèches vont vers le bas** (`api → services → domain`). Le domaine n'importe jamais SQLAlchemy, FastAPI ni la configuration. Les adapters ne sont référencés que par `core` (assemblage) et par les tests.

## 3. Points d'assemblage

- `app/main.py` : crée l'application, exécute les gardes-fous (`SPECS.md` §10.4), charge les clés via `KeyProvider`, instancie les senders selon `SMS_PROVIDER` / `PUSH_PROVIDER`, monte `/_dev` seulement si autorisé.
- Injection par dépendances FastAPI (`Depends`) ; les tests remplacent les ports par des doubles en mémoire via `app.dependency_overrides`.

## 4. Invariants garantis par couche

| Invariant | Où |
|---|---|
| Historique append-only | Trigger PostgreSQL + privilèges du rôle app + aucun code d'UPDATE/DELETE dans `db/` |
| Statut courant applicable | `domain/workflow.py` (gardes) |
| OTP jamais en clair | `adapters/log_sms.py` (n'écrit pas le corps), filtre de logging dans `core/logging.py`, test de capture de logs |
| Téléphone/plaque chiffrés | Propriétés des modèles dans `db/models.py` déléguant à `domain/crypto.py` |
| Autorisation serveur | Dépendances `require_staff(role)` / `require_customer()` dans `api/deps.py`, utilisées par chaque routeur |
| Révocation immédiate | `api/deps.py` relit `app_user.status` ou `customer_device.revoked_at` à chaque requête |
| Notification après commit | `services/notifications.py` : planification `BackgroundTasks` après `session.commit()` |

## 5. Frontends

- `web/` : SPA. État serveur via TanStack Query ; état d'auth (access token en mémoire) via un store léger ; refresh via cookie `HttpOnly` et proxy Vite `/api`. Routage par rôle avec garde côté client (confort) et 403 serveur (sécurité).
- `mobile/` : Expo Router. Jetons dans `SecureStore` via Zustand persisté. Intercepteur HTTP : 401 → refresh → rejeu ; échec → écran de connexion. Push : enregistrement du jeton après permission, deep link vers le dossier.

## 6. Décisions structurantes

Voir `SPECS.md` §14. Toute nouvelle décision d'architecture prise pendant l'implémentation est ajoutée ici **et** signalée dans `PROGRESS.md`.

## 7. À compléter au fil des specs

- [ ] Schéma des transactions de `POST /repair-orders` (spec 06)
- [ ] Séquence exacte OTP request/verify avec les écritures (spec 05)
- [ ] Séquence d'envoi push et mise à jour du journal (spec 08)
- [ ] Stratégie de génération du client API web/mobile (spec 11/14)
