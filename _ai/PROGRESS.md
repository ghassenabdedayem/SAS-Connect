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

## 2026-09-13 — Authentification client par mot de passe — Hors périmètre, décision du propriétaire

**Écart par rapport à SPECS.md** : §7.3/§8.2 spécifient l'authentification client par plaque +
téléphone + OTP SMS. À la demande directe du propriétaire du projet, un second mécanisme est
ajouté **en plus** (l'OTP n'est ni retiré ni modifié) : mot de passe attribué par l'agent à la
création du client (ou après réinitialisation), pour démarrer sans passerelle SMS réelle
(aucune retenue, hors périmètre, `CLAUDE.md` interdit d'en inventer une). Réversible : les deux
mécanismes coexistent, l'un ou l'autre peut être retiré plus tard sans rien casser.

**Fait — backend**
- Migration `0003_customer_password_auth.py` : colonne `customer.password_hash` (nullable),
  table append-only `customer_login_attempt` (symétrique de `staff_login_attempt`).
- `Customer.password_hash`, énum `CustomerLoginOutcome`, `generate_temporary_password()`
  (`app/domain/crypto.py`, alphabet sans caractères ambigus).
- `auth_customer.login_with_password()` : même identité (plaque+téléphone), Argon2id
  (`PasswordHasher`, réutilisé tel quel depuis le staff), limite de débit par téléphone/IP
  (`customer_login_limit_per_phone_15m`=5, `_per_ip_15m`=20), erreur générique
  `INVALID_CREDENTIALS` (pas de distinction identité inconnue / mauvais mot de passe / aucun
  mot de passe attribué — même temps de réponse, hash factice).
- Route `POST /auth/customer/login` (plaque, téléphone, mot de passe, appareil) → même
  `CustomerTokenOut` que `/otp/verify`.
- `customers_service.create_customer()` génère et hache le mot de passe temporaire, le renvoie
  en clair une seule fois (`CustomerCreated.temporary_password`, réponse de `POST /customers`
  et de `POST /repair-orders` quand un nouveau client est créé via l'assistant,
  `RepairOrderDetail.customer_temporary_password`) ; jamais stocké ni relogué en clair.
- `POST /customers/{id}/reset-password` (staff, pas seulement admin) : nouveau mot de passe
  temporaire, l'ancien devient immédiatement inutilisable.
- CLI `create_customer` : génère aussi un mot de passe temporaire, l'affiche au terminal.
- Tests (`tests/integration/test_auth_customer.py`, +8) : connexion réussie, erreur générique
  partagée (mauvais mot de passe / plaque inconnue / téléphone inconnu), client sans mot de
  passe attribué, limite de débit par téléphone et par IP, création → mot de passe utilisable,
  réinitialisation → ancien mot de passe invalidé.

**Fait — web (back-office)** : bouton « Nouveau mot de passe » sur la fiche client (tout agent,
pas seulement le super admin), affiché une fois dans un bandeau avec confirmation de lecture ;
assistant de création de dossier : même bandeau après création d'un nouveau client.

**Fait — mobile (app cliente)** : écran de connexion unique (plaque + téléphone + mot de passe),
remplace les écrans OTP + bouton de développement. Catalogue `fr` mis à jour en conséquence.

**Vérification**
- `make lint` (ruff, mypy --strict, interdiction de float) → vert.
- `make test` → 368 passés (361 + 8 nouveaux).
- `alembic check` → aucune opération manquante (modèle ↔ migrations synchronisés).
- `shared/api` régénéré depuis l'OpenAPI à jour.
- `web` : `typecheck`, `lint`, `test`, `build` → verts.
- `mobile` : `typecheck` → vert ; `npx expo export --platform web` → vert.

**Non fait, volontairement** : aucune passerelle SMS (toujours hors périmètre) ; pas de
changement de mot de passe en libre-service par le client lui-même (uniquement attribué ou
réinitialisé par un agent, conformément à la demande) ; pas de politique de complexité ou
d'expiration sur le mot de passe temporaire généré (alphabet et longueur fixes, jugé suffisant
pour un mot de passe attribué et à usage temporaire).

---

## 2026-09-13 — Déploiement VM GCP + CI/CD GitHub Actions — Hors périmètre, décision du propriétaire

**Écart par rapport à SPECS.md** : §1.3 liste explicitement « Déploiement cloud (GCP, Cloud
Run, Cloud SQL) » comme hors périmètre v1. Fait quand même à la demande directe du propriétaire
du projet (pas une décision prise en cours de spec) : voir `DEPLOY.md` pour le détail et la
justification. Architecture volontairement minimale (une VM, PostgreSQL en conteneur dessus,
pas de service managé) pour rester proche de l'existant (`docker-compose.yml`) plutôt que
d'ajouter une dépendance Cloud SQL/Cloud Run hors SPECS.

**Fait**
- `docker-compose.prod.yml` : `db` (réseau interne, aucun port publié), `api` (image
  `ghcr.io/<owner>/<repo>/api`), `web` (Caddy — fichiers statiques + reverse-proxy `/api/*`,
  même origine que le back-office, TLS automatique dès qu'un domaine est renseigné).
- `docker/web/Dockerfile`, `docker/web/Caddyfile`.
- `.env.prod.example` : modèle de configuration VM (jamais committé en `.env`).
- `.github/workflows/ci-cd.yml` : lint + tests backend (PostgreSQL réel en service GitHub
  Actions, mêmes identifiants que `docker/db/init`), typecheck/lint/tests/build web, typecheck
  mobile ; sur `main` uniquement : construction et publication des images sur GHCR, puis
  déploiement par SSH (`pull`, `alembic upgrade head`, `up -d`).
- `DEPLOY.md` : procédure complète (création VM, pare-feu, clé SSH de déploiement,
  authentification GHCR sur la VM, secrets GitHub, premier déploiement manuel, bascule
  domaine/HTTPS, sauvegarde `pg_dump`).
- `README.md` : pointeur vers `DEPLOY.md`.

**Défaut bloquant identifié, non contourné** : le démarrage refuse `APP_ENV=production` avec
`SMS_PROVIDER=log` (`backend/app/core/config.py::check_startup_guards`, SPECS §10.4) — la seule
valeur implémentée en v1, aucune passerelle SMS n'ayant été retenue (hors périmètre ; interdiction
d'en inventer une, `CLAUDE.md`). Déploiement fait en `APP_ENV=staging` (mêmes exigences que
`production` sauf celle-ci). Conséquence assumée : le back-office fonctionne pleinement,
l'authentification OTP de l'app cliente est inutilisable par de vrais clients tant qu'aucune
passerelle SMS réelle n'est implémentée — le code OTP ne part que dans les journaux du
conteneur `api`.

**Non fait, volontairement** : sauvegardes automatisées (seule une commande manuelle est
documentée dans `DEPLOY.md`), haute disponibilité, Cloud SQL/service managé, domaine et HTTPS
(en attente qu'un nom de domaine soit disponible — la procédure est prête, §8 de `DEPLOY.md`).

---

## 2026-09-09 — spec_18_applicabilite_simplifiee — Fait

**Contexte**
Demande du propriétaire : simplifier l'applicabilité des étapes conditionnelles. Deux points,
la réponse à la question posée faisant foi : (1) l'applicabilité se déclare à la création, se
modifie librement pendant `DIAGNOSTIC`, **et est rappelée pour validation au moment d'avancer
hors de `DIAGNOSTIC`** ; (2) **aucun commentaire obligatoire** sur un changement d'applicabilité.
La correction de *statut* garde son commentaire obligatoire, ainsi que l'annulation et le retour
arrière de règlement.

**Fait**
- `SPECS.md` : décisions [D-40] (aucun commentaire obligatoire sur l'applicabilité) et [D-41]
  (cycle de vie de l'applicabilité, validation à la sortie du diagnostic) ; §1.2, §3.2 (P13),
  §5.7, §6.6 (tableau + tableau du cycle de vie), §7.7 (retrait de `422 COMMENT_REQUIRED` sur la
  route d'applicabilité), §12 (specs 12 et 13) mis à jour.
- Backend : `set_applicability` ne demande plus de commentaire dans aucune phase
  (`app/domain/workflow.py`). Aucun changement de schéma, de migration ni d'OpenAPI : le champ
  `comment` était déjà facultatif dans `ApplicabilityIn`, et le code `COMMENT_REQUIRED` reste
  utilisé par `correct-status`, `cancel` et le retour arrière de règlement.
- Web : nouveau composant partagé `web/src/features/orders/AdvanceSheet.tsx` — feuille de
  confirmation de l'action « Avancer » qui, depuis `DIAGNOSTIC`, rappelle les trois étapes
  conditionnelles, modifiables sur place ; les écarts partent en `PUT .../applicability` puis
  l'avancement suit. Utilisé par `OrdersListPage` et `OrderDetailPage` (l'action reste en
  2 interactions). `useOrder(id, enabled)` accepte désormais d'être désactivé. Le champ
  commentaire de l'applicabilité est étiqueté « Commentaire » (facultatif) au lieu de
  « Commentaire (obligatoire) ». Trois clés i18n ajoutées.
- Mobile : aucun changement (lecture seule).

**Vérification**
- `uv run pytest -q` → `361 passed in 19.89s` (PostgreSQL Docker `sasconnect-db`).
- `uv run ruff check .` → `All checks passed!` ; `uv run ruff format --check .` → `107 files
  already formatted` ; `uv run mypy` → `Success: no issues found in 80 source files`.
- `npm run typecheck` (web) → sans erreur ; `npm run lint` → sans erreur ; `npm test` →
  `3 passed` ; `npm run build` → `built in 745ms`.
- Tests mis à jour : `test_applicability_after_diagnostic_requires_super_admin` (le refus
  `APPLICABILITY_LOCKED` pour l'agent reste), nouveau `test_applicability_never_requires_a_comment`,
  et `test_applicability_rules_by_role` vérifie qu'un changement admin sans commentaire renvoie
  `200` avec `comment: null`.

**Écarts par rapport à SPECS.md**
- Aucun : `SPECS.md` a été modifié en premier (décisions D-40 et D-41), avec l'accord explicite
  du propriétaire recueilli avant l'implémentation.

**Défauts de questions ouvertes appliqués**
- Aucun.

**Reste à faire / blocages**
- La validation à la sortie du diagnostic reste **deux appels API distincts** (applicabilité puis
  avancement) : si le second échoue, les changements d'applicabilité restent enregistrés. C'est
  volontaire (ils sont vrais indépendamment de l'avancement) et l'historique en garde la trace.
- Recette manuelle de la phase D à rejouer sur le nouveau parcours d'avancement depuis
  `DIAGNOSTIC`.

---

## 2026-09-09 — spec_17_modules_optionnels — Fait

**Contexte**
Demande du propriétaire : l'aspect financier est traité dans un autre système ; le statut de
règlement, déjà entièrement implémenté (base, domaine, API, web, mobile), doit devenir un
module que le super admin active ou désactive. Décision retenue : réglage stocké en base et
basculé depuis le back-office, plutôt qu'une variable d'environnement (le propriétaire a
explicitement choisi cette option ; l'option « suppression pure et simple » a été écartée).

**Fait**
- `SPECS.md` : nouvelle section §4.4 bis (modules optionnels, table `app_setting`), permission
  P25 dans la matrice §3.2, route publique `GET /app-config` en §7.3, `GET`/`PUT
  /admin/settings` en §7.6, erreur `MODULE_DISABLED` en §7.8, ligne 17 dans le tableau §12.
- Backend : `app/db/models/app_setting.py`, `app/services/app_settings.py`,
  `app/api/routers/app_config.py`, dépendance `require_payment_module` dans `app/api/deps.py`,
  routes `GET`/`PUT /admin/settings`, migration `0002_app_setting.py` (valeur initiale
  `payment_module_enabled = true`, `GRANT SELECT, INSERT, UPDATE` au rôle `sasconnect_app`).
- Frontends : hooks `useAppConfig` / `usePaymentModule` (web et mobile), écran
  `web/src/features/admin/SettingsPage.tsx` avec entrée de navigation `/admin/settings`,
  masquage du règlement dans le bandeau, la liste des dossiers, la fiche véhicule, le
  formulaire et la chronologie du back-office, et dans la carte « Règlement » du client.
- Contrat régénéré : `shared/api/openapi.json` puis `shared/api/src/schema.d.ts`.
- Aucune donnée n'est supprimée : `repair_order.payment_status` et `payment_status_history`
  restent en base et réapparaissent identiques à la réactivation (vérifié par test).

**Vérification**
- `alembic upgrade head` → `Running upgrade 0001 -> 0002` ; `alembic check` → `No new upgrade
  operations detected.`
- `pytest -q` → `360 passed in 20.07s` (dont les 3 tests de
  `tests/integration/test_app_settings.py` et les 12 tests existants du règlement).
- `ruff check .` → `All checks passed!` ; `ruff format --check .` → `107 files already
  formatted` ; `mypy` → `Success: no issues found in 80 source files` ;
  `python ../scripts/check_no_float.py` → `check_no_float : OK` ;
  `python -m app.cli.export_openapi --check` → `openapi.json à jour.`
- Web : `npm run typecheck`, `npm run lint`, `npm run test` (`3 passed`), `npm run build`
  (`built in 730ms`) → tous verts.
- Mobile : `npm run typecheck` sans erreur ; `npx expo export --platform web` → `Exported: dist`.

**Écarts par rapport à SPECS.md**
- `SPECS.md` a été modifié (sections listées ci-dessus) : c'est une évolution demandée par le
  propriétaire du projet, pas une correction unilatérale.
- Le module désactivé masque l'affichage côté frontends mais l'API continue de renvoyer
  `payment_status` et `payment_history` dans les DTO. Choix assumé : couper des champs du
  contrat aurait cassé le schéma OpenAPI figé sans rien apporter (le refus d'écriture, lui,
  est bien serveur). À revoir si le champ doit disparaître du contrat.
- `usePaymentModule()` renvoie `false` tant que `/app-config` n'a pas répondu : le bloc
  règlement apparaît après le premier chargement plutôt que de clignoter chez qui l'a coupé.

**Défauts de questions ouvertes appliqués**
- Aucun. Q-15 (montant d'un acompte) reste « non » : le module ne stocke toujours aucun montant.

**Dépendances ajoutées**
- Aucune.

**Reste à faire**
- Rejouer la recette manuelle de la phase D avec le module désactivé, pour confirmer qu'aucun
  écran ne mentionne le règlement.

---

## 2026-09-09 — Correctif : CORS absent, connexion impossible depuis l'application client sur le web — Fait

**Défaut**
- `app/main.py` n'ajoutait **aucun** `CORSMiddleware` : `Settings.cors_origin_list` (SPECS §10.5) existait mais n'était lu nulle part. Sans conséquence pour le back-office (proxy Vite, même origine) ni pour l'app mobile native (non soumise à CORS), mais l'application client servie par Expo Web sur `http://localhost:8081` voyait tous ses appels vers `http://localhost:8000` refusés au contrôle préalable : `POST /auth/customer/otp/request` → « No 'Access-Control-Allow-Origin' header ».

**Fait**
- `app/main.py` : `CORSMiddleware` monté quand `CORS_ORIGINS` est non vide (origines explicites, `allow_credentials=True`), ajouté après `RequestIdMiddleware` donc exécuté en premier — la requête `OPTIONS` de contrôle préalable est traitée avant tout autre intergiciel. Liste vide = aucun intergiciel, comportement de production inchangé.
- `.env` et `.env.example` : `CORS_ORIGINS=http://localhost:8081` (Expo Web local), avec le commentaire d'usage.

**Vérification**
- Contrôle préalable réel sur l'application assemblée : `OPTIONS /api/v1/auth/customer/otp/request` avec `Origin: http://localhost:8081` → `200`, `access-control-allow-origin: http://localhost:8081`, `access-control-allow-credentials: true`, `access-control-allow-headers: content-type`.
- `ruff check` → *All checks passed!* ; `ruff format --check` → *80 files already formatted* ; `mypy --strict` → *Success: no issues found in 80 source files*.

**Écarts par rapport à SPECS.md** : aucun (SPECS §10.5 était spécifié mais non implémenté ; c'est maintenant le cas).

**Pas fait, volontairement** : aucune passerelle SMS, aucune authentification client par mot de passe. `SMS_PROVIDER=log` : en local le code OTP n'est jamais envoyé, il est lu par le bouton « Récupérer le code (dev) » de l'écran OTP ou par `make dev-otp phone=...`. Une connexion client par mot de passe serait un changement de SPECS §7.3/§8.2 (décision du propriétaire).

---

## 2026-09-10 — Phase D : compilation et recette des frontends — Fait (recette manuelle à dérouler par le propriétaire)

**Environnement** : Node 24.19.0, npm 11.17.0, GNU make 3.81. Backend et `shared/api/openapi.json` **non modifiés** ; aucune migration.

**Fait**
- `make api-client` → `shared/api/src/schema.d.ts` généré (84 Ko), committé pour qu'un checkout compile.
- `web/` : `typecheck`, `lint`, `test` (3), `build` verts. Commit `c1d690b`.
- `mobile/` : `typecheck`, `expo-doctor` 18/18, `expo export --platform web` verts. Commit `20319d1`.
- Serveurs de recette : API (`make dev`, par le propriétaire), Vite `http://localhost:5173`, Expo web `http://localhost:8081` — les trois répondent.

**Corrections triviales (typage, outillage) — aucun changement de comportement**
- `shared/api/src/index.ts` : `ApiError` déclaré localement (l'enveloppe d'erreur §7.1 n'est pas un composant du schéma OpenAPI).
- `web` : `preferred_language: "fr"` envoyé explicitement à la création (le type généré le rend requis) ; `@types/node` ; `vitest` 2 → 3 (Vite 6) ; `defineConfig` depuis `vitest/config` ; classes Tailwind v4 déclarées en `@utility` (même rendu) ; jeton « تونس » via `vehicle.plateToken` du catalogue (lint i18n).
- `mobile` : annotation `AuthState` de la fabrique Zustand ; `metro.config.js` (dépendance `file:` hors racine) ; `react-native` 0.81.0 → 0.81.5 (`expo install --fix`) ; `react-dom`, `react-native-web`, `@expo/metro-runtime` pour la version web ; `tsconfig.json` normalisé par Expo.

**Correction avec décision (à valider)**
- Écran OTP mobile, bouton « Récupérer le code (dev) » : `GET /_dev/otp` n'existe pas dans le schéma figé, **par construction** (SPECS §7.7, test backend `test_openapi_export`). Le client typé ne peut donc pas l'appeler ; l'appel se fait en `fetch` brut, hors client, uniquement en `__DEV__`. Alternative refusée sans votre accord : inclure `/_dev/otp` dans `openapi.json` (changement de contrat).

**Licences JS** (`license-checker --summary`)
- `web` (323 paquets) : MIT 265, Apache-2.0 20, ISC 18, BSD-2 8, BSD-3 3, MPL-2.0 2, MIT-0 1, Python-2.0 1, CC-BY-4.0 1, BlueOak 1, (MIT OR CC0) 1, UNLICENSED 2 (nos paquets).
- `mobile` (845 paquets) : MIT 727, ISC 42, BSD-3 22, Apache-2.0 17, BSD-2 13, BlueOak 9, (MIT OR CC0) 3, Unlicense 2, 0BSD 2, MPL-2.0 2, Python-2.0 1, CC-BY-4.0 1, (BSD-2 OR MIT OR Apache) 1, **(BSD-3-Clause OR GPL-2.0) 1 = `node-forge`** (double licence, BSD applicable ; outillage transitif du CLI Expo, hors bundle), UNLICENSED 2 (nos paquets).
- **Aucune GPL/AGPL/LGPL exclusive.** MPL-2.0 (copyleft faible, par fichier) : dépendances d'outillage, non modifiées.

**Écart de forme signalé** : la documentation OpenAPI est servie sous `/api/v1/docs` (SPECS §7.1 écrit `/docs`). Volontaire : tout vit sous le préfixe versionné.

**Deux défauts trouvés au démarrage réel de l'application client sur le web (page blanche), corrigés**
1. `import.meta` : Metro sert le bundle web en script classique, mais retenait le build ESM de zustand 5 (condition `import`), qui contient `import.meta.env` → `SyntaxError`, rien ne montait. Correction dans `mobile/metro.config.js` : `resolver.unstable_conditionNames = ["require", "react-native", "browser"]`, les paquets retombent sur leur build CommonJS. Vérifié : plus aucune occurrence de `import.meta` hors commentaires, le bundle se parse comme script classique (l'ancien échouait à la ligne 106954), exports `android`, `ios` et `web` verts.
2. Chargement infini : `expo-secure-store` n'a pas d'implémentation web (`export default {}`), la lecture du stockage échouait et `hydrated` ne passait jamais à `true`. Deux corrections dans `mobile/src/store/auth.ts` : `onRehydrateStorage` marque désormais l'hydratation terminée que la lecture réussisse ou non (un échec de stockage ne bloque plus l'application, y compris sur natif) ; **décision du propriétaire du 2026-09-10** : sur le web, les jetons restent en mémoire de l'onglet (jamais `localStorage`, SPECS D-15 intact sur natif) — un rechargement de page réclame une nouvelle connexion.

Vérification du rendu (Chrome headless, `--dump-dom`) : back-office `http://localhost:5173` affiche l'écran de connexion (33 Ko de DOM) ; application client `http://localhost:8081` affiche « Suivez la réparation de votre véhicule », les champs immatriculation et téléphone et le bouton d'envoi du code.

**Non vérifiable sans development build** : push réel (jeton Expo, réception, deep link), SecureStore natif, permission de notification. Voir la procédure de recette.

---

## 2026-09-09 — Phase C, blocs 4–6 : frontends, seed, scénario d'acceptation

**État : Node.js absent de la machine** (choix du propriétaire : installation à sa charge). Conséquences précises :
- `shared/api/src/schema.d.ts` **non généré** (`make api-client`), donc `web/` et `mobile/` **ni construits, ni typés, ni exécutés** dans cette session. Leur code est écrit contre le contrat `openapi.json` figé ; première commande à lancer après installation de Node : `make api-client`, puis `cd web && npm install && npm run typecheck && npm run test`, puis `cd mobile && npm install && npm run typecheck`.
- Les critères « back-office utilisable sur téléphone » et « push réel reçu » restent **non vérifiés ici**.

**Fait**
- `web/` (spec_FE_11–13) : Vite + React 19 + TypeScript strict + Tailwind v4 ; `react-i18next` (catalogue `fr`, lint `i18next/no-literal-string`) ; jeton d'accès en mémoire + refresh par cookie `HttpOnly` avec `X-Requested-With` ; gardes de route côté client (confort) ; liste des dossiers (recherche, portée, filtre étape, retards, groupement par étape) avec **« Avancer → étape » + feuille de confirmation = deux interactions**, `STALE_STATE` géré ; assistant de création (client existant/nouveau, véhicule, saisie structurée de la plaque avec « تونس », date d'entrée, fourchette, étapes non applicables) ; fiche dossier (stepper, chronologie fusionnée des quatre historiques avec corrections mises en évidence, fourchette, règlement, applicabilité, clôture, correction et annulation admin) ; fiches client (édition, ajout de véhicule, réinitialisation d'accès) et véhicule (édition, réaffectation admin, dossier courant, historique) ; admin : vue d'ensemble, comptes (badge des demandes, validation/désactivation/réactivation, création directe), journal des notifications. Cibles tactiles ≥ 44 px, dates en `Africa/Tunis` via `Intl`.
- `mobile/` (spec_FE_14–15) : Expo Router, Zustand persisté dans `expo-secure-store`, client partagé avec refresh + rejeu ; écran plaque + téléphone, écran OTP avec **bouton de développement** (`__DEV__` + `EXPO_PUBLIC_DEV_OTP_ENABLED`) ; véhicules, dossier (stepper avec étapes « non concernées », fourchette présentée comme estimation, règlement, historique aplati), véhicule, réglages (push on/off, déconnexion) ; permission push demandée après connexion, jeton envoyé par `PUT /me/device`, appui sur la notification → écran du dossier.
- Seed (`make seed`, spec_BE_10) : 9 clients (3 avec deux véhicules), 12 véhicules, 12 dossiers (9 ouverts, un par étape), 3 non-applicables, 3 en retard, 2 restitués, 1 annulé, 1 correction admin, 1 fourchette modifiée ; comptes `admin`, `amel` (actif), `karim` (en attente) ; idempotent (test `test_seed_is_realistic_and_idempotent`).
- `scripts/acceptance_v1.ps1` (`make acceptance`) : les dix points du prompt C §6 joués au niveau API contre le serveur local.

**Scénario d'acceptation v1 (prompt C §6) — exécution du 2026-09-09 sur base remise à zéro**

| # | Critère | Résultat |
|---|---|---|
| 1 | Super admin : connexion, `POST /admin/users` (agent actif), inscription d'un second agent, refus 403 avant validation, validation | OK |
| 2 | Agent : connexion, création client + véhicule + dossier (`2026-0001`), second dossier pour un autre client | OK |
| 3 | `PEINTURE` non applicable au diagnostic | OK |
| 4 | Fourchette de sortie saisie | OK |
| 5 | Client : `otp/request` 202 → `/_dev/otp` → `otp/verify` (deux appareils) → `GET /me/vehicles` (le sien seulement) → `PUT /me/device` ; dossier et véhicule d'un autre client → 404 | OK |
| 6 | Deux progressions → 4 push `STATUS_CHANGED` (2 appareils × 2) ; client voit `PEINTURE = NOT_APPLICABLE` ; aucune clé auteur/commentaire/téléphone dans la sérialisation client | OK |
| 7 | Fourchette modifiée → 2 push `RELEASE_WINDOW_CHANGED`, aucun `FAILED`, contenu sans immatriculation | OK |
| 8 | Correction en arrière : agent 403, admin sans commentaire 422, admin avec commentaire 200 ; historique `CREATION, PROGRESSION, PROGRESSION, CORRECTION_ADMIN` avec commentaire ; côté client `CREATION, CHANGEMENT ×3` sans commentaire | OK (voir note) |
| 9 | `revoke-access` → les deux appareils 401, refresh 401 | OK |
| 10 | Lecture SQL directe : téléphone, plaque, code OTP illisibles | OK (sortie ci-dessous) |
| + | Jeton agent sur `/admin/overview` → 403 ; jeton client sur `/repair-orders` → 401 | OK |
| + | Aucun code OTP dans les logs du serveur | OK (sortie ci-dessous) |
| + | Tests : `uv run pytest -q` → 357 verts ; `ruff`, `mypy --strict`, `check_no_float` sans erreur | OK |
| + | Aucun secret dans le dépôt ; `.env.example` fourni ; `.env` ignoré | OK |

Sorties observées (exécution finale, `ECHECS=0`) :
- SQL : `phone_encrypted = v1.JUJ-dFjsUF5-sksP.fKYy…`, `plate_encrypted = v1.0wMEHJvN7lt-5Ovf.d6VV…`, `code_hash` 64 hex, `notification_log.recipient_masked = +216*****456` / `device:3ccea4d4`, 13 lignes (SMS de repli pour le client sans appareil, 4 + 2 + 2 push après enregistrement des appareils, SMS de repli après révocation).
- Logs serveur (153 lignes) : `code present : False`, `numero 20123456 present : False`, aucune plaque dans les lignes `push.simulated` ; seules traces : `sms.simulated to_masked=+216*****456 template=…`.

Note : lors de la première exécution, deux artefacts PowerShell 5.1 (corps envoyé en Latin-1, réponse décodée en Latin-1) ont fait apparaître des échecs sur les accents ; le script envoie et décode désormais en UTF-8 explicite. Le serveur n'a jamais été en cause.

---

## 2026-09-09 — Phase C, bloc 1–3 : API métier, OpenAPI, notifications — Fait

**Décisions prises avec le propriétaire (2026-09-09, répercutées dans SPECS.md)**
- Repli SMS pour les notifications quand le client n'a aucun appareil push (`NOTIFICATION_SMS_FALLBACK_ENABLED`, défaut `true`) — SPECS §11.1 amendé.
- Titre des push : `SAS Auto · {marque modèle}`, jamais la plaque — Q-21 tranchée « non ».
- `POST /admin/users` : création directe d'un agent actif par le super admin — Q-10 tranchée « oui ».
- Node.js absent de la machine : installé par le propriétaire ; frontends et génération du client TS attendent sa disponibilité.

**Fait**
- Schémas `app/api/schemas/orders.py` : entrées (création client/véhicule/dossier, actions), vues staff (`RepairOrderSummary/Detail`, fiches), **vues client sans auteur, commentaire ni téléphone** (`CustomerOrderDetail`, types de transition aplatis en `CHANGEMENT`).
- Services : `references` (compteur annuel atomique `AAAA-NNNN`), `clock` (`Africa/Tunis` via `tzdata`), `customers` (fiches, recherche unifiée téléphone exact / plaque exacte / nom partiel sans accents), `repair_orders` (création transactionnelle §7.5.2, listes filtrées/triées, fiches, présentation), `workflow_actions` (**chaque action passe par `app.domain.workflow` puis écrit l'historique**, verrou `FOR UPDATE`, `expected_status`), `admin_users.create_agent`, `notifications` (déclenchement post-commit en `BackgroundTask`, une ligne `notification_log` par appareil push, repli SMS, mise à jour des résultats, `DeviceNotRegistered` → jeton effacé, journal filtrable, reçus).
- Routeurs : `/repair-orders` (liste, création, détail, advance, applicability, release-window, payment-status, close), `/customers`, `/vehicles`, `/admin` (overview, correct-status, cancel, notifications), `/admin/users` (POST), `/me` (profil, véhicules, dossiers, appareil).
- `ExpoPushSender` réel (`httpx`, lots de 100, tickets, reçus, `NETWORK_ERROR`), CLI `check_push_receipts`, `PUSH_PROVIDER=expo` câblé.
- Export OpenAPI (`make openapi` → `shared/api/openapi.json`, `--check`), paquet `shared/api` (`openapi-typescript` + `openapi-fetch`, MIT) — génération TS à lancer quand Node est disponible.

**Vérification**
- `tests/integration/test_orders_api.py` (11 tests) : création (référence, étapes, historiques), refus (`VEHICLE_HAS_OPEN_ORDER`, `DUPLICATE_PLATE`, `STEP_NOT_CONDITIONAL`, 401), recherche (téléphone local/E.164, plaque en arabe, nom sans accent), filtres statut/retard, tri, progression sautant les étapes non applicables, `STALE_STATE`, `ALREADY_AT_LAST_STEP`, applicabilité par rôle (403 agent hors diagnostic, 422 sans commentaire admin), fourchette (422, `NO_CHANGE`), règlement (retour arrière réservé à l'admin), clôture/correction/annulation (403 agent, 422 sans commentaire, `CORRECTION_ADMIN` distinct, dossier figé sauf règlement), vue d'ensemble (403 agent), `POST /admin/users`, fiches client/véhicule, réaffectation admin uniquement, **historique jamais réécrit**.
- `tests/integration/test_me_and_notifications.py` (4 tests) : client ne voit que ses données (404 ailleurs), **aucune clé interne dans la sérialisation client** (auteur, commentaire, téléphone, coût…), jeton staff refusé sur `/me`, jeton client refusé sur routes staff ; SMS de repli sans appareil, un push par appareil, aucune notification sur le règlement, contenu sans plaque, panne du push → action métier réussie et ligne `FAILED`, `DeviceNotRegistered` → jeton effacé sans révoquer l'appareil.
- `tests/unit/test_expo_push_sender.py` (3 tests) : tickets, erreur réseau, reçus.

**Écarts / expansions signalés**
- Dépendance `tzdata` (Apache-2.0) ajoutée : Windows n'a pas de base IANA système.
- `shared/api/` : répertoire absent de l'arborescence SPECS §11 ; imposé par le bloc 2 du prompt C (client partagé).

---

## 2026-09-08 — Recette phase B — 12 critères d'acceptation

Environnement : Windows 11, Docker Desktop (PostgreSQL 17 dans `sasconnect-db`), uv 0.12, Python 3.12, aucun `make` (équivalents `uv run` du README). Suite automatisée : `uv run pytest -q` → **334 tests verts** (unitaires + intégration sur PostgreSQL réel) ; `ruff`, `mypy --strict`, `scripts/check_no_float.py` sans erreur. Sept commits atomiques (`git log --oneline`).

| # | Critère | Reproduction | Observé |
|---|---|---|---|
| 1 | Migrations depuis une base vide, en une chaîne | `docker compose up -d db` puis `cd backend; uv run alembic upgrade head` (base vide) ; ou `uv run alembic downgrade base; uv run alembic upgrade head` | `Running upgrade -> 0001` ; `alembic check` → « No new upgrade operations detected » ; le harnais de test rejoue `downgrade base` + `upgrade head` à chaque session |
| 2 | `make test` vert | `cd backend; uv run pytest -q` | `334 passed in ~17 s` |
| 3 | Super admin initial par un mécanisme documenté | `$env:SASCONNECT_SUPERADMIN_PASSWORD='…'; uv run python -m app.cli.create_superadmin --username admin --full-name "Gérant"` (sinon saisie masquée au terminal) | `Super admin 'admin' créé (id f545af79-…)` ; second appel → `L'identifiant 'admin' existe déjà.` (code 1). Aucun mot de passe dans le code ni dans le dépôt |
| 4 | Super admin → compte agent → validation → connexion agent | `scripts/recette_phase_b.ps1` (ou les `curl` du README) | `register agent1` 201 `EN_ATTENTE_VALIDATION` ; `login admin` 200 ; `GET /admin/users?status=EN_ATTENTE_VALIDATION` 200 (1 élément) ; `validate` 200 `ACTIF` ; `login agent1` 200 ; `agent1 GET /admin/users` 403 |
| 5 | Agent non validé refusé | `login agent1` avant validation | HTTP 403 `ACCOUNT_NOT_ACTIVE` (`details.status = EN_ATTENTE_VALIDATION`) ; test `test_pending_account_cannot_login_even_with_right_password` |
| 6 | Client fictif inséré manuellement, authentification bout en bout | `uv run python -m app.cli.create_customer --author admin --first-name Amine --last-name "Ben Salah" --phone 20123456 --plate "123 TU 4567" --make Peugeot --model 208` puis `otp/request` 202 → `GET /_dev/otp?phone=20123456` 200 `{"code":"519598"}` → `otp/verify` 200 (access + refresh + device_id) → `PUT /me/device` 204 | Observé tel quel ; rejeu du même code → 401 |
| 7 | Rate limiting bloquant, envoi et vérification | Même numéro : 4e `otp/request` en 15 min → 429, `Retry-After: 900` ; 16e `otp/verify` → 429 (statuts observés `401×11, 429×5` après 4 vérifications préalables) ; par IP : tests `test_send_rate_limit_per_ip_counts_unknown_plates`, `test_verify_rate_limit_per_ip` | En base : `otp_attempt` = SEND ISSUED 4 / RATE_LIMITED 7, VERIFY WRONG_CODE 7 / LOCKED 7 / RATE_LIMITED 5 / SUCCESS 1 |
| 8 | Plaque inexistante ≡ plaque existante + mauvais téléphone | Trois `otp/request` (connue, plaque inconnue, mauvais téléphone) | Trois fois HTTP 202 `{"message_key":"auth.otp.sent_if_match"}` ; corps identiques hors `request_id` (`True` dans le script) ; en base : 2 challenges fantômes (`matched = f`) sur 3, un seul SMS journalisé. Côté vérification : test `test_all_verification_failures_share_one_error` (aucun challenge / fantôme / mauvais code / expiré → même 401) |
| 9 | Révocation déconnecte tous les appareils | `POST /admin/customers/<id>/revoke-access` (super admin) | 204 ; `PUT /me/device` → 401 ; `refresh` → 401 ; `customer_device.revoked_reason = ADMIN_RESET`, `push_token` effacé ; test à deux appareils `test_admin_revoke_access_disconnects_all_devices` |
| 10 | Téléphone, plaque, OTP illisibles en SQL | `docker exec sasconnect-db psql -U sasconnect_owner -d sasconnect -c "select phone_encrypted, phone_hash from customer" -c "select plate_encrypted, plate_hash from vehicle" -c "select code_hash from otp_challenge"` | `phone_encrypted = v1.9qvUIWaxhWzLbCXM.fftHBZ…` ; `plate_encrypted = v1.lc3qrFvyUheQ4Vik.lF_kYV…` ; hash 64 hex ; `code_hash` 64 hex ; `password_hash = $argon2id$v=19$m=65536,t=3,p=1$…` ; test `test_pii_and_otp_are_unreadable_in_database_and_logs` |
| 11 | Aucun code OTP dans les logs | Grep du fichier de sortie uvicorn après le parcours complet (52 lignes) | `code present : False` ; `+21620123456 present : False` ; ligne SMS : `sms.simulated to_masked=+216*****456 template=OTP_CODE notification_log_id=…`. **Défaut trouvé et corrigé** : la ligne d'accès uvicorn de `GET /_dev/otp?phone=20123456` exposait le numéro en clair ; le filtre de logs masque désormais les paramètres `phone`, `plate`, `code`, `token` des URL (test `test_masking_filter_hides_query_parameters_in_access_logs`) |
| 12 | `_ai/ARCHITECTURE.md` et `_ai/PROGRESS.md` à jour | Ce fichier, `ARCHITECTURE.md`, `SPECS_INDEX.md`, `PROJECT_STRUCTURE.md` | Réécrits à l'état réel à la fin de la phase |

Nettoyage après recette : le parcours laisse dans `sasconnect` un super admin `admin`, un agent `agent1`, un client et son véhicule, des challenges OTP et des tentatives. `docker compose down -v` puis `docker compose up -d db` + `alembic upgrade head` remettent une base vierge.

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
