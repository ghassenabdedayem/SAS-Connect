# CLAUDE.md — Instructions pour les agents de code

## Avant toute chose

1. Lis `SPECS.md` en entier. C'est la **source de vérité**. En cas de conflit avec ce fichier ou avec le code, `SPECS.md` gagne et l'autre est corrigé.
2. Lis `_ai/SPECS_INDEX.md` pour savoir quelle spec est en cours, puis `_ai/PROGRESS.md` pour l'état exact.
3. Lis `_ai/ARCHITECTURE.md` (règles de dépendance entre couches) et `_ai/PROJECT_STRUCTURE.md` (où va chaque fichier).
4. Ne commence une spec que si toutes celles qui la précèdent dans la séquence sont marquées **Fait**.
5. Ne réponds pas toi-même à une question ouverte de `SPECS.md` §13 : applique le **défaut proposé**, et note-le dans `PROGRESS.md`.

## Règles non négociables (un manquement est un défaut bloquant)

- **Historique append-only.** Aucun `UPDATE` ni `DELETE` sur `status_history`, `release_window_history`, `payment_status_history`, `step_applicability_history`. Le statut courant est dénormalisé ; l'historique est la vérité.
- **Montants.** `NUMERIC(12,3)` en base, `decimal.Decimal` en Python, `string` dans l'API. Jamais `float`. (Aucun montant en v1 ; la règle vaut pour tout ajout.)
- **Horodatages.** `TIMESTAMPTZ` en base, UTC partout dans le backend, affichage `Africa/Tunis` dans les frontends. Jamais de `datetime` naïf.
- **Auteur.** Toute écriture métier porte `author_user_id` / `created_by_user_id` référençant `app_user`. Le client (`CLIENT`) n'écrit jamais de donnée métier.
- **OTP.** Jamais en clair dans un log, une réponse HTTP (hors `/_dev/otp`), une exception, un message d'erreur, un test qui l'imprime, ou la base (HMAC uniquement).
- **Téléphone et plaque.** Toujours via les propriétés chiffrantes du modèle. Jamais de colonne `*_encrypted` lue ou écrite directement hors `app/domain/crypto.py`. Logs : masqués (`+216*****678`, `12***`).
- **Autorisation serveur.** Chaque route déclare son rôle via une dépendance ; la matrice `SPECS.md` §3 fait foi. Un bouton masqué n'est pas un contrôle d'accès.
- **Machine à états.** Toute transition passe par `app/domain/workflow.py`. Aucun `if status == ...` métier ailleurs.
- **Erreurs.** Codes stables de `SPECS.md` §7.8. Le backend ne renvoie jamais de texte destiné à l'utilisateur ; les frontends traduisent `code`.
- **i18n.** Aucune chaîne visible en dur dans le web ni le mobile : tout passe par le catalogue `fr`. Les gabarits de notification sont dans `backend/app/i18n/fr.json`.
- **Licences.** Aucune dépendance GPL/AGPL/LGPL. Avant d'ajouter une bibliothèque, vérifie sa licence et note-la dans `PROGRESS.md`.
- **Aucune suppression physique** de donnée métier. Aucune route `DELETE` métier.

## Conventions

- Identifiants de code, tables, colonnes, routes : **anglais**. Documentation, interface, commentaires métier : **français**. Énumérations métier : valeurs françaises de `SPECS.md` §5.
- Backend : Python ≥ 3.12, FastAPI, SQLAlchemy 2 async + asyncpg, Pydantic v2, Alembic, pytest sur PostgreSQL réel. `ruff` et `mypy --strict` sans erreur.
- Web : React + Vite + TypeScript strict + Tailwind, `react-i18next`, TanStack Query, React Router.
- Mobile : Expo (dernier SDK stable), Expo Router, Zustand, `react-i18next`, `expo-notifications`, `expo-secure-store`.
- Configuration : `pydantic-settings`, tout dans `.env`, jamais de valeur sensible en dur. Les gardes-fous de démarrage de `SPECS.md` §10.4 sont obligatoires.
- Tests : chaque spec livre ses tests. Le domaine (`app/domain`) est testé sans base. Les routes sont testées contre PostgreSQL (Docker), transaction annulée par test.
- Migrations : une migration Alembic par spec au plus, nommée `NNNN_<sujet>.py`, révision vérifiée par `alembic check`.
- Commits : messages en français, préfixés par le numéro de spec (`spec_BE_04: ...`).

## Commandes

```
make up               # PostgreSQL (Docker Compose)
make down
make dev              # API en rechargement automatique
make migrate          # alembic upgrade head
make migration name=  # nouvelle migration autogénérée (à relire !)
make seed             # jeu de démonstration (idempotent)
make test             # backend
make lint             # ruff + mypy
make gen-keys         # génère les 4 clés pour .env
make create-superadmin
make dev-otp phone=   # lit le code OTP en mode local
make check-push-receipts
```

## Définition de « Fait » pour une spec

- Tous les critères d'acceptation de `SPECS.md` §12 sont vérifiés par une commande reproductible, dont la sortie est collée dans `PROGRESS.md`.
- `make lint` et `make test` verts.
- `_ai/SPECS_INDEX.md`, `_ai/PROGRESS.md` et, si la structure a changé, `_ai/PROJECT_STRUCTURE.md` mis à jour.
- Aucune question ouverte tranchée implicitement : tout écart par rapport à `SPECS.md` est listé dans `PROGRESS.md` sous « Écarts ».

## Ce que tu ne fais pas

- Tu n'implémentes pas ce qui est hors périmètre (`SPECS.md` §1.3), même si c'est « facile ».
- Tu n'inventes pas de passerelle SMS, de tarif, de contrainte réglementaire.
- Tu ne modifies pas `SPECS.md` sans l'indiquer explicitement dans `PROGRESS.md` avec la raison ; une correction de `SPECS.md` est une décision du propriétaire du projet.
- Tu ne contournes pas un test qui échoue ; tu corriges la cause ou tu documentes le blocage.
