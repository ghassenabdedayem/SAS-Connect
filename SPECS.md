# SAS-Connect — Spécification fondatrice (v1)

| | |
|---|---|
| Statut | **Brouillon soumis à validation** — aucune implémentation ne démarre avant validation des questions de la section 13 |
| Date | 2026-09-08 |
| Périmètre | v1, exécution 100 % locale |
| Langue | Documentation et interface en français ; identifiants de code, tables et routes en anglais |

Ce document est la **source de vérité** du projet. En cas de conflit entre ce document et un autre fichier (`CLAUDE.md`, `_ai/*`, code), ce document prévaut, et l'autre fichier doit être corrigé.

Conventions de lecture :
- **[Q-nn]** renvoie à une question ouverte de la section 13. La spec propose un défaut ; le défaut s'applique si la question reste sans réponse.
- **[D-nn]** renvoie à une décision de la section 14.
- **⚠ Expansion** signale un élément que j'ajoute au-delà de la lettre du prompt, avec sa justification. **⚠ Désaccord** signale un point où je m'écarte du prompt ou le conteste.

---

## Sommaire

1. [Objet et périmètre](#1-objet-et-périmètre)
2. [Glossaire métier](#2-glossaire-métier)
3. [Rôles et matrice rôle × permission](#3-rôles-et-matrice-rôle--permission)
4. [Schéma de données complet](#4-schéma-de-données-complet)
5. [Énumérations](#5-énumérations)
6. [Machine à états](#6-machine-à-états)
7. [Contrat d'API](#7-contrat-dapi)
8. [Authentification et sécurité](#8-authentification-et-sécurité)
9. [Chiffrement et normalisation](#9-chiffrement-et-normalisation)
10. [Abstractions](#10-abstractions)
11. [Notifications](#11-notifications)
12. [Découpage en specs numérotées](#12-découpage-en-specs-numérotées)
13. [Questions ouvertes](#13-questions-ouvertes)
14. [Décisions prises](#14-décisions-prises)

---

## 1. Objet et périmètre

### 1.1 Objet

SAS-Connect donne aux clients de SAS Auto (atelier de carrosserie, Sfax) une visibilité autonome sur l'avancement de la réparation de leur véhicule et sur la date de sortie prévue, afin de réduire les appels entrants à l'accueil. Il fournit à l'atelier un outil de suivi de dossier simple, et au gérant une vue d'ensemble et des pouvoirs de correction.

### 1.2 Dans le périmètre v1

| Bloc | Contenu |
|---|---|
| Backend | API FastAPI, domaine isolé (machine à états, normalisation, chiffrement), PostgreSQL avec migrations Alembic versionnées, tests |
| Interface atelier (web, rôle `AGENT`) | Recherche, création client/véhicule/dossier, fiche véhicule, avancement d'étape en 2 interactions, applicabilité au diagnostic puis validation à la sortie du diagnostic, fourchette de sortie, statut de règlement, clôture à la restitution |
| Interface admin (web, rôle `SUPER_ADMIN`) | Tout l'atelier + vue d'ensemble avec retards, historique complet, correction de statut commentée, annulation, gestion des comptes agents, réinitialisation de l'accès client, journal des notifications |
| Interface client (mobile Expo, rôle `CLIENT`) | Lecture seule : véhicules, progression visuelle, fourchette de sortie, règlement, historique, notifications push |
| Authentification | Client : plaque + téléphone + OTP SMS (SMS simulé localement). Agents/admin : identifiant + mot de passe Argon2id, validation des comptes par le super admin |
| Chiffrement | Chiffrement applicatif réversible du téléphone et de l'immatriculation, index de recherche par hash à pepper, OTP haché à sens unique |
| Notifications | Push réel via Expo ; SMS simulé ; journal des envois |
| Abstractions | Fournisseur de clés, envoi SMS, envoi push : interface + implémentation locale sélectionnée par configuration |
| Outillage local | Docker Compose (PostgreSQL), Makefile, jeu de démonstration, documentation |

### 1.3 Hors périmètre v1 (ne pas implémenter)

Déploiement cloud (GCP, Cloud Run, Cloud SQL) · Envoi de SMS réels (passerelle non sélectionnée) · Google Cloud KMS · Facturation, devis chiffrés, stock, comptabilité · Intégration au logiciel HFSQL du garage · Multi-tenant / multi-garage · Version arabe de l'interface (mais l'i18n est en place dès la v1) · File d'attente / worker de tâches · Notifications e-mail · Web push pour le back-office.

### 1.4 Expansions de périmètre que j'ai introduites (⚠ à valider)

Chacune est motivée par une règle du prompt ; aucune n'est gratuite.

| # | Ajout | Justification |
|---|---|---|
| E1 | Table `payment_status_history` (append-only) | « Toute écriture métier porte un auteur identifiable » : sans historique, l'auteur d'un changement de règlement serait écrasé au changement suivant |
| E2 | Table `step_applicability_history` (append-only) | Le prompt exige que la modification d'applicabilité soit « tracée » |
| E3 | Table `staff_login_attempt` + rate limiting du login agent | Le prompt n'exige le rate limiting que sur l'OTP ; un login par mot de passe non limité est une faille évidente |
| E4 | Actions « clôturer » (restitution) et « annuler » un dossier | Nécessaires pour répondre à [Q-04] et [Q-06] ; désactivables si la réponse est « non » |
| E5 | Modification d'une fiche client / véhicule par un agent | Le prompt ne mentionne que la création ; corriger une faute de frappe dans un téléphone est indispensable à l'accueil |
| E6 | Réactivation d'un compte agent désactivé | Symétrique de la désactivation, coût nul |
| E7 | Commandes CLI `create-superadmin`, `purge-auth-data`, `check-push-receipts` | Amorçage du premier compte, hygiène des tables d'authentification, diagnostic des push |
| E8 | Route `GET /health` | Nécessaire à Docker Compose et aux tests |
| E9 | Table `reference_sequence` | Génération de la référence lisible de dossier sans trou ni collision |

### 1.5 Préparation multi-tenant (sans construction)

Aucune colonne `organization_id` en v1. Le schéma est conçu pour l'ajout ultérieur sans réécriture : clés primaires UUID (jamais de clé naturelle), toutes les contraintes d'unicité métier sont listées en 4.4 avec la forme qu'elles prendront après ajout de `organization_id`, aucune logique ne repose sur l'unicité globale d'un nom d'utilisateur ou d'une référence.

---

## 2. Glossaire métier

Le vocabulaire ci-dessous fait foi. La colonne « Identifiant » donne le nom utilisé dans le code, les tables et les routes.

| Terme métier (FR) | Identifiant | Définition |
|---|---|---|
| Client | `customer` (table), rôle `CLIENT` | Personne physique propriétaire ou responsable d'un ou plusieurs véhicules. Utilisateur de l'application mobile. Ne peut rien écrire. |
| Véhicule | `vehicle` | Véhicule identifié par son immatriculation, rattaché à exactement un client en v1 [Q-05]. |
| Dossier | `repair_order` | Un passage du véhicule à l'atelier. Un véhicule peut avoir plusieurs dossiers dans le temps, un seul ouvert à la fois par défaut [Q-01]. |
| Référence | `reference` | Identifiant lisible du dossier, communiqué au client et à l'assureur. Format proposé `AAAA-NNNN` [Q-02]. |
| Étape | `step` | L'une des neuf phases du processus de réparation (section 6). |
| Statut (du dossier) | `current_status` | L'étape sur laquelle le dossier se trouve actuellement. Dérivable de l'historique, dénormalisé sur `repair_order`. |
| Étape conditionnelle | `is_conditional` | Étape qui peut ne pas concerner un dossier : `TOLERIE`, `PEINTURE`, `MECANIQUE_ELECTRIQUE`. |
| Étape non applicable | `applicable = false` | Étape conditionnelle déclarée sans objet pour ce dossier. Sautée par la progression, affichée « non concernée » au client. |
| Progression | `PROGRESSION` | Passage du dossier à l'étape applicable suivante. Seule transition autorisée à un agent. |
| Correction (de statut) | `CORRECTION_ADMIN` | Positionnement du dossier sur une étape applicable quelconque, en avant ou en arrière, par le super admin, avec commentaire obligatoire. |
| Fourchette de sortie | `release_min` / `release_max` | Estimation de la date de sortie du véhicule, sous forme d'intervalle de dates (jours). Présentée au client comme une estimation. |
| En retard | `is_late` | Dossier ouvert dont `release_max` est strictement antérieur à la date du jour en `Africa/Tunis`. |
| Statut de règlement | `payment_status` | État du paiement, indépendant de l'étape : `NON_REGLE`, `ACOMPTE_VERSE`, `REGLE`. |
| Clôture | `closed_at` + `closure_reason` | Fin de vie du dossier : restitution du véhicule (`RESTITUE`) ou annulation (`ANNULE`). Irréversible. |
| Restitution | `RESTITUE` | Le client a récupéré son véhicule. Clôture depuis `PRETE` uniquement. |
| Annulation | `ANNULE` | Le dossier est abandonné avant `PRETE`. Super admin, commentaire obligatoire [Q-06]. |
| Agent | rôle `AGENT` | Membre de l'accueil ou de l'administration de l'atelier. Utilisateur du back-office web. |
| Super admin | rôle `SUPER_ADMIN` | Le gérant. Tous les droits d'un agent plus les pouvoirs d'administration et de correction. |
| Utilisateur (staff) | `app_user` | Compte agent ou super admin. Le client n'est **pas** un `app_user`. |
| Demande de compte | `EN_ATTENTE_VALIDATION` | Compte agent créé mais non encore validé par un super admin. Ne peut pas se connecter. |
| Appareil | `customer_device` | Installation de l'application mobile sur un téléphone donné, associée à un client. Porte le jeton push. |
| Session | `refresh_token` | Jeton de rafraîchissement, révocable individuellement. Un client a une session par appareil. |
| OTP | `otp_challenge` | Code à usage unique à 6 chiffres envoyé par SMS pour authentifier un client. |
| Réinitialisation d'accès | `revoke-access` | Action super admin qui révoque toutes les sessions et tous les appareils d'un client. |
| Journal de notifications | `notification_log` | Trace de chaque envoi SMS ou push, avec son résultat. Ne contient jamais de secret. |
| Immatriculation normalisée | `plate_hash` (source) | Forme canonique de la plaque servant uniquement à la comparaison et au hash (section 9). La saisie d'origine est conservée pour l'affichage. |
| Hash de recherche | `*_hash` | HMAC-SHA256 à pepper d'une valeur normalisée, stocké dans une colonne indexée. Permet de retrouver une fiche sans déchiffrer la table. |
| Pepper | `LOOKUP_HASH_PEPPER` | Secret de configuration mélangé au hash de recherche. Jamais dans le code source ni en base. |
| Auteur | `author_user_id` | Le `app_user` responsable d'une écriture métier. Obligatoire sur toute ligne d'historique. |

---

## 3. Rôles et matrice rôle × permission

### 3.1 Rôles

| Rôle | Population | Canal | Type de jeton |
|---|---|---|---|
| `CLIENT` | Clients du garage | Application mobile | JWT `typ=customer` |
| `AGENT` | Accueil, administration | Back-office web | JWT `typ=staff` |
| `SUPER_ADMIN` | Gérant | Back-office web | JWT `typ=staff` |

`SUPER_ADMIN` hérite de toutes les permissions de `AGENT`. Il n'y a pas d'autre héritage.

### 3.2 Matrice rôle × permission

Chaque permission est vérifiée **côté serveur, sur chaque route** (section 7 donne la correspondance route → permission). Le masquage d'un bouton côté front n'est qu'un confort.

| Code | Permission | `CLIENT` | `AGENT` | `SUPER_ADMIN` |
|---|---|:-:|:-:|:-:|
| P01 | Demander / vérifier un OTP, rafraîchir sa session client, se déconnecter | public / propriétaire | – | – |
| P02 | Lire ses propres véhicules et dossiers (ouverts et clos), historique sans auteur ni commentaire | propriétaire | – | – |
| P03 | Enregistrer / mettre à jour le jeton push de son appareil | propriétaire | – | – |
| P04 | Demander la création d'un compte agent | public | public | public |
| P05 | Se connecter / rafraîchir / se déconnecter (staff) | – | ✔ | ✔ |
| P06 | Rechercher et lister les dossiers ouverts | – | ✔ | ✔ |
| P07 | Lire les dossiers clos (détail et historique) | – | ✔ [Q-17] | ✔ |
| P08 | Créer une fiche client, un véhicule, un dossier | – | ✔ | ✔ |
| P09 | Modifier nom / prénom / téléphone d'un client, identité d'un véhicule | – | ✔ | ✔ |
| P10 | Rattacher un véhicule à un autre client | – | – | ✔ |
| P11 | Faire avancer un dossier à l'étape applicable suivante | – | ✔ | ✔ |
| P12 | Marquer une étape conditionnelle non applicable / applicable **pendant** `DIAGNOSTIC` | – | ✔ | ✔ |
| P13 | Modifier l'applicabilité **après** `DIAGNOSTIC` (commentaire facultatif) | – | – | ✔ |
| P14 | Saisir / modifier la fourchette de sortie | – | ✔ | ✔ |
| P15 | Faire progresser le statut de règlement (en avant) | – | ✔ | ✔ |
| P16 | Revenir en arrière sur le statut de règlement (commentaire obligatoire) | – | – | ✔ |
| P17 | Clôturer un dossier `PRETE` (restitution) | – | ✔ [Q-16] | ✔ |
| P18 | Corriger le statut d'un dossier (avant / arrière, commentaire obligatoire) | – | – | ✔ |
| P19 | Annuler un dossier (commentaire obligatoire) | – | – | ✔ |
| P20 | Vue d'ensemble du parc (compteurs, retards) | – | – | ✔ |
| P21 | Lister les comptes staff, valider, désactiver, réactiver | – | – | ✔ |
| P22 | Réinitialiser l'accès d'un client (révoquer tous ses appareils) | – | – | ✔ |
| P23 | Consulter le journal des notifications | – | – | ✔ |
| P25 | Activer ou désactiver un module optionnel (§4.4 bis) | – | – | ✔ |
| P24 | Lire le code OTP en mode développement | dev uniquement | dev uniquement | dev uniquement |

Règles transverses :
- Un jeton `typ=customer` est refusé (401) sur toute route staff, et inversement.
- Un `app_user` dont le statut n'est pas `ACTIF` est refusé (401 `ACCOUNT_NOT_ACTIVE`) sur toute route staff, même avec un jeton valide : le statut est vérifié en base à chaque requête [D-16].
- Un appareil client révoqué est refusé (401) à chaque requête, même avec un jeton d'accès non expiré [D-16].
- Un `CLIENT` qui demande une ressource qui n'est pas la sienne reçoit **404**, jamais 403, pour ne pas révéler l'existence de la ressource.

---

## 4. Schéma de données complet

### 4.1 Conventions

| Sujet | Règle |
|---|---|
| Nommage | `snake_case`, tables au singulier, colonnes explicites. Contraintes nommées : `pk_<table>`, `fk_<table>_<col>`, `uq_<table>_<cols>`, `ck_<table>_<nom>`, `ix_<table>_<cols>`. Convention de nommage déclarée dans `MetaData` SQLAlchemy pour qu'Alembic produise des noms stables. |
| Clé primaire | `id UUID PRIMARY KEY DEFAULT gen_random_uuid()` partout. |
| Horodatage | `TIMESTAMPTZ`, valeur UTC. `created_at NOT NULL DEFAULT now()` sur toute table ; `updated_at` sur les tables mutables, maintenu par l'application. |
| Dates métier | `DATE` (sans heure) pour la date d'entrée et la fourchette de sortie. |
| Énumérations | `VARCHAR(32)` + contrainte `CHECK` nommée, **pas** de type `ENUM` PostgreSQL [D-05]. Valeurs exactes en section 5. |
| Montants | Aucune colonne monétaire en v1. Toute colonne future : `NUMERIC(12,3)` en base, `decimal.Decimal` en Python, `string` dans l'API. Un `float` est un défaut bloquant [D-31]. |
| Données chiffrées | Colonne `<champ>_encrypted TEXT NOT NULL` (format section 9.3) + colonne `<champ>_hash CHAR(64) NOT NULL` indexée. |
| Adresses IP | `INET`. |
| Auteur | `author_user_id UUID NOT NULL REFERENCES app_user(id)` sur toute ligne d'historique ; `created_by_user_id` sur les entités créées par le staff. |
| Suppression | Aucune suppression physique de données métier en v1. Aucune route `DELETE` métier. |
| Append-only | Tables `status_history`, `release_window_history`, `payment_status_history`, `step_applicability_history` : trigger `BEFORE UPDATE OR DELETE` qui lève une exception, **et** privilèges du rôle applicatif limités à `SELECT, INSERT` (4.5). |
| Extensions PostgreSQL | `pg_trgm` et `unaccent` (recherche sur les noms), toutes deux dans `contrib`, licence PostgreSQL. `gen_random_uuid()` est natif depuis PostgreSQL 13. |
| Version | PostgreSQL 17 (image officielle). |

### 4.2 Relations

```
customer 1 ──< vehicle 1 ──< repair_order 1 ──< repair_order_step
                                    │
                                    ├──< status_history
                                    ├──< release_window_history
                                    ├──< payment_status_history
                                    ├──< step_applicability_history
                                    └──< notification_log (optionnel)
customer 1 ──< customer_device 1 ──< refresh_token (customer)
app_user 1 ──< refresh_token (staff)
app_user ──(auteur)──> toutes les tables d'historique et entités créées
otp_challenge ──< otp_attempt
```

### 4.3 Tables

#### `customer`

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `first_name` | VARCHAR(100) | NOT NULL, `CHECK (length(btrim(first_name)) > 0)` | En clair (recherche) [D-24] |
| `last_name` | VARCHAR(100) | NOT NULL, même CHECK | En clair |
| `phone_encrypted` | TEXT | NOT NULL | Téléphone **normalisé E.164** chiffré (9.2) |
| `phone_hash` | CHAR(64) | NOT NULL | HMAC du téléphone normalisé. **Non unique** [Q-05] |
| `preferred_language` | VARCHAR(5) | NOT NULL DEFAULT `'fr'`, `CHECK IN ('fr','ar')` | Langue des notifications ; seule `fr` est rendue en v1 |
| `created_by_user_id` | UUID | NOT NULL, FK `app_user` | |
| `created_at` / `updated_at` | TIMESTAMPTZ | NOT NULL | |

Index : `ix_customer_phone_hash (phone_hash)` ; `ix_customer_name_trgm` GIN `gin_trgm_ops` sur `unaccent(lower(last_name || ' ' || first_name))` (index d'expression ; `unaccent` doit être déclarée `IMMUTABLE` via une fonction wrapper, ce que la migration crée).

#### `vehicle`

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `customer_id` | UUID | NOT NULL, FK `customer` | Un seul client par véhicule en v1 [Q-05] |
| `plate_encrypted` | TEXT | NOT NULL | **Saisie d'origine** (trim uniquement), chiffrée, pour l'affichage |
| `plate_hash` | CHAR(64) | NOT NULL, **UNIQUE** | HMAC de la plaque **normalisée** (9.1) [Q-09] |
| `make` | VARCHAR(60) | NOT NULL | Marque |
| `model` | VARCHAR(60) | NOT NULL | Modèle |
| `color` | VARCHAR(40) | NULL | |
| `year` | SMALLINT | NULL, `CHECK (year BETWEEN 1950 AND 2100)` | |
| `created_by_user_id` | UUID | NOT NULL, FK `app_user` | |
| `created_at` / `updated_at` | TIMESTAMPTZ | NOT NULL | |

Index : `uq_vehicle_plate_hash (plate_hash)` ; `ix_vehicle_customer_id (customer_id)`.

#### `repair_order`

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `vehicle_id` | UUID | NOT NULL, FK `vehicle` | |
| `reference` | VARCHAR(20) | NOT NULL, UNIQUE | Format [Q-02], généré par le serveur |
| `entry_date` | DATE | NOT NULL | Date d'entrée à l'atelier, saisie (défaut : aujourd'hui en `Africa/Tunis`) |
| `current_status` | VARCHAR(32) | NOT NULL, `CHECK` enum `OrderStatus` | Dénormalisé ; source de vérité = `status_history` |
| `payment_status` | VARCHAR(32) | NOT NULL DEFAULT `'NON_REGLE'`, `CHECK` enum `PaymentStatus` | |
| `release_min` | DATE | NULL | |
| `release_max` | DATE | NULL | `CHECK ((release_min IS NULL) = (release_max IS NULL))`, `CHECK (release_min <= release_max)` |
| `closed_at` | TIMESTAMPTZ | NULL | Écrit une seule fois |
| `closed_by_user_id` | UUID | NULL, FK `app_user` | |
| `closure_reason` | VARCHAR(32) | NULL, `CHECK` enum `ClosureReason` | `CHECK ((closed_at IS NULL) = (closure_reason IS NULL) AND (closed_at IS NULL) = (closed_by_user_id IS NULL))` |
| `created_by_user_id` | UUID | NOT NULL, FK `app_user` | |
| `created_at` / `updated_at` | TIMESTAMPTZ | NOT NULL | |

Index :
- `uq_repair_order_reference (reference)`
- `uq_repair_order_vehicle_open (vehicle_id) WHERE closed_at IS NULL` — **un seul dossier ouvert par véhicule** [Q-01] ; à supprimer si la réponse est « plusieurs »
- `ix_repair_order_open_status (current_status) WHERE closed_at IS NULL`
- `ix_repair_order_open_release_max (release_max) WHERE closed_at IS NULL` (détection des retards)
- `ix_repair_order_vehicle_id (vehicle_id)`

Trigger `trg_repair_order_closure_immutable` : `BEFORE UPDATE`, lève une exception si `OLD.closed_at IS NOT NULL` et que l'une des colonnes autres que `payment_status`, `updated_at` change (un dossier clos ne bouge plus, sauf son règlement — l'assureur paie souvent après la restitution).

#### `repair_order_step`

Les neuf étapes sont insérées à la création du dossier.

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `repair_order_id` | UUID | NOT NULL, FK `repair_order` | |
| `step` | VARCHAR(32) | NOT NULL, `CHECK` enum `OrderStatus` | |
| `position` | SMALLINT | NOT NULL, `CHECK (position BETWEEN 1 AND 9)` | Ordre du processus (section 6) |
| `is_conditional` | BOOLEAN | NOT NULL | Vrai pour `TOLERIE`, `PEINTURE`, `MECANIQUE_ELECTRIQUE` |
| `applicable` | BOOLEAN | NOT NULL DEFAULT true | `CHECK (is_conditional OR applicable)` |
| `updated_at` | TIMESTAMPTZ | NOT NULL | |

Contraintes : `uq_repair_order_step_step (repair_order_id, step)`, `uq_repair_order_step_position (repair_order_id, position)`.

#### `status_history` — append-only

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `repair_order_id` | UUID | NOT NULL, FK | |
| `from_status` | VARCHAR(32) | NULL, `CHECK` enum | NULL uniquement pour `CREATION` |
| `to_status` | VARCHAR(32) | NOT NULL, `CHECK` enum | Pour `CLOTURE` / `ANNULATION` : égal à `from_status` |
| `transition_type` | VARCHAR(32) | NOT NULL, `CHECK` enum `TransitionType` | |
| `comment` | TEXT | NULL | `CHECK (transition_type NOT IN ('CORRECTION_ADMIN','ANNULATION') OR length(btrim(comment)) >= 1)` |
| `author_user_id` | UUID | NOT NULL, FK `app_user` | |
| `occurred_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() | |

Index : `ix_status_history_order_time (repair_order_id, occurred_at)`.

#### `release_window_history` — append-only

| Colonne | Type | Contraintes |
|---|---|---|
| `id` | UUID | PK |
| `repair_order_id` | UUID | NOT NULL, FK |
| `min_before` / `max_before` | DATE | NULL (première saisie) |
| `min_after` / `max_after` | DATE | NOT NULL, `CHECK (min_after <= max_after)` |
| `author_user_id` | UUID | NOT NULL, FK `app_user` |
| `occurred_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() |

Index : `ix_release_window_history_order_time (repair_order_id, occurred_at)`.

#### `payment_status_history` — append-only (⚠ Expansion E1)

| Colonne | Type | Contraintes |
|---|---|---|
| `id` | UUID | PK |
| `repair_order_id` | UUID | NOT NULL, FK |
| `from_status` | VARCHAR(32) | NOT NULL, `CHECK` enum `PaymentStatus` |
| `to_status` | VARCHAR(32) | NOT NULL, `CHECK` enum, `CHECK (from_status <> to_status)` |
| `comment` | TEXT | NULL ; obligatoire pour un retour en arrière (vérifié par l'application, l'ordre étant une notion de domaine) |
| `author_user_id` | UUID | NOT NULL, FK |
| `occurred_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() |

Index : `ix_payment_status_history_order_time (repair_order_id, occurred_at)`.

#### `step_applicability_history` — append-only (⚠ Expansion E2)

| Colonne | Type | Contraintes |
|---|---|---|
| `id` | UUID | PK |
| `repair_order_id` | UUID | NOT NULL, FK |
| `step` | VARCHAR(32) | NOT NULL, `CHECK` enum `OrderStatus` |
| `applicable_before` / `applicable_after` | BOOLEAN | NOT NULL, `CHECK (applicable_before <> applicable_after)` |
| `phase` | VARCHAR(32) | NOT NULL, `CHECK` enum `ApplicabilityPhase` |
| `comment` | TEXT | NULL, `CHECK (phase <> 'CORRECTION_ADMIN' OR length(btrim(comment)) >= 1)` |
| `author_user_id` | UUID | NOT NULL, FK |
| `occurred_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() |

#### `app_user`

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `username` | VARCHAR(32) | NOT NULL, UNIQUE, `CHECK (username ~ '^[a-z0-9][a-z0-9._-]{2,31}$')` | Minuscules imposées par l'application |
| `full_name` | VARCHAR(120) | NOT NULL | Affiché comme auteur dans les historiques |
| `password_hash` | TEXT | NOT NULL | Chaîne PHC Argon2id |
| `role` | VARCHAR(32) | NOT NULL, `CHECK IN ('AGENT','SUPER_ADMIN')` | Le rôle `CLIENT` n'existe pas dans cette table |
| `status` | VARCHAR(32) | NOT NULL, `CHECK` enum `UserStatus` | |
| `validated_by_user_id` | UUID | NULL, FK `app_user` | |
| `validated_at` | TIMESTAMPTZ | NULL | `CHECK ((validated_at IS NULL) = (validated_by_user_id IS NULL))` |
| `deactivated_by_user_id` | UUID | NULL, FK `app_user` | |
| `deactivated_at` | TIMESTAMPTZ | NULL | |
| `last_login_at` | TIMESTAMPTZ | NULL | |
| `created_at` / `updated_at` | TIMESTAMPTZ | NOT NULL | |

Index : `uq_app_user_username (username)`, `ix_app_user_status (status)`.

#### `customer_device`

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | Valeur du claim `did` du JWT client |
| `customer_id` | UUID | NOT NULL, FK `customer` | |
| `platform` | VARCHAR(16) | NOT NULL, `CHECK IN ('IOS','ANDROID')` | |
| `device_name` | VARCHAR(80) | NULL | Modèle déclaré par l'app |
| `push_token` | TEXT | NULL | Jeton Expo `ExponentPushToken[...]` |
| `push_token_updated_at` | TIMESTAMPTZ | NULL | |
| `push_disabled_reason` | VARCHAR(32) | NULL, `CHECK IN ('DEVICE_NOT_REGISTERED','INVALID_TOKEN')` | Positionné quand Expo rejette le jeton ; le jeton est alors mis à NULL |
| `last_seen_at` | TIMESTAMPTZ | NOT NULL | Mis à jour au plus une fois par heure par requête authentifiée |
| `revoked_at` | TIMESTAMPTZ | NULL | Appareil révoqué = plus aucune requête acceptée |
| `revoked_reason` | VARCHAR(32) | NULL, `CHECK` enum `RevocationReason` | |
| `created_at` | TIMESTAMPTZ | NOT NULL | |

Index : `ix_customer_device_customer (customer_id)`, `uq_customer_device_push_token_active (push_token) WHERE push_token IS NOT NULL AND revoked_at IS NULL`.

#### `refresh_token`

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `subject_type` | VARCHAR(16) | NOT NULL, `CHECK IN ('STAFF','CUSTOMER')` | |
| `user_id` | UUID | NULL, FK `app_user` | |
| `customer_id` | UUID | NULL, FK `customer` | |
| `device_id` | UUID | NULL, FK `customer_device` | |
| `family_id` | UUID | NOT NULL | Chaîne de rotation ; = `device_id` pour un client, aléatoire par session staff |
| `token_hash` | CHAR(64) | NOT NULL, UNIQUE | SHA-256 du jeton (entropie suffisante, pas de pepper nécessaire) |
| `expires_at` | TIMESTAMPTZ | NOT NULL | |
| `last_used_at` | TIMESTAMPTZ | NULL | |
| `replaced_by_id` | UUID | NULL, FK `refresh_token` | Renseigné à la rotation |
| `revoked_at` | TIMESTAMPTZ | NULL | |
| `revoked_reason` | VARCHAR(32) | NULL, `CHECK` enum `RevocationReason` | |
| `created_ip` | INET | NULL | |
| `user_agent` | VARCHAR(255) | NULL | |
| `created_at` | TIMESTAMPTZ | NOT NULL | |

Contrainte : `ck_refresh_token_subject` — `(subject_type='STAFF' AND user_id IS NOT NULL AND customer_id IS NULL AND device_id IS NULL) OR (subject_type='CUSTOMER' AND customer_id IS NOT NULL AND device_id IS NOT NULL AND user_id IS NULL)`.
Index : `uq_refresh_token_hash`, `ix_refresh_token_family (family_id)`, `ix_refresh_token_user (user_id)`, `ix_refresh_token_customer (customer_id)`.

#### `otp_challenge`

Une ligne par demande de code, **y compris quand plaque + téléphone ne correspondent à rien** (challenge fantôme, [D-11]) : le chemin de code, la durée et les écritures sont identiques dans les deux cas.

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | Entre dans le calcul du hash du code |
| `phone_hash` | CHAR(64) | NOT NULL | |
| `plate_hash` | CHAR(64) | NOT NULL | |
| `customer_id` | UUID | NULL, FK `customer` | NULL = fantôme |
| `vehicle_id` | UUID | NULL, FK `vehicle` | NULL = fantôme |
| `code_hash` | CHAR(64) | NOT NULL | HMAC-SHA256 (9.4). Pour un fantôme : hash d'un code aléatoire jamais envoyé |
| `expires_at` | TIMESTAMPTZ | NOT NULL | |
| `verify_attempts` | SMALLINT | NOT NULL DEFAULT 0 | |
| `max_attempts` | SMALLINT | NOT NULL | Copie de la config au moment de l'émission |
| `consumed_at` | TIMESTAMPTZ | NULL | Renseigné à la vérification réussie |
| `locked_at` | TIMESTAMPTZ | NULL | Renseigné quand `verify_attempts >= max_attempts` ou sur réinitialisation d'accès |
| `superseded_at` | TIMESTAMPTZ | NULL | Renseigné quand un nouveau challenge est émis pour le même couple |
| `request_ip` | INET | NULL | |
| `created_at` | TIMESTAMPTZ | NOT NULL | |

Index : `ix_otp_challenge_lookup (phone_hash, plate_hash, created_at DESC)`.

#### `otp_attempt` — append-only (privilèges), journal du rate limiting

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `kind` | VARCHAR(16) | NOT NULL, `CHECK IN ('SEND','VERIFY')` | |
| `phone_hash` | CHAR(64) | NOT NULL | |
| `ip` | INET | NOT NULL | |
| `challenge_id` | UUID | NULL, FK `otp_challenge` | |
| `outcome` | VARCHAR(32) | NOT NULL, `CHECK` enum `OtpOutcome` | |
| `occurred_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() | |

Index : `ix_otp_attempt_phone (phone_hash, kind, occurred_at DESC)`, `ix_otp_attempt_ip (ip, kind, occurred_at DESC)`. Toute demande est enregistrée, **qu'elle corresponde ou non à un véhicule et qu'elle soit ou non rejetée par le rate limiting** : le comptage ne doit pas dépendre de l'existence de la plaque, sinon le rate limiting lui-même devient un oracle d'énumération.

#### `staff_login_attempt` — append-only (⚠ Expansion E3)

| Colonne | Type | Contraintes |
|---|---|---|
| `id` | UUID | PK |
| `username` | VARCHAR(32) | NOT NULL (minuscules ; le compte peut ne pas exister) |
| `ip` | INET | NOT NULL |
| `outcome` | VARCHAR(32) | NOT NULL, `CHECK IN ('SUCCESS','BAD_CREDENTIALS','NOT_ACTIVE','RATE_LIMITED')` |
| `occurred_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() |

Index : `ix_staff_login_attempt_user (username, occurred_at DESC)`, `ix_staff_login_attempt_ip (ip, occurred_at DESC)`.

#### `notification_log`

| Colonne | Type | Contraintes | Notes |
|---|---|---|---|
| `id` | UUID | PK | |
| `channel` | VARCHAR(16) | NOT NULL, `CHECK IN ('SMS','PUSH')` | |
| `provider` | VARCHAR(32) | NOT NULL | `LOG`, `EXPO` (valeur de la config au moment de l'envoi) |
| `template_key` | VARCHAR(64) | NOT NULL | Clé du catalogue (section 11) |
| `customer_id` | UUID | NOT NULL, FK `customer` | Aucune ligne n'est créée pour un challenge fantôme (rien n'est envoyé) |
| `device_id` | UUID | NULL, FK `customer_device` | Push uniquement |
| `repair_order_id` | UUID | NULL, FK | |
| `recipient_masked` | VARCHAR(64) | NOT NULL | Téléphone masqué (`+216*****678`) ou `device:<8 premiers hex de l'id>` |
| `payload` | JSONB | NOT NULL DEFAULT `'{}'` | Variables du gabarit, **jamais de secret** (pas de code OTP, pas de téléphone en clair) |
| `status` | VARCHAR(32) | NOT NULL, `CHECK` enum `NotificationStatus` | |
| `provider_message_id` | VARCHAR(128) | NULL | Ticket Expo |
| `error_code` | VARCHAR(64) | NULL | Ex. `DeviceNotRegistered`, `MessageRateExceeded`, `NETWORK_ERROR` |
| `error_message` | TEXT | NULL | Tronqué à 1 000 caractères |
| `created_at` | TIMESTAMPTZ | NOT NULL | |
| `sent_at` | TIMESTAMPTZ | NULL | |
| `updated_at` | TIMESTAMPTZ | NOT NULL | Mis à jour par le contrôle des reçus |

Index : `ix_notification_log_order (repair_order_id, created_at DESC)`, `ix_notification_log_status_time (status, created_at DESC)`, `ix_notification_log_customer (customer_id, created_at DESC)`.

#### `reference_sequence` (⚠ Expansion E9)

| Colonne | Type | Contraintes |
|---|---|---|
| `year` | SMALLINT | PK |
| `last_number` | INTEGER | NOT NULL DEFAULT 0 |

Utilisation : `SELECT ... FOR UPDATE` puis incrément dans la transaction de création du dossier. Format de référence [Q-02].

### 4.4 Contraintes d'unicité et préparation multi-tenant

| Contrainte v1 | Forme après ajout de `organization_id` |
|---|---|
| `uq_app_user_username (username)` | `(organization_id, username)` |
| `uq_vehicle_plate_hash (plate_hash)` | `(organization_id, plate_hash)` |
| `uq_repair_order_reference (reference)` | `(organization_id, reference)` |
| `reference_sequence (year)` | `(organization_id, year)` |
| `uq_customer_device_push_token_active` | inchangée (un jeton push est mondial) |

Les tables qui recevront `organization_id` : `customer`, `vehicle`, `repair_order`, `app_user`, `notification_log`, `reference_sequence`. Les tables enfants restent rattachées par leur FK. Aucune requête ne doit joindre deux dossiers sans passer par ces racines.

### 4.4 bis Modules optionnels (`app_setting`)

Certaines fonctions de l'application sont désactivables par le super admin quand l'atelier
les traite dans un autre système. En v1, un seul module est concerné : le **statut de
règlement**.

#### `app_setting` — mutable

| Colonne | Type | Contraintes |
|---|---|---|
| `key` | VARCHAR(64) | PK |
| `value` | BOOLEAN | NOT NULL |
| `updated_by_user_id` | UUID | FK `app_user(id)`, NULL tant que la valeur n'a pas été changée |
| `updated_at` | TIMESTAMPTZ | NOT NULL DEFAULT `now()` |

Clés v1 : `payment_module_enabled` (valeur initiale `true`, pour ne rien changer au
comportement d'une base existante).

Ce n'est pas une donnée métier : la table est mutable, sans historique append-only, et ne
porte que l'auteur et la date du dernier changement.

**Effet de la désactivation du module de règlement :**

- `PUT /repair-orders/{id}/payment-status` répond `403 MODULE_DISABLED` ;
- le back-office masque le bandeau, la colonne de liste, le formulaire et les entrées de
  règlement de la chronologie ; l'application client masque la carte « Règlement » ;
- **rien n'est supprimé** : `repair_order.payment_status` et `payment_status_history`
  restent en base et réapparaissent tels quels à la réactivation.

Le masquage n'est jamais un contrôle d'accès : le refus est prononcé par le serveur, via une
dépendance de route (règle générale §3.2).

### 4.5 Rôles PostgreSQL et privilèges

| Rôle | Usage | Privilèges |
|---|---|---|
| `sasconnect_owner` | Alembic, commandes CLI d'administration (`purge-auth-data`) | Propriétaire du schéma |
| `sasconnect_app` | API | `SELECT, INSERT, UPDATE` sur les tables mutables, `app_setting` comprise ; **`SELECT, INSERT` uniquement** sur `status_history`, `release_window_history`, `payment_status_history`, `step_applicability_history`, `otp_attempt`, `staff_login_attempt` ; aucun `DELETE` nulle part ; `USAGE` sur le schéma |

Les deux rôles sont créés par la migration initiale (mots de passe lus depuis les variables d'environnement au moment de la migration ; en local, `docker-compose` fournit des valeurs de démonstration). La configuration expose `DATABASE_URL` (rôle app) et `MIGRATION_DATABASE_URL` (rôle owner).

### 4.6 Rétention

Aucune purge automatique en v1. La commande CLI `purge-auth-data --older-than 90d` supprime, sous rôle owner, les lignes de `otp_challenge`, `otp_attempt`, `staff_login_attempt` et les `refresh_token` expirés ou révoqués antérieurs au seuil. Les tables d'historique métier ne sont jamais purgées.

---

## 5. Énumérations

Règle [D-03] : les énumérations **métier** portent les valeurs françaises fixées par le prompt ; les énumérations **techniques** sont en anglais. Les valeurs ci-dessous sont celles stockées en base, en `VARCHAR` avec `CHECK`.

### 5.1 `OrderStatus` (étapes du processus) — métier

| Valeur | Position | Conditionnelle | Libellé FR (clé i18n `status.<valeur>`) |
|---|:-:|:-:|---|
| `DIAGNOSTIC` | 1 | non | Diagnostic |
| `DEVIS` | 2 | non | Devis |
| `COMMANDE_PIECES` | 3 | non | Commande des pièces |
| `TOLERIE` | 4 | **oui** | Tôlerie |
| `PEINTURE` | 5 | **oui** | Peinture |
| `MECANIQUE_ELECTRIQUE` | 6 | **oui** | Mécanique / électricité |
| `CONTROLE_QUALITE` | 7 | non | Contrôle qualité |
| `LAVAGE` | 8 | non | Lavage |
| `PRETE` | 9 | non | Prête |

### 5.2 `PaymentStatus` — métier

`NON_REGLE` (ordre 0), `ACOMPTE_VERSE` (1), `REGLE` (2). L'ordre sert à distinguer une progression d'un retour en arrière.

### 5.3 `Role` — métier

`CLIENT`, `AGENT`, `SUPER_ADMIN`. Seuls `AGENT` et `SUPER_ADMIN` existent dans `app_user`.

### 5.4 `UserStatus` — métier

`EN_ATTENTE_VALIDATION`, `ACTIF`, `DESACTIVE`.

### 5.5 `TransitionType` — métier

| Valeur | Sens |
|---|---|
| `CREATION` | Première ligne d'un dossier, `from_status = NULL`, `to_status = DIAGNOSTIC` |
| `PROGRESSION` | Passage à l'étape applicable suivante |
| `CORRECTION_ADMIN` | Positionnement libre par le super admin, commentaire obligatoire |
| `CLOTURE` | Restitution du véhicule (`from = to = PRETE`) |
| `ANNULATION` | Abandon du dossier (`from = to = statut courant`), commentaire obligatoire |

### 5.6 `ClosureReason` — métier

`RESTITUE`, `ANNULE`.

### 5.7 `ApplicabilityPhase` — métier

`DIAGNOSTIC` (marquage initial à la création du dossier et pendant l'étape `DIAGNOSTIC`, y compris la validation à la sortie du diagnostic), `CORRECTION_ADMIN` (après le diagnostic, super admin). Aucune des deux phases n'exige de commentaire [D-40].

### 5.8 `RevocationReason` — technique

`LOGOUT`, `ROTATION`, `TOKEN_REUSE`, `ADMIN_RESET`, `USER_DEACTIVATED`. (`ROTATION` ne s'applique qu'à `refresh_token`.)

### 5.9 `OtpOutcome` — technique

| `kind` | Valeurs |
|---|---|
| `SEND` | `ISSUED` (challenge créé, réel ou fantôme), `COOLDOWN` (demande ignorée, réponse 202), `RATE_LIMITED` |
| `VERIFY` | `SUCCESS`, `WRONG_CODE`, `EXPIRED`, `LOCKED`, `NO_CHALLENGE`, `RATE_LIMITED` |

### 5.10 `NotificationStatus` — technique

`PENDING` (créé, non encore envoyé), `SENT` (accepté par le fournisseur ; pour `LOG` : écrit), `DELIVERED` (reçu Expo `ok`), `FAILED` (erreur fournisseur ou réseau), `UNREGISTERED` (jeton push invalide, appareil désabonné).

### 5.11 `DevicePlatform` — technique

`IOS`, `ANDROID`.

### 5.12 `StepState` (calculé, jamais stocké) — technique

`DONE`, `CURRENT`, `UPCOMING`, `NOT_APPLICABLE`.

---

## 6. Machine à états

Cette section sera implémentée comme un **module de domaine pur** (`backend/app/domain/workflow.py`) : fonctions sans effet de bord, sans accès base, testées unitairement à 100 % de couverture des branches.

### 6.1 Ordre des étapes

```
STEP_ORDER = [DIAGNOSTIC, DEVIS, COMMANDE_PIECES, TOLERIE, PEINTURE,
              MECANIQUE_ELECTRIQUE, CONTROLE_QUALITE, LAVAGE, PRETE]
CONDITIONAL_STEPS = {TOLERIE, PEINTURE, MECANIQUE_ELECTRIQUE}
```

### 6.2 État d'un dossier (entrée des fonctions de domaine)

```
OrderState {
  current_status: OrderStatus
  applicable: dict[OrderStatus, bool]     # les 9 étapes, non conditionnelles toujours True
  payment_status: PaymentStatus
  closed: bool
}
```

### 6.3 Fonction `next_applicable`

```
next_applicable(state) -> OrderStatus | None
  pos = position(state.current_status)
  for step in STEP_ORDER[pos:]:          # étapes strictement après la courante
      if state.applicable[step]: return step
  return None                            # current_status == PRETE
```

`PRETE` est toujours applicable, donc `next_applicable` ne renvoie `None` que depuis `PRETE`.

### 6.4 Table des transitions de statut

Chaque ligne est une action possible. « Garde » liste les conditions vérifiées par le domaine ; toute garde en échec produit l'erreur indiquée (codes en 7.8).

| Action | Rôles | De | Vers | Gardes | Commentaire | Ligne `status_history` | Notif. client |
|---|---|---|---|---|---|---|---|
| `CREATE` | `AGENT`, `SUPER_ADMIN` | — | `DIAGNOSTIC` | Véhicule sans dossier ouvert [Q-01] → `VEHICLE_HAS_OPEN_ORDER` | non | `CREATION` (`from = NULL`) | oui, `ORDER_CREATED` |
| `ADVANCE` | `AGENT`, `SUPER_ADMIN` | `S` | `next_applicable(S)` | `not closed` → `ORDER_CLOSED` ; `S ≠ PRETE` → `ALREADY_AT_LAST_STEP` ; `expected_status == S` → `STALE_STATE` | non | `PROGRESSION` | oui, `STATUS_CHANGED` (ou `ORDER_READY` si `to = PRETE`) |
| `CORRECT` | `SUPER_ADMIN` | `S` | `T` quelconque | `not closed` ; `T ≠ S` → `SAME_STATUS` ; `applicable[T]` → `STEP_NOT_APPLICABLE` | **obligatoire** | `CORRECTION_ADMIN` | oui, `STATUS_CHANGED` / `ORDER_READY` |
| `CLOSE` | `AGENT` [Q-16], `SUPER_ADMIN` | `PRETE` | `PRETE` + `closed(RESTITUE)` | `not closed` ; `S = PRETE` → `INVALID_TRANSITION` | optionnel | `CLOTURE` | oui, `ORDER_CLOSED` |
| `CANCEL` | `SUPER_ADMIN` | `S` | `S` + `closed(ANNULE)` | `not closed` | **obligatoire** | `ANNULATION` | oui, `ORDER_CANCELLED` |

Aucune autre transition n'existe. En particulier :
- Un `AGENT` ne peut **ni reculer, ni sauter** une étape applicable, ni rouvrir un dossier.
- Un dossier clos n'accepte plus aucune transition de statut, aucune modification de fourchette ni d'applicabilité. Seul le statut de règlement reste modifiable.
- La réouverture n'existe pas en v1 : un véhicule qui revient fait l'objet d'un nouveau dossier.

### 6.5 Matrice de progression (`ADVANCE`) selon l'applicabilité

Exemples générés par `next_applicable` ; la matrice complète est un test paramétré.

| Étape courante | Toutes applicables | `TOLERIE`, `PEINTURE` non applicables | `MECANIQUE_ELECTRIQUE` seule non applicable |
|---|---|---|---|
| `DIAGNOSTIC` | `DEVIS` | `DEVIS` | `DEVIS` |
| `DEVIS` | `COMMANDE_PIECES` | `COMMANDE_PIECES` | `COMMANDE_PIECES` |
| `COMMANDE_PIECES` | `TOLERIE` | `MECANIQUE_ELECTRIQUE` | `TOLERIE` |
| `TOLERIE` | `PEINTURE` | — (non atteignable) | `PEINTURE` |
| `PEINTURE` | `MECANIQUE_ELECTRIQUE` | — | `CONTROLE_QUALITE` |
| `MECANIQUE_ELECTRIQUE` | `CONTROLE_QUALITE` | `CONTROLE_QUALITE` | — |
| `CONTROLE_QUALITE` | `LAVAGE` | `LAVAGE` | `LAVAGE` |
| `LAVAGE` | `PRETE` | `PRETE` | `PRETE` |
| `PRETE` | ∅ | ∅ | ∅ |

### 6.6 Table des transitions d'applicabilité

| Action | Rôles | Gardes | Commentaire | Ligne `step_applicability_history` | Notif. client |
|---|---|---|---|---|---|
| `SET_APPLICABILITY` (phase `DIAGNOSTIC`) | `AGENT`, `SUPER_ADMIN` | `not closed` ; `step ∈ CONDITIONAL_STEPS` → `STEP_NOT_CONDITIONAL` ; `current_status = DIAGNOSTIC` → sinon `APPLICABILITY_LOCKED` pour un agent ; valeur différente de l'actuelle → `NO_CHANGE` | facultatif | phase `DIAGNOSTIC` | non [D-20] |
| `SET_APPLICABILITY` (phase `CORRECTION_ADMIN`) | `SUPER_ADMIN` | `not closed` ; `step ∈ CONDITIONAL_STEPS` ; `position(step) > position(current_status)` → sinon `STEP_ALREADY_REACHED` ; valeur différente | facultatif [D-40] | phase `CORRECTION_ADMIN` | non [D-20] |

Aucune de ces deux actions n'exige de commentaire [D-40] : déclarer qu'une étape ne concerne pas un dossier est un constat d'atelier, pas une correction d'erreur. Le commentaire reste accepté et affiché dans la chronologie. La **correction de statut** (`CORRECT`), elle, garde son commentaire obligatoire.

Cycle de vie de l'applicabilité [D-41] :

| Moment | Qui | Action |
|---|---|---|
| Création du dossier | `AGENT`, `SUPER_ADMIN` | `not_applicable_steps` dans le corps de `POST /repair-orders` (§7.9) |
| Pendant l'étape `DIAGNOSTIC` | `AGENT`, `SUPER_ADMIN` | `SET_APPLICABILITY`, autant de fois que nécessaire |
| À la sortie du `DIAGNOSTIC` | `AGENT`, `SUPER_ADMIN` | La feuille de confirmation de l'action « Avancer » depuis `DIAGNOSTIC` **rappelle les trois étapes conditionnelles et leur état, modifiables sur place** avant de confirmer. Exigence de frontend (§12, specs 12 et 13) : le backend reste deux appels distincts (`PUT .../applicability` pour chaque écart, puis `POST .../advance`), sans transaction commune. |
| Après le `DIAGNOSTIC` | `SUPER_ADMIN` | `SET_APPLICABILITY`, étapes non encore atteintes uniquement [D-19] |

Invariant : `current_status` est toujours une étape applicable. Il est garanti par : (1) `CORRECT` refuse une cible non applicable, (2) l'applicabilité ne peut changer que pour des étapes strictement postérieures à la courante. Pour rendre non applicable une étape déjà atteinte, le super admin doit d'abord corriger le statut en arrière.

### 6.7 Table des transitions de règlement

| Transition | Rôles | Commentaire | Autorisée sur dossier clos |
|---|---|---|---|
| `NON_REGLE → ACOMPTE_VERSE`, `NON_REGLE → REGLE`, `ACOMPTE_VERSE → REGLE` | `AGENT`, `SUPER_ADMIN` | non | **oui** |
| Toute transition vers un ordre inférieur | `SUPER_ADMIN` | **obligatoire** | **oui** |
| Même valeur | — | → `NO_CHANGE` | — |

Aucune notification client sur le règlement [D-20] [Q-12].

### 6.8 Fourchette de sortie

| Action | Rôles | Gardes | Historique | Notif. client |
|---|---|---|---|---|
| `SET_RELEASE_WINDOW(min, max)` | `AGENT`, `SUPER_ADMIN` | `not closed` ; `min <= max` ; `max >= entry_date` ; identique à l'actuelle → `NO_CHANGE` | `release_window_history` | oui, `RELEASE_WINDOW_CHANGED` |

Il n'est pas possible d'effacer une fourchette une fois posée (une estimation vaut mieux qu'aucune) [Q-13]. La fourchette n'est pas obligatoire pour avancer [Q-13].

### 6.9 Calcul de l'état des étapes pour l'affichage (`StepState`)

```
for step in STEP_ORDER:
  if not applicable[step]:                               NOT_APPLICABLE
  elif closed and closure_reason == RESTITUE:            DONE       # véhicule restitué : tout est terminé
  elif position(step) <  position(current):              DONE
  elif position(step) == position(current):              CURRENT    # y compris pour un dossier ANNULE (figé là où il était)
  else:                                                  UPCOMING
reached_at[step] = occurred_at de la DERNIÈRE ligne status_history dont to_status == step, sinon None
```

Un dossier `ANNULE` est donc affiché figé sur son étape courante, étapes restantes en `UPCOMING`, avec un bandeau « dossier annulé » (frontends).

### 6.10 Concurrence

Toute transition s'exécute dans une transaction qui verrouille la ligne `repair_order` (`SELECT ... FOR UPDATE`). `ADVANCE` exige en plus `expected_status` dans le corps : si différent du statut courant → `409 STALE_STATE`. Cela neutralise le double-tap sur tablette et la liste périmée [D-35].

---

## 7. Contrat d'API

### 7.1 Conventions

| Sujet | Règle |
|---|---|
| Base | `/api/v1` |
| Format | JSON UTF-8. `Content-Type: application/json`. |
| Authentification | `Authorization: Bearer <access_token>`. Staff : refresh token en cookie `httpOnly` (8.3). Client : refresh token dans le corps. |
| Identifiants | UUID en chaîne. |
| Dates | `datetime` : ISO 8601 UTC avec `Z` (`2026-09-08T10:15:00Z`). `date` : `YYYY-MM-DD`. L'API ne formate jamais pour l'affichage ; les frontends affichent en `Africa/Tunis`. |
| Pagination | `?page=1&page_size=50` (max 200). Réponse `{ "items": [...], "total": n, "page": p, "page_size": s }`. |
| Erreurs | Corps `{ "code": "STALE_STATE", "message": "texte technique en anglais", "details": {...}, "request_id": "..." }`. Le front traduit `code` via i18n ; `message` ne s'affiche jamais à l'utilisateur. Liste en 7.8. |
| Validation | Erreur Pydantic → `422 VALIDATION_ERROR` avec `details.errors[] = {field, reason}`. |
| Statut inchangé | Une action qui ne changerait rien renvoie `409 NO_CHANGE` (pas d'historique fantôme). |
| Chaînes | Trim systématique. Longueurs maximales = celles des colonnes. |
| OpenAPI | `/docs` et `/openapi.json` servis uniquement si `APP_ENV != production`. |
| `request_id` | Généré par middleware, renvoyé dans l'en-tête `X-Request-Id` et dans chaque log. |
| Rate limiting | `429 RATE_LIMITED` avec en-tête `Retry-After` (secondes). |

### 7.2 Schémas partagés (notation TypeScript, valeurs d'énumération section 5)

```ts
// Vues staff (téléphone et plaque déchiffrés)
CustomerView      { id, first_name, last_name, phone /* E.164 */, preferred_language, created_at, updated_at }
VehicleView       { id, customer_id, plate /* saisie d'origine */, make, model, color|null, year|null, created_at, updated_at }
VehicleWithCustomer = VehicleView & { customer: CustomerView }

StepView          { step: OrderStatus, position, is_conditional, applicable, state: StepState, reached_at: datetime|null }

RepairOrderSummary {
  id, reference, entry_date, current_status, next_step: OrderStatus|null,
  payment_status, release_min: date|null, release_max: date|null, is_late: boolean,
  closed_at: datetime|null, closure_reason: ClosureReason|null, updated_at,
  vehicle: { id, plate, make, model, color },
  customer: { id, first_name, last_name, phone }
}

AuthorRef         { id, full_name }
StatusHistoryEntry     { id, from_status|null, to_status, transition_type, comment|null, author: AuthorRef, occurred_at }
ReleaseWindowEntry     { id, min_before|null, max_before|null, min_after, max_after, author: AuthorRef, occurred_at }
PaymentHistoryEntry    { id, from_status, to_status, comment|null, author: AuthorRef, occurred_at }
ApplicabilityEntry     { id, step, applicable_before, applicable_after, phase, comment|null, author: AuthorRef, occurred_at }

RepairOrderDetail = RepairOrderSummary & {
  steps: StepView[9],
  closed_by: AuthorRef|null,
  status_history: StatusHistoryEntry[],          // ordre chronologique
  release_window_history: ReleaseWindowEntry[],
  payment_history: PaymentHistoryEntry[],
  applicability_history: ApplicabilityEntry[]
}

UserView          { id, username, full_name, role, status, validated_at|null, validated_by: AuthorRef|null,
                    deactivated_at|null, last_login_at|null, created_at }

// Vues client (aucun auteur, aucun commentaire, aucun autre client)
CustomerVehicleView   { id, plate, make, model, color|null, year|null,
                        active_order: CustomerOrderSummary|null, orders_count }
CustomerOrderSummary  { id, reference, entry_date, current_status, payment_status,
                        release_min|null, release_max|null, closed_at|null, closure_reason|null, updated_at }
CustomerOrderDetail = CustomerOrderSummary & {
  vehicle: { id, plate, make, model, color },
  steps: StepView[9],
  status_history: { to_status, transition_type /* CREATION|PROGRESSION|CORRECTION_ADMIN rendus 'CHANGEMENT' */, occurred_at }[],
  release_window_history: { min_after, max_after, occurred_at }[]
}
// Note : côté client, transition_type est aplati en 'CREATION' | 'CHANGEMENT' | 'CLOTURE' | 'ANNULATION' :
// le client ne doit pas distinguer une correction admin d'une progression [Q-19].

TokenPair         { access_token, token_type: "bearer", expires_in /* s */, refresh_token? /* client uniquement */ }
```

### 7.3 Routes publiques

#### `GET /health`
Public. `200 { "status": "ok", "database": "ok", "version": "<git sha ou 'dev'>" }` ; `503` si la base est injoignable. Aucune autre information.

#### `GET /app-config`
Public. `200 { "payment_module_enabled": boolean }` — modules actifs (§4.4 bis). Ne sert qu'à
l'affichage des frontends ; ne contient aucune donnée métier et ne remplace aucun contrôle
d'accès.

#### `POST /auth/customer/otp/request` — P01
Rate limiting SEND (8.2). Corps `{ plate: string(1..20), phone: string(8..20) }`.
- `202 { "message_key": "auth.otp.sent_if_match" }` — **toujours ce corps**, que la plaque et le téléphone correspondent ou non. Le front affiche « Si les informations correspondent à un véhicule enregistré, un code vient d'être envoyé au numéro indiqué. »
- `422 VALIDATION_ERROR` uniquement si la normalisation échoue (plaque : 9.1 étape 7 ; téléphone : 9.2 étape 5) ou si un champ dépasse sa longueur. Ces contrôles sont purement syntaxiques et ne consultent pas la base : ils ne révèlent rien sur l'existence d'un compte.
- `429 RATE_LIMITED`.

#### `POST /auth/customer/otp/verify` — P01
Rate limiting VERIFY. Corps `{ plate, phone, code: string(6 chiffres), device: { platform: "IOS"|"ANDROID", device_name?: string(80), push_token?: string } }`.
- `200 TokenPair & { device_id, customer: { id, first_name, last_name, preferred_language } }`. Le `refresh_token` est dans le corps.
- `401 INVALID_OR_EXPIRED_CODE` — **seul code d'erreur possible** pour : plaque inconnue, téléphone non associé, aucun challenge, challenge expiré, code faux, challenge verrouillé, challenge consommé.
- `429 RATE_LIMITED`.

#### `POST /auth/customer/refresh` — P01
Corps `{ refresh_token }`. `200 TokenPair` (nouveau refresh token ; l'ancien est marqué `ROTATION`). `401 INVALID_REFRESH_TOKEN` si inconnu, expiré, révoqué, ou appareil révoqué. Réutilisation d'un jeton déjà tourné → révocation de toute la famille (appareil) et `401`.

#### `POST /auth/customer/logout` — P01
Corps `{ refresh_token }`. `204`. Révoque le jeton et l'appareil (`LOGOUT`), efface le `push_token`. Idempotent (un jeton inconnu donne aussi `204`).

#### `POST /auth/staff/register` — P04
Rate limiting par IP (8.3). Corps `{ username: string, password: string, full_name: string }`.
- `201 { id, username, status: "EN_ATTENTE_VALIDATION" }`.
- `409 USERNAME_TAKEN`. `422 VALIDATION_ERROR` (règles : username `^[a-z0-9][a-z0-9._-]{2,31}$` après passage en minuscules ; mot de passe 10..128 caractères, pas d'autre règle de composition ; `full_name` 2..120).
- `429 RATE_LIMITED`.

#### `POST /auth/staff/login` — P05
Rate limiting par username et par IP. Corps `{ username, password }`.
- `200 { access_token, token_type, expires_in, user: UserView }` + cookie `sas_refresh` (8.3).
- `401 INVALID_CREDENTIALS` (compte inconnu **ou** mot de passe faux, même message ; le hash est calculé même si le compte est inconnu, contre un hash factice, pour un temps de réponse constant).
- `403 ACCOUNT_NOT_ACTIVE { details.status: "EN_ATTENTE_VALIDATION"|"DESACTIVE" }` — renvoyé **uniquement si le mot de passe est correct**, ce qui permet à l'agent de comprendre qu'il attend une validation.
- `429 RATE_LIMITED`.

#### `POST /auth/staff/refresh` — P05
Cookie `sas_refresh` + en-tête `X-Requested-With: SAS-Connect` (défense CSRF complémentaire à `SameSite=Strict`). `200 { access_token, token_type, expires_in, user }` + nouveau cookie. `401 INVALID_REFRESH_TOKEN`.

#### `POST /auth/staff/logout` — P05
Cookie. `204`, cookie effacé, jeton révoqué.

### 7.4 Routes client (`typ=customer`, préfixe `/me`)

| Méthode & chemin | Perm. | Réponse | Erreurs |
|---|---|---|---|
| `GET /me` | P02 | `200 { id, first_name, last_name, preferred_language, device: { id, platform, push_enabled: boolean } }` | 401 |
| `GET /me/vehicles` | P02 | `200 CustomerVehicleView[]` (tri : véhicule avec dossier ouvert d'abord, puis `updated_at` desc) | 401 |
| `GET /me/vehicles/{vehicle_id}` | P02 | `200 CustomerVehicleView & { orders: CustomerOrderSummary[] }` (dossiers du plus récent au plus ancien) | 401, **404** si pas le sien |
| `GET /me/repair-orders/{order_id}` | P02 | `200 CustomerOrderDetail` | 401, 404 |
| `PUT /me/device` | P03 | Corps `{ push_token: string \| null, device_name?: string }`. `204`. `push_token = null` désactive le push pour cet appareil. Si le jeton est déjà porté par un autre appareil actif, cet autre appareil perd le jeton. | 401, 422 |

Le client voit ses dossiers clos sans limite de durée [Q-18].

### 7.5 Routes atelier (`typ=staff`, rôles `AGENT` et `SUPER_ADMIN`)

#### Dossiers

| Méthode & chemin | Perm. | Paramètres / corps | Réponse | Erreurs |
|---|---|---|---|---|
| `GET /repair-orders` | P06 (P07 si `scope ≠ open`) | `scope=open\|closed\|all` (défaut `open`) ; `status=` répétable ; `late=true` ; `search=` (7.5.1) ; `sort=entry_date\|release_max\|updated_at\|status` (défaut `status` = position puis `entry_date` asc) ; `order=asc\|desc` ; pagination | `200 Page<RepairOrderSummary>` | 401, 403 |
| `POST /repair-orders` | P08 | 7.5.2 | `201 RepairOrderDetail` | 409 `VEHICLE_HAS_OPEN_ORDER`, 409 `DUPLICATE_PLATE`, 404 (ids fournis inconnus), 422 |
| `GET /repair-orders/{id}` | P06 / P07 | — | `200 RepairOrderDetail` | 404 |
| `POST /repair-orders/{id}/advance` | P11 | `{ expected_status: OrderStatus }` | `200 RepairOrderDetail` | 409 `STALE_STATE`, `ORDER_CLOSED`, `ALREADY_AT_LAST_STEP` |
| `PUT /repair-orders/{id}/steps/{step}/applicability` | P12 / P13 | `{ applicable: boolean, comment?: string }` | `200 RepairOrderDetail` | 403 `APPLICABILITY_LOCKED` (agent hors diagnostic), 409 `STEP_NOT_CONDITIONAL`, `STEP_ALREADY_REACHED`, `ORDER_CLOSED`, `NO_CHANGE` |
| `PUT /repair-orders/{id}/release-window` | P14 | `{ release_min: date, release_max: date }` | `200 RepairOrderDetail` | 409 `ORDER_CLOSED`, `NO_CHANGE`, 422 (min > max, max < entry_date) |
| `PUT /repair-orders/{id}/payment-status` | P15 / P16 | `{ payment_status, comment?: string }` | `200 RepairOrderDetail` | 403 `FORBIDDEN` (agent, retour en arrière), 403 `MODULE_DISABLED` (module coupé, §4.4 bis), 409 `NO_CHANGE`, 422 `COMMENT_REQUIRED` |
| `POST /repair-orders/{id}/close` | P17 | `{ comment?: string }` | `200 RepairOrderDetail` | 409 `INVALID_TRANSITION` (statut ≠ `PRETE`), `ORDER_CLOSED` |

##### 7.5.1 Recherche unifiée (`search=`)

Le terme est traité **simultanément** de trois façons, résultats fusionnés (OR) :
1. Normalisation téléphone (9.2) → si normalisable, égalité sur `customer.phone_hash`.
2. Normalisation plaque (9.1) → égalité sur `vehicle.plate_hash`.
3. `unaccent(lower(nom prénom)) ILIKE '%' || unaccent(lower(terme)) || '%'` (trigrammes).

Conséquence : la recherche par plaque et par téléphone est **exacte** après normalisation (chiffrement oblige), la recherche par nom est partielle. ⚠ Voir [Q-09] pour une recherche partielle par plaque.

##### 7.5.2 Création (`POST /repair-orders`)

```ts
{
  customer: { id: uuid } | { first_name, last_name, phone, preferred_language? },
  vehicle:  { id: uuid } | { plate, make, model, color?, year? },   // si customer.id fourni et vehicle nouveau → rattaché à ce client
  order:    { entry_date?: date, release_min?: date, release_max?: date,
              not_applicable_steps?: OrderStatus[] }                  // sous-ensemble de CONDITIONAL_STEPS
}
```
Transaction unique : création client si nécessaire, véhicule si nécessaire (refus `DUPLICATE_PLATE` si `plate_hash` existe déjà et n'appartient pas au véhicule visé), dossier, 9 lignes `repair_order_step`, ligne `CREATION`, lignes `step_applicability_history` (phase `DIAGNOSTIC`) pour chaque étape déclarée non applicable, ligne `release_window_history` si fourchette fournie. Notification `ORDER_CREATED` après commit.

#### Clients et véhicules

| Méthode & chemin | Perm. | Corps | Réponse | Erreurs |
|---|---|---|---|---|
| `GET /customers` | P06 | `search=`, pagination | `200 Page<CustomerView & { vehicles_count }>` | |
| `POST /customers` | P08 | `{ first_name, last_name, phone, preferred_language? }` | `201 CustomerView` | 422 |
| `GET /customers/{id}` | P06 | | `200 CustomerView & { vehicles: (VehicleView & { active_order: RepairOrderSummary\|null })[] }` | 404 |
| `PUT /customers/{id}` | P09 | `{ first_name, last_name, phone, preferred_language }` | `200 CustomerView` | 404, 422 |
| `POST /customers/{id}/vehicles` | P08 | `{ plate, make, model, color?, year? }` | `201 VehicleView` | 409 `DUPLICATE_PLATE`, 422 |
| `GET /vehicles/{id}` | P06 | | `200 VehicleWithCustomer & { active_order: RepairOrderDetail\|null, orders: RepairOrderSummary[] }` — la « fiche complète » | 404 |
| `PUT /vehicles/{id}` | P09 (P10 pour `customer_id`) | `{ plate, make, model, color, year, customer_id? }` | `200 VehicleView` | 403 (agent modifiant `customer_id`), 409 `DUPLICATE_PLATE`, 422 |

Modifier `phone` recalcule `phone_hash` ; les sessions client existantes sont conservées [Q-14]. Modifier `plate` recalcule `plate_hash` ; idem.

### 7.6 Routes admin (`SUPER_ADMIN`, préfixe `/admin`)

| Méthode & chemin | Perm. | Corps | Réponse | Erreurs |
|---|---|---|---|---|
| `GET /admin/overview` | P20 | | `200 { open_total, late_total, missing_window_total, by_status: { status, count, late_count }[9], pending_user_requests }` | |
| `POST /admin/repair-orders/{id}/correct-status` | P18 | `{ to_status, comment }` | `200 RepairOrderDetail` | 409 `SAME_STATUS`, `STEP_NOT_APPLICABLE`, `ORDER_CLOSED`, 422 `COMMENT_REQUIRED` |
| `POST /admin/repair-orders/{id}/cancel` | P19 | `{ comment }` | `200 RepairOrderDetail` | 409 `ORDER_CLOSED`, 422 `COMMENT_REQUIRED` |
| `GET /admin/users` | P21 | `status=` répétable, pagination | `200 Page<UserView>` | |
| `POST /admin/users` | P21 | `{ username, password, full_name }` | `201 UserView` — compte `AGENT` créé directement `ACTIF`, validé par l'appelant (décision du 2026-09-09, Q-10 tranchée « oui ») | 409 `USERNAME_TAKEN`, 422 |
| `POST /admin/users/{id}/validate` | P21 | | `200 UserView` | 409 `INVALID_USER_STATUS` (pas en attente) |
| `POST /admin/users/{id}/deactivate` | P21 | | `200 UserView` ; révoque toutes ses sessions (`USER_DEACTIVATED`) | 409 `INVALID_USER_STATUS`, 409 `CANNOT_DEACTIVATE_SELF` |
| `POST /admin/users/{id}/reactivate` | P21 | | `200 UserView` | 409 `INVALID_USER_STATUS` |
| `POST /admin/customers/{id}/revoke-access` | P22 | | `204` ; révoque appareils + refresh tokens (`ADMIN_RESET`), verrouille les challenges OTP en cours du client | 404 |
| `GET /admin/settings` | P25 | | `200 { payment_module_enabled }` | |
| `PUT /admin/settings` | P25 | `{ payment_module_enabled }` | `200 { payment_module_enabled }` | 422 |
| `GET /admin/notifications` | P23 | `repair_order_id=`, `customer_id=`, `status=`, `channel=`, pagination | `200 Page<NotificationLogView>` (`NotificationLogView` = toutes les colonnes de `notification_log`) | |

Un super admin ne peut pas modifier son propre statut ni celui d'un autre `SUPER_ADMIN` via ces routes en v1 (`403 FORBIDDEN`) ; la création d'un super admin passe par la CLI [D-30].

### 7.7 Routes de développement (`/_dev`)

Montées **uniquement** si `APP_ENV=local` **et** `DEV_OTP_EXPOSURE_ENABLED=true` (section 10.4). Sinon, le routeur n'est pas enregistré : `404` comme n'importe quel chemin inconnu.

| Méthode & chemin | Paramètres | Réponse |
|---|---|---|
| `GET /_dev/otp` | `phone=` (toute saisie normalisable) | `200 { phone: "+216…", code: "123456", issued_at, expires_at }` ; `404 NOT_FOUND` s'il n'y a pas de code non expiré en mémoire pour ce numéro |

### 7.8 Codes d'erreur

| HTTP | `code` | Quand |
|---|---|---|
| 400 | `BAD_REQUEST` | JSON illisible |
| 401 | `UNAUTHENTICATED` | Jeton absent, invalide, expiré, mauvais `typ`, appareil client révoqué |
| 401 | `ACCOUNT_NOT_ACTIVE` | Requête staff authentifiée dont le compte n'est plus `ACTIF` (vérification en base par requête) |
| 401 | `INVALID_CREDENTIALS` | Login staff |
| 401 | `INVALID_OR_EXPIRED_CODE` | Vérification OTP (générique) |
| 401 | `INVALID_REFRESH_TOKEN` | Refresh |
| 403 | `FORBIDDEN` | Rôle insuffisant |
| 403 | `ACCOUNT_NOT_ACTIVE` | Login staff avec bon mot de passe, compte non actif |
| 403 | `APPLICABILITY_LOCKED` | Agent, applicabilité hors diagnostic |
| 403 | `MODULE_DISABLED` | Écriture sur un module désactivé par le super admin (§4.4 bis) |
| 404 | `NOT_FOUND` | Ressource inconnue ou n'appartenant pas au client |
| 409 | `STALE_STATE` | `expected_status` ≠ statut courant |
| 409 | `ORDER_CLOSED` | Action sur dossier clos |
| 409 | `ALREADY_AT_LAST_STEP` | `ADVANCE` depuis `PRETE` |
| 409 | `INVALID_TRANSITION` | `CLOSE` hors `PRETE` |
| 409 | `SAME_STATUS` | Correction vers le statut courant |
| 409 | `STEP_NOT_APPLICABLE` | Correction vers une étape non applicable |
| 409 | `STEP_NOT_CONDITIONAL` | Applicabilité d'une étape obligatoire |
| 409 | `STEP_ALREADY_REACHED` | Applicabilité d'une étape atteinte ou passée |
| 409 | `NO_CHANGE` | Écriture sans effet |
| 409 | `VEHICLE_HAS_OPEN_ORDER` | Création d'un second dossier ouvert |
| 409 | `DUPLICATE_PLATE` | Plaque déjà enregistrée |
| 409 | `USERNAME_TAKEN` | Inscription staff |
| 409 | `INVALID_USER_STATUS` | Transition de compte impossible |
| 409 | `CANNOT_DEACTIVATE_SELF` | |
| 422 | `VALIDATION_ERROR` | Corps invalide |
| 422 | `COMMENT_REQUIRED` | Commentaire manquant sur une action qui l'exige |
| 429 | `RATE_LIMITED` | + `Retry-After` |
| 500 | `INTERNAL_ERROR` | Jamais de détail ; `request_id` fourni |
| 503 | `SERVICE_UNAVAILABLE` | Base injoignable |

---

## 8. Authentification et sécurité

### 8.1 Jetons

| Élément | Valeur |
|---|---|
| Access token | JWT signé HS256 avec la clé `JWT_SIGNING` du fournisseur de clés (10.1). Bibliothèque PyJWT (MIT). |
| Claims | `iss` (`JWT_ISSUER`), `sub` (id `app_user` ou `customer`), `typ` (`staff` \| `customer`), `role` (`AGENT` \| `SUPER_ADMIN` \| `CLIENT`), `did` (id `customer_device`, client uniquement), `iat`, `exp`, `jti`. |
| Vérification par requête | Signature, `exp`, `iss`, `typ` attendu par le routeur, puis **une lecture base** : `app_user.status = 'ACTIF'` (staff) ou `customer_device.revoked_at IS NULL` (client). Une révocation est donc effective immédiatement, sans liste noire de `jti` [D-16]. |
| Refresh token | 32 octets aléatoires (`secrets.token_urlsafe`), stocké haché SHA-256, rotation à chaque usage, détection de réutilisation par `family_id` [D-14]. |

### 8.2 Parcours client (plaque + téléphone + OTP)

```
1. POST /auth/customer/otp/request { plate, phone }
   a. normaliser plaque et téléphone ; calculer plate_hash, phone_hash
   b. rate limiting SEND : compter otp_attempt(kind=SEND) sur phone_hash et sur ip (fenêtres 8.4)
      → si dépassé : insérer otp_attempt(RATE_LIMITED), répondre 429
   c. cooldown : si un challenge non expiré, non consommé, non supersédé existe pour (phone_hash, plate_hash)
      depuis moins de OTP_RESEND_COOLDOWN_SECONDS → insérer otp_attempt(SEND, COOLDOWN), répondre 202
      sans rien émettre. Réponse identique à un envoi : le cooldown s'applique aussi aux fantômes,
      il ne révèle donc rien.
   d. chercher vehicle JOIN customer où vehicle.plate_hash = ? AND customer.phone_hash = ?
   e. générer code = secrets.randbelow(10**6) formaté sur 6 chiffres ; code_hash = HMAC(challenge_id, code)
   f. marquer superseded_at sur les challenges ouverts du couple ; insérer otp_challenge
      (customer_id/vehicle_id NULL si aucune correspondance = fantôme)
   g. si correspondance : insérer notification_log(SMS, PENDING) et planifier SmsSender.send en
      BackgroundTask **après commit** (11.3). L'envoi ne s'exécute jamais avant la réponse : le temps de
      réponse ne dépend pas d'un appel réseau, donc pas de l'existence du couple (important le jour où
      la passerelle réelle remplacera l'implémentation locale).
   h. insérer otp_attempt(SEND, ISSUED) ; commit ; 202 ; puis tâche d'envoi si planifiée.
   Le code en clair n'existe que dans la pile de e→g et dans la tâche d'envoi. Il n'est ni loggé,
   ni stocké, ni renvoyé (hors 10.4).

2. POST /auth/customer/otp/verify { plate, phone, code, device }
   a. normaliser, hasher ; rate limiting VERIFY (phone_hash + ip) → 429
   b. charger le dernier challenge (phone_hash, plate_hash) non superseded ; s'il n'existe pas → outcome NO_CHALLENGE
   c. si expiré → EXPIRED ; si locked_at ou consumed_at → LOCKED ; sinon comparer en temps constant
      hmac.compare_digest(code_hash, HMAC(challenge_id, code))
   d. échec : verify_attempts += 1 ; si >= max_attempts → locked_at ; outcome WRONG_CODE ; commit ; 401
   e. succès sur un fantôme (customer_id NULL) : impossible par construction (code aléatoire non envoyé),
      mais le code doit tout de même traiter le cas comme un échec → 401
   f. succès : consumed_at ; créer customer_device ; créer refresh_token (family = device.id) ;
      émettre access token ; outcome SUCCESS ; commit ; 200
   Tous les échecs renvoient exactement 401 INVALID_OR_EXPIRED_CODE.
```

Propriétés garanties :
- **Aucune énumération** : même corps 202 ; même chemin d'exécution ; même écritures ; rate limiting compté indépendamment de la correspondance.
- **OTP jamais en clair** : ni en base (HMAC), ni dans les logs (le module `otp` n'appelle jamais le logger avec le code ; un filtre de log masque tout champ nommé `code`, `otp`, `password`, `token` ; un test d'intégration capture les logs du parcours complet et vérifie l'absence du code).
- **Multi-appareils** : chaque vérification réussie crée un `customer_device` distinct. La déconnexion ou la révocation d'un appareil n'affecte pas les autres.

### 8.3 Parcours staff (identifiant + mot de passe)

- Hash **Argon2id** via `argon2-cffi` (MIT). Paramètres en configuration, défauts : `time_cost=3`, `memory_cost=65536` KiB (64 MiB), `parallelism=1`, `hash_len=32`, `salt_len=16`. Le hash est recalculé et remplacé au login si les paramètres ont changé (`check_needs_rehash`).
- Inscription publique → `EN_ATTENTE_VALIDATION`. Le login d'un compte non `ACTIF` échoue même avec le bon mot de passe.
- Le super admin voit le compteur `pending_user_requests` (badge dans la barre de navigation, rafraîchi toutes les 60 s) et la liste filtrée `status=EN_ATTENTE_VALIDATION` [D-29] [Q-11].
- Cookie de refresh `sas_refresh` : `HttpOnly`, `SameSite=Strict`, `Secure` (désactivable par `COOKIE_SECURE=false` en local uniquement), `Path=/api/v1/auth/staff`. Le front Vite proxifie `/api` vers le backend, donc même origine en développement. Access token conservé en mémoire côté SPA (jamais en `localStorage`).
- Le premier `SUPER_ADMIN` est créé par `make create-superadmin` (CLI, mot de passe demandé au terminal ou lu depuis une variable d'environnement en CI) [D-30].

### 8.4 Valeurs de configuration proposées [Q-07]

Toutes en configuration (`pydantic-settings`), aucune en dur. Fenêtres glissantes, calculées par comptage en base [D-12].

| Clé | Défaut | Justification (une ligne) |
|---|---|---|
| `OTP_LENGTH` | 6 | Imposé ; 10⁶ combinaisons, suffisant avec la limite d'essais |
| `OTP_TTL_SECONDS` | 300 | 5 min couvre la latence SMS observée en pratique tout en gardant une fenêtre d'attaque courte |
| `OTP_MAX_VERIFY_ATTEMPTS` | 5 | Probabilité de succès par force brute ≤ 5/10⁶ par challenge |
| `OTP_RESEND_COOLDOWN_SECONDS` | 60 | Évite les doubles envois par impatience, sans bloquer un vrai second essai |
| `OTP_SEND_LIMIT_PER_PHONE_15M` | 3 | Trois SMS en 15 min couvrent un échec de réception ; au-delà c'est un abus ou un problème réseau |
| `OTP_SEND_LIMIT_PER_PHONE_24H` | 10 | Plafond journalier contre la nuisance par SMS (coût et harcèlement du titulaire) |
| `OTP_SEND_LIMIT_PER_IP_15M` | 10 | Une IP légitime sert rarement plus de quelques clients en 15 min ; bloque le balayage de plaques |
| `OTP_SEND_LIMIT_PER_IP_24H` | 50 | Plafond journalier par IP ; à relever si un réseau partagé (wifi du garage) pose problème |
| `OTP_VERIFY_LIMIT_PER_PHONE_15M` | 15 | Trois challenges × cinq essais ; tout dépassement est anormal |
| `OTP_VERIFY_LIMIT_PER_IP_15M` | 50 | Bloque la force brute distribuée sur plusieurs numéros depuis une IP |
| `ACCESS_TOKEN_TTL_CUSTOMER_SECONDS` | 900 | 15 min : borne la fenêtre d'un jeton volé ; le refresh est transparent pour l'utilisateur |
| `REFRESH_TOKEN_TTL_CUSTOMER_DAYS` | 180 | Un OTP coûte un SMS ; une réparation dure des semaines ; 6 mois d'inactivité avant ré-authentification |
| `ACCESS_TOKEN_TTL_STAFF_SECONDS` | 900 | Même raison que pour le client |
| `REFRESH_TOKEN_TTL_STAFF_DAYS` | 30 | Un agent se reconnecte au plus une fois par mois par navigateur ; la désactivation reste immédiate |
| `STAFF_LOGIN_LIMIT_PER_USER_15M` | 5 | Cinq échecs sur un compte en 15 min = attaque ou oubli ; le verrou est court et sans action admin |
| `STAFF_LOGIN_LIMIT_PER_IP_15M` | 20 | Plusieurs agents peuvent partager l'IP du garage |
| `STAFF_REGISTER_LIMIT_PER_IP_24H` | 5 | L'inscription est publique ; limite le spam de demandes vers le super admin |
| `ARGON2_TIME_COST` / `ARGON2_MEMORY_KIB` / `ARGON2_PARALLELISM` | 3 / 65536 / 1 | Au-dessus du minimum recommandé par l'OWASP Password Storage Cheat Sheet ; ~100 ms sur un PC courant |
| `PASSWORD_MIN_LENGTH` | 10 | Longueur plutôt que règles de composition (recommandation NIST SP 800-63B) |

### 8.5 Autres mesures

- **CORS** : origines listées dans `CORS_ORIGINS` ; en local, l'origine Vite et `exp://` ne sont pas nécessaires (proxy Vite ; l'app mobile n'est pas soumise à CORS).
- **IP client** : `X-Forwarded-For` n'est honoré que si `TRUSTED_PROXY=true` ; en local, IP de la socket.
- **En-têtes** : `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` sur toutes les réponses authentifiées.
- **Logs** : JSON, un `request_id` par requête, masquage systématique (8.2) ; les téléphones apparaissent masqués (`+216*****678`), les plaques sous la forme `<2 premiers caractères>***`.
- **Secrets de démonstration** : `.env.example` contient des clés de démo ; au démarrage, si `APP_ENV=production` et qu'une clé est égale à une valeur de démo → arrêt (10.4).
- **Mots de passe** : jamais journalisés ; aucune route ne renvoie `password_hash`.
- **Client en lecture seule** : aucune route `/me` n'écrit de donnée métier ; la seule écriture est le jeton push de l'appareil.

---

## 9. Chiffrement et normalisation

### 9.1 Normalisation d'une immatriculation

Objectif : deux saisies différentes d'une même plaque produisent la même forme canonique, sans rejeter de plaque réelle. **Aucune expression régulière de validation** ; seule règle : le résultat contient au moins un chiffre et fait 2 à 20 caractères.

Algorithme `normalize_plate(raw) -> str` (pur, testé) :

| # | Étape | Exemple |
|---|---|---|
| 1 | `unicodedata.normalize("NFKC", raw)`, puis trim | |
| 2 | Chiffres arabes-indiens (U+0660–U+0669) et arabes-indiens étendus (U+06F0–U+06F9) → chiffres ASCII | `٤٥٦٧` → `4567` |
| 3 | Suppression des tatweel (U+0640) et des diacritiques arabes (U+064B–U+0652) | |
| 4 | Majuscules pour les lettres latines | `tu` → `TU` |
| 5 | Le mot `تونس` (toute occurrence) → `TU` ; `TUN` → `TU` [Q-08] | `123 تونس 4567` → `123 TU 4567` |
| 6 | Suppression de tout caractère qui n'est ni `[A-Z0-9]` ni une lettre arabe (U+0621–U+064A) : espaces, tirets, points, barres, parenthèses | `123 TU 4567` → `123TU4567` |
| 7 | Vérification : longueur 2..20, au moins un chiffre ; sinon `422` sur le champ `plate` | |

Exemples de résultats identiques : `123 تونس 4567`, `123 TU 4567`, `123tu4567`, `123-TU-4567` → `123TU4567`. Série RS : `RS 123` et `rs123` → `RS123`. Une plaque comportant d'autres mots arabes garde ces lettres telles quelles (déterministe, sans les interpréter).

**Ce que la normalisation ne fait pas** : elle ne réordonne pas les groupes. `123 TU 4567` et `4567 TU 123` restent différents. La saisie côté agent et côté client doit donc suivre la **même convention d'ordre**, imposée par l'interface : un champ structuré « [groupe gauche] تونس [groupe droit] » pour la série normale, avec un placeholder reproduisant l'ordre de lecture de la plaque physique, et un champ libre pour les autres séries. La convention d'ordre exacte est à confirmer par le garage [Q-08] ; je ne la fixe pas moi-même.

Stockage : `plate_encrypted` = saisie d'origine trimée (affichage), `plate_hash` = HMAC de la forme normalisée. La forme normalisée n'est jamais stockée en clair.

### 9.2 Normalisation d'un numéro de téléphone

Algorithme `normalize_phone(raw) -> str` (pur, testé), sans bibliothèque externe :

| # | Étape |
|---|---|
| 1 | NFKC, chiffres arabes-indiens → ASCII, suppression des espaces, points, tirets, parenthèses, tirets insécables |
| 2 | Si commence par `00` → remplacer par `+` |
| 3 | Si 8 chiffres exactement, sans `+` → préfixer `+216` (saisie locale) |
| 4 | Si commence par `216` et longueur 11 → préfixer `+` |
| 5 | Résultat doit vérifier `^\+[1-9][0-9]{6,14}$` (E.164) ; sinon `422` sur `phone` |

Aucune restriction au préfixe `+216` : un client de passage avec un numéro étranger doit pouvoir être enregistré ; la livraison SMS hors Tunisie relèvera de la passerelle choisie plus tard. Le numéro **normalisé** est chiffré dans `phone_encrypted` ; l'affichage reformate `+216 12 345 678` côté front (groupement à définir dans le module i18n, sans bibliothèque).

Masque de log : `+216*****678` (indicatif + astérisques + 3 derniers chiffres).

### 9.3 Chiffrement réversible (téléphone, plaque)

| Élément | Spécification |
|---|---|
| Algorithme | AES-256-GCM, bibliothèque `cryptography` (Apache-2.0 / BSD) |
| Clé | 32 octets, obtenue via `KeyProvider.get_key("PII_ENCRYPTION")` (10.1), chargée une fois au démarrage |
| Nonce | 12 octets aléatoires par chiffrement (`os.urandom`) |
| AAD | La chaîne `"<table>.<colonne>"`, ex. `customer.phone` ; empêche la transplantation d'un chiffré d'une colonne à une autre |
| Format stocké (`TEXT`) | `v1.<base64url(nonce)>.<base64url(ciphertext‖tag)>` — le préfixe `v1` désigne la version de clé ; la v1 ne gère qu'une clé active mais le format permet la rotation sans migration de type |
| Échec de déchiffrement | Exception `PiiDecryptionError` → `500 INTERNAL_ERROR`, log sans donnée, jamais de repli silencieux |
| Où | Module `backend/app/domain/crypto.py` : `FieldCipher.encrypt(plain, aad) / decrypt(token, aad)`. Les modèles SQLAlchemy exposent des propriétés `phone` / `plate` qui chiffrent/déchiffrent via ce module ; les colonnes brutes ne sont jamais manipulées ailleurs |

### 9.4 Hash de recherche (blind index) et hash OTP

| Usage | Formule | Colonne |
|---|---|---|
| Téléphone | `HMAC-SHA256(key=LOOKUP_HASH_PEPPER, msg="sasconnect:phone:v1:" + normalize_phone(x))` → hex minuscule 64 car. | `customer.phone_hash`, `otp_challenge.phone_hash`, `otp_attempt.phone_hash` |
| Plaque | `HMAC-SHA256(key=LOOKUP_HASH_PEPPER, msg="sasconnect:plate:v1:" + normalize_plate(x))` | `vehicle.plate_hash`, `otp_challenge.plate_hash` |
| Code OTP | `HMAC-SHA256(key=OTP_HASH_PEPPER, msg=str(challenge_id) + ":" + code)` ; comparaison `hmac.compare_digest` | `otp_challenge.code_hash` |
| Refresh token | `SHA-256(token)` (entropie 256 bits, pas de pepper nécessaire) | `refresh_token.token_hash` |

Le pepper rend inexploitable une fuite de base seule (l'espace des téléphones à 8 chiffres et des codes à 6 chiffres est trop petit pour un hash non salé). Les préfixes de domaine évitent qu'un hash de téléphone soit égal à un hash de plaque pour une même chaîne.

### 9.5 Ce qui n'est pas chiffré

Noms et prénoms (recherche partielle indispensable à l'accueil, [D-24] [Q-20]), marque/modèle/couleur/année, références, dates, statuts, commentaires d'historique. Aucun de ces champs ne permet seul d'identifier un client hors du garage.

---

## 10. Abstractions

Chaque abstraction est un `Protocol` Python dans `backend/app/ports/`, avec ses implémentations dans `backend/app/adapters/`. La sélection se fait par configuration au démarrage ; aucune implémentation n'est importée conditionnellement ailleurs. Les tests reçoivent des doubles en mémoire.

### 10.1 Fournisseur de clés — `KeyProvider`

```python
class KeyPurpose(StrEnum):
    PII_ENCRYPTION = "PII_ENCRYPTION"   # 32 octets, AES-256-GCM
    LOOKUP_PEPPER  = "LOOKUP_PEPPER"    # ≥ 32 octets
    OTP_PEPPER     = "OTP_PEPPER"       # ≥ 32 octets
    JWT_SIGNING    = "JWT_SIGNING"      # ≥ 32 octets

class KeyProvider(Protocol):
    def get_key(self, purpose: KeyPurpose) -> bytes: ...
    # Appelé une fois par usage au démarrage ; le résultat est conservé en mémoire du processus.
```

| Implémentation | Sélection | Comportement |
|---|---|---|
| `EnvKeyProvider` (v1) | `KEY_PROVIDER=env` | Lit `PII_ENCRYPTION_KEY`, `LOOKUP_HASH_PEPPER`, `OTP_HASH_PEPPER`, `JWT_SIGNING_KEY` (base64 standard). Refuse le démarrage si une clé manque, n'est pas du base64 valide, ou a une longueur incorrecte. |
| `KmsKeyProvider` (cible, non spécifiée) | `KEY_PROVIDER=kms` | Réservé. Le nom existe dans l'énumération de configuration et lève `NotImplementedError` explicite au démarrage. |

Génération locale : `make gen-keys` imprime quatre valeurs aléatoires prêtes à coller dans `.env`.

### 10.2 Envoi de SMS — `SmsSender`

```python
@dataclass(frozen=True)
class SmsMessage:
    to_e164: str
    template_key: str            # "OTP_CODE"
    body: str                    # texte final rendu (contient le code pour OTP_CODE)
    variables: dict[str, str]    # variables du gabarit ({"code": "123456", "ttl_minutes": "5"}) ;
                                 # seule LogSmsSender lit "code", pour le DevOtpStore
    notification_log_id: UUID    # ligne créée en PENDING avant l'appel

@dataclass(frozen=True)
class SmsResult:
    status: Literal["SENT", "FAILED"]
    provider_message_id: str | None
    error_code: str | None
    error_message: str | None

class SmsSender(Protocol):
    provider_name: str           # "LOG" | ...
    async def send(self, message: SmsMessage) -> SmsResult: ...
```

| Implémentation | Sélection | Comportement |
|---|---|---|
| `LogSmsSender` (v1) | `SMS_PROVIDER=log` | Écrit **une** ligne de log niveau INFO : `sms.simulated to=+216*****678 template=OTP_CODE notification_log_id=…`. **Le corps n'est jamais écrit.** Retourne `SENT`. Si l'exposition dev est active (10.4), dépose le code dans le `DevOtpStore` en mémoire. |
| Passerelle tunisienne (cible) | `SMS_PROVIDER=<nom>` | Non sélectionnée, non spécifiée. Le contrat ci-dessus est ce qu'elle devra respecter. |

Le service appelant crée la ligne `notification_log` (`PENDING`), appelle `send`, puis met à jour `status`, `provider_message_id`, `error_*`, `sent_at`. Le `payload` de la ligne est `{}` pour `OTP_CODE`.

### 10.3 Envoi de push — `PushSender`

```python
@dataclass(frozen=True)
class PushMessage:
    device_id: UUID
    push_token: str
    title: str
    body: str
    data: dict[str, str]         # {"type": "REPAIR_ORDER", "repair_order_id": "..."}
    notification_log_id: UUID

@dataclass(frozen=True)
class PushResult:
    device_id: UUID
    status: Literal["SENT", "FAILED", "UNREGISTERED"]
    provider_message_id: str | None   # ticket id Expo
    error_code: str | None
    error_message: str | None

class PushSender(Protocol):
    provider_name: str
    async def send_batch(self, messages: list[PushMessage]) -> list[PushResult]: ...
    async def check_receipts(self, ticket_ids: list[str]) -> dict[str, PushResult]: ...
```

| Implémentation | Sélection | Comportement |
|---|---|---|
| `ExpoPushSender` (v1, réel) | `PUSH_PROVIDER=expo` | `POST https://exp.host/--/api/v2/push/send` via `httpx` (BSD), lots de 100 max, en-tête `Authorization: Bearer $EXPO_ACCESS_TOKEN` si défini. Mappe les tickets : `ok` → `SENT` ; erreur `DeviceNotRegistered` → `UNREGISTERED` (l'appelant met `push_token = NULL`, `push_disabled_reason`) ; autres → `FAILED`. Exception réseau → `FAILED` avec `error_code=NETWORK_ERROR`. `check_receipts` interroge `/--/api/v2/push/getReceipts` et retourne `DELIVERED` / `FAILED` / `UNREGISTERED`. |
| `LogPushSender` | `PUSH_PROVIDER=log` | Écrit `push.simulated device=… template=…` et retourne `SENT`. Utilisé par les tests et par les développeurs sans appareil. |

Prérequis pour le push réel (à la charge du garage / du développeur, non spécifiés ici) : un compte Expo et un projet EAS (`projectId` requis par `getExpoPushTokenAsync`), des identifiants FCM chargés dans le projet Expo pour Android, et un **development build** de l'application (Expo Go ne prend plus en charge les notifications distantes sur Android depuis le SDK 53 ; à vérifier au moment de l'implémentation pour iOS) [Q-22].

### 10.4 Exposition du code OTP en développement — `DevOtpStore`

Le code OTP est haché en base et absent des logs ; il faut pourtant pouvoir tester le parcours client sans SMS. Mécanisme :

| Élément | Spécification |
|---|---|
| Stockage | Dictionnaire **en mémoire du processus** `{phone_e164: (code, issued_at, expires_at)}`, borné à 100 entrées (éviction des plus anciennes), entrées expirées ignorées. Jamais persisté, jamais loggé. |
| Alimentation | Uniquement par `LogSmsSender`, uniquement si le store est actif. Aucune autre implémentation de `SmsSender` ne le touche. |
| Lecture | `GET /_dev/otp?phone=` (7.7). Et `make dev-otp phone=…` qui appelle cette route. |
| Activation | `APP_ENV=local` **et** `DEV_OTP_EXPOSURE_ENABLED=true`. Les deux conditions sont vérifiées au démarrage ; le routeur `/_dev` et le store ne sont instanciés qu'alors. |
| Garde-fou de démarrage | Si `DEV_OTP_EXPOSURE_ENABLED=true` et `APP_ENV ∈ {production, staging, test}` → l'application **lève une exception avant d'ouvrir le port** (`ConfigurationError: DEV_OTP_EXPOSURE_ENABLED is not allowed when APP_ENV=production`). Testé. |
| Côté mobile | Un bouton « Récupérer le code (dev) » n'est rendu que si `__DEV__ && process.env.EXPO_PUBLIC_DEV_OTP_ENABLED === "true"` ; il appelle `/_dev/otp` et pré-remplit le champ. Cette variable n'existe que dans `.env.development`. |

Autres gardes-fous de démarrage, dans le même module `backend/app/core/config.py` :

| Condition | Effet |
|---|---|
| `APP_ENV=production` et `SMS_PROVIDER=log` | Arrêt (aucun client ne pourrait se connecter) |
| `APP_ENV=production` et `COOKIE_SECURE=false` | Arrêt |
| `APP_ENV=production` et une clé égale à une valeur de `.env.example` | Arrêt |
| `APP_ENV=production` et `KEY_PROVIDER=env` | Avertissement (la cible est KMS, mais ce n'est pas une faute en soi) |
| Clé absente, mal encodée, de longueur incorrecte | Arrêt, quel que soit l'environnement |

Alternatives rejetées : code OTP fixe en développement (risque de fuite en production, tests non représentatifs) ; renvoi du code dans la réponse de `/otp/request` en dev (contrat différent selon l'environnement).

### 10.5 Récapitulatif des variables de configuration

| Variable | Valeurs / type | Défaut |
|---|---|---|
| `APP_ENV` | `local` \| `test` \| `staging` \| `production` | `local` |
| `DATABASE_URL` | URL asyncpg, rôle `sasconnect_app` | — |
| `MIGRATION_DATABASE_URL` | URL, rôle `sasconnect_owner` | — |
| `KEY_PROVIDER` | `env` \| `kms` | `env` |
| `PII_ENCRYPTION_KEY`, `LOOKUP_HASH_PEPPER`, `OTP_HASH_PEPPER`, `JWT_SIGNING_KEY` | base64 | — |
| `JWT_ISSUER` | chaîne | `sas-connect` |
| `SMS_PROVIDER` | `log` | `log` |
| `PUSH_PROVIDER` | `expo` \| `log` | `expo` |
| `EXPO_ACCESS_TOKEN` | chaîne | vide |
| `DEV_OTP_EXPOSURE_ENABLED` | bool | `false` |
| `COOKIE_SECURE` | bool | `true` |
| `CORS_ORIGINS` | liste | vide |
| `TRUSTED_PROXY` | bool | `false` |
| `DISPLAY_TIMEZONE` | IANA | `Africa/Tunis` (utilisé seulement pour les textes de push et `entry_date` par défaut) |
| `LOG_LEVEL`, `LOG_FORMAT` | `INFO`, `json` \| `text` | `INFO`, `text` en local |
| Toutes les clés de 8.4 | | valeurs de 8.4 |

---

## 11. Notifications

### 11.1 Déclencheurs

| Événement | Gabarit | Canal | Destinataires |
|---|---|---|---|
| Création du dossier | `ORDER_CREATED` | PUSH | Appareils actifs avec jeton du client propriétaire (souvent aucun à ce stade) |
| Progression ou correction vers une étape ≠ `PRETE` | `STATUS_CHANGED` | PUSH | idem |
| Progression ou correction vers `PRETE` | `ORDER_READY` | PUSH | idem |
| Modification de la fourchette | `RELEASE_WINDOW_CHANGED` | PUSH | idem |
| Clôture (restitution) | `ORDER_CLOSED` | PUSH | idem |
| Annulation | `ORDER_CANCELLED` | PUSH | idem |
| Demande d'OTP avec correspondance | `OTP_CODE` | SMS | Le téléphone saisi (= celui du client) |
| Demande de compte agent | — | in-app | Badge + liste dans le back-office admin (pas de ligne `notification_log`) [Q-11] |

**Repli SMS (décision du 2026-09-09, amendement du prompt C).** Pour chaque événement push ci-dessus, si le client n'a **aucun appareil actif porteur d'un jeton push**, le même message (corps du gabarit) est envoyé par SMS au téléphone du client via `SmsSender`, avec une ligne `notification_log` (`channel = SMS`). Si au moins un appareil push existe, aucun SMS n'est envoyé. Configurable par `NOTIFICATION_SMS_FALLBACK_ENABLED` (défaut `true`). Le point 6 de §11.3 devient : « client sans appareil push : ligne SMS de repli si activé, sinon aucune ligne ».

Non notifiés [D-20] [Q-12] : changement de règlement, changement d'applicabilité, modifications de fiche client/véhicule.

### 11.2 Contenu des messages (catalogue `backend/app/i18n/fr.json`, gabarits rendus côté serveur)

Le titre est toujours `SAS Auto · {vehicle}` où `{vehicle}` = marque + modèle (ex. `SAS Auto · Peugeot 208`) — **jamais l'immatriculation** (décision du 2026-09-09, Q-21 tranchée « non » : aucune plaque sur écran verrouillé). Les dates sont rendues en `Africa/Tunis`, format court français (`12 sept.`).

| Gabarit | Corps (fr) | `data` |
|---|---|---|
| `ORDER_CREATED` | Votre véhicule est pris en charge. Dossier {reference}. | `{type: "REPAIR_ORDER", repair_order_id}` |
| `STATUS_CHANGED` | Avancement mis à jour : {status_label}. | idem |
| `ORDER_READY` | Votre véhicule est prêt. Vous pouvez venir le récupérer. | idem |
| `RELEASE_WINDOW_CHANGED` | Nouvelle estimation de sortie : du {min} au {max}. (si `min = max` : « le {min} ») | idem |
| `ORDER_CLOSED` | Dossier {reference} clôturé. Merci de votre confiance. | idem |
| `ORDER_CANCELLED` | Dossier {reference} clôturé. Contactez l'atelier pour plus d'informations. | idem |
| `OTP_CODE` (SMS) | SAS Auto : votre code de connexion est {code}. Valable {ttl_minutes} minutes. Ne le communiquez à personne. | — |

Une correction admin en arrière utilise le même texte neutre que la progression ; le client ne voit pas le mot « correction » [Q-19].

La langue du gabarit est `customer.preferred_language` ; seule `fr` existe en v1, `ar` retombe sur `fr` avec un avertissement de log.

### 11.3 Mécanique d'envoi

1. La transaction métier écrit le dossier, l'historique et **une ligne `notification_log` en `PENDING` par appareil destinataire** (ou une ligne `SMS`).
2. Après **commit** uniquement, un `BackgroundTask` FastAPI appelle `PushSender.send_batch` (ou `SmsSender.send`) et met à jour chaque ligne (`SENT` / `FAILED` / `UNREGISTERED`, `sent_at`, `provider_message_id`, erreurs). Aucune notification ne part pour une transaction annulée ; aucun échec d'envoi ne fait échouer l'action métier ; aucun envoi n'allonge le temps de réponse (ce point est une exigence de sécurité pour le SMS OTP, 8.2).
3. `UNREGISTERED` → `customer_device.push_token = NULL`, `push_disabled_reason` renseigné. L'appareil reste authentifié ; l'application ré-enregistre son jeton au prochain lancement (`PUT /me/device`).
4. Aucun réessai automatique en v1 (pas de file d'attente dans la stack). Un échec est visible dans `GET /admin/notifications` et dans les logs, avec `error_code`.
5. Reçus Expo : la commande `make check-push-receipts` interroge les tickets des lignes `SENT` des dernières 24 h et les passe en `DELIVERED` / `FAILED` / `UNREGISTERED`. Manuelle en v1.
6. Client sans appareil enregistré : aucune ligne `notification_log`, aucune erreur.
7. Deux changements successifs génèrent deux notifications ; pas de regroupement en v1.

### 11.4 Côté mobile

- Demande de permission après la première connexion réussie (pas avant : l'utilisateur doit comprendre pourquoi).
- Le jeton est obtenu via `expo-notifications` avec le `projectId` EAS et envoyé par `PUT /me/device` ; ré-envoyé à chaque lancement si différent de la dernière valeur connue (stockée dans Zustand persisté).
- Réception en premier plan : bandeau in-app + rafraîchissement de la requête du dossier concerné. Appui sur la notification : navigation vers `/orders/{repair_order_id}` via `data`.
- Canal Android `default` avec importance haute.

---

## 12. Découpage en specs numérotées

Séquence globale unique ; le numéro est l'ordre d'implémentation. Chaque spec produit du code **et** ses tests **et** la mise à jour de `_ai/PROGRESS.md`. Une spec n'est terminée que lorsque ses critères d'acceptation sont vérifiés par une commande reproductible.

| # | Spec | Contenu | Dépend de | Critères d'acceptation |
|---|---|---|---|---|
| 01 | `spec_BE_01_socle` | Arborescence backend (`app/api`, `app/domain`, `app/services`, `app/ports`, `app/adapters`, `app/core`, `app/db`, `migrations`, `tests`), `pyproject` (uv, ruff, mypy strict), `pydantic-settings` avec **tous** les gardes-fous de 10.4, logging JSON + filtre de masquage, middleware `request_id`, `GET /health`, `docker-compose.yml` (service `db` PostgreSQL 17, service `api` optionnel), `Makefile` (`up`, `down`, `dev`, `migrate`, `migration`, `seed`, `test`, `lint`, `gen-keys`, `create-superadmin`, `dev-otp`), harnais pytest sur base réelle (schéma recréé par migration, transaction annulée par test) | — | `make up && make test` verts ; démarrage refusé avec `DEV_OTP_EXPOSURE_ENABLED=true APP_ENV=production` (test) |
| 02 | `spec_BE_02_schema` | Migration Alembic initiale : 16 tables de la section 4 avec **tous** types, CHECK, index, triggers append-only, fonction `unaccent` immutable, rôles PostgreSQL et privilèges ; modèles SQLAlchemy 2 async ; convention de nommage | 01 | `make migrate` puis `alembic check` sans diff ; test : `UPDATE status_history` sous rôle app → refusé ; test des CHECK principaux |
| 03 | `spec_BE_03_domaine` | Modules purs : `normalize_plate`, `normalize_phone`, masques, `FieldCipher` (AES-GCM), blind index HMAC, hash OTP, `workflow.py` (6.3–6.9, `next_applicable`, gardes, `StepState`), `Money` (Decimal) ; `KeyProvider` + `EnvKeyProvider` | 01 | Couverture 100 % branches sur `workflow.py` et les normalisations ; matrice 6.5 en test paramétré ; vecteurs de test de normalisation documentés dans le test |
| 04 | `spec_BE_04_auth_staff` | `POST /auth/staff/*`, Argon2id, JWT, dépendances `require_role`, vérification statut en base par requête, cookie refresh + rotation + détection de réutilisation, `staff_login_attempt` + rate limiting, CLI `create-superadmin`, `GET /admin/users` + validate/deactivate/reactivate | 02, 03 | Tests : login refusé en `EN_ATTENTE_VALIDATION` avec bon mot de passe (403) ; mauvais mot de passe (401) ; désactivation → requête suivante 401 ; rate limit 429 |
| 05 | `spec_BE_05_auth_client` | `SmsSender` + `LogSmsSender`, `DevOtpStore` + `/_dev/otp`, `otp_challenge` / `otp_attempt`, rate limiting SEND/VERIFY, `POST /auth/customer/*`, `customer_device`, refresh par appareil, `PUT /me/device`, `revoke-access` admin | 04 | Tests : réponse 202 identique et temps comparable (±) pour plaque connue/inconnue ; 401 unique pour tous les échecs ; verrou après 5 essais ; **test qui capture les logs du parcours et vérifie l'absence du code** ; `/_dev/otp` absent (404) si non activé |
| 06 | `spec_BE_06_dossiers` | `customer`, `vehicle`, `repair_order` : création transactionnelle 7.5.2, `reference_sequence`, recherche unifiée 7.5.1, listes/filtres/tri/pagination, fiche véhicule, modifications P09/P10, DTO staff | 04 | Tests : création complète ; `DUPLICATE_PLATE` ; `VEHICLE_HAS_OPEN_ORDER` ; recherche par téléphone local à 8 chiffres retrouve le client ; plaque saisie avec `تونس` retrouvée via saisie `TU` |
| 07 | `spec_BE_07_workflow` | `advance`, `applicability`, `release-window`, `payment-status`, `close`, `correct-status`, `cancel` ; verrou de ligne ; `expected_status` ; écriture des quatre historiques ; `is_late` ; `GET /admin/overview` | 06 | Tests d'intégration de chaque ligne des tables 6.4, 6.6, 6.7 par rôle, y compris les refus ; concurrence : deux `advance` simultanés → un seul passe |
| 08 | `spec_BE_08_notifications` | `PushSender` + `ExpoPushSender` + `LogPushSender`, catalogue `fr.json`, déclencheurs 11.1, envoi post-commit, gestion `UNREGISTERED`, `GET /admin/notifications`, CLI `check-push-receipts` | 07 | Tests avec `LogPushSender` : une ligne `notification_log` par appareil par événement ; aucune ligne pour transaction annulée ; `DeviceNotRegistered` simulé → jeton effacé ; test d'appel Expo avec `httpx` mocké |
| 09 | `spec_BE_09_routes_client` | `GET /me`, `/me/vehicles`, `/me/vehicles/{id}`, `/me/repair-orders/{id}`, DTO client (aplatissement des types de transition, absence d'auteur et de commentaire), 404 pour autrui | 07 | Tests : un client ne voit jamais un dossier d'un autre client (404) ; aucun champ `author`/`comment` dans la réponse (assertion sur le JSON) |
| 10 | `spec_BE_10_seed_docs` | Seed déterministe (1 super admin, 2 agents dont 1 en attente, 8 clients, 10 véhicules, 12 dossiers répartis sur les statuts, 2 en retard, 2 clos, 1 annulé, fourchettes, historiques cohérents), `README.md` backend (démarrage, `.env.example`, parcours de test manuel avec `make dev-otp`), CLI `purge-auth-data` | 08, 09 | `make seed` idempotent (re-exécution sans doublon) ; parcours documenté reproductible de zéro en < 10 min |
| 11 | `spec_FE_11_web_socle` | Vite + React + TS strict + Tailwind, `react-i18next` (catalogue `fr`), React Router, TanStack Query, client API typé (génération depuis OpenAPI ou typage manuel — au choix de l'implémenteur, documenté), gestion access token mémoire + refresh cookie + proxy Vite, écrans login / inscription / « compte en attente », layout responsive (barre de navigation, cibles tactiles ≥ 44 px), affichage des dates en `Africa/Tunis` via `Intl` | 04 | Login agent actif → liste ; agent en attente → écran dédié ; rechargement de page conserve la session (refresh) ; aucune chaîne en dur hors catalogue (lint `i18next/no-literal-string` ou vérification équivalente) |
| 12 | `spec_FE_12_web_atelier` | Liste des dossiers ouverts (recherche, filtres statut / retard, tri, groupement par statut), **bouton « Avancer → {étape suivante} » sur chaque ligne + feuille de confirmation = 2 interactions**, gestion `STALE_STATE` (rafraîchir et réafficher), assistant de création (client existant/nouveau → véhicule → dossier → applicabilité), saisie structurée de la plaque (9.1), fiche véhicule / dossier (identité, client, stepper, fourchette, règlement, chronologie fusionnée des quatre historiques), formulaires fourchette et règlement, applicabilité au diagnostic, **validation des étapes conditionnelles dans la feuille de confirmation d'« Avancer » depuis `DIAGNOSTIC`** (§6.6), clôture, édition client/véhicule | 11, 07 | Test Playwright : depuis la liste, un dossier avance en deux clics ; parcours création complet ; rendu vérifié en 360 px, 768 px, 1280 px |
| 13 | `spec_FE_13_web_admin` | Vue d'ensemble (compteurs par statut, retards en évidence, dossiers sans fourchette), liste incluant les dossiers clos, correction de statut (sélecteur des étapes applicables + commentaire obligatoire), annulation, applicabilité post-diagnostic (sans commentaire obligatoire), retour arrière sur règlement, gestion des comptes (badge, validation, désactivation, réactivation), réinitialisation d'accès client, journal des notifications avec filtres | 12 | Un agent ne voit ni n'atteint les écrans admin (route guard + 403 serveur testé) ; correction sans commentaire bloquée côté front et côté serveur |
| 14 | `spec_FE_14_mobile_socle` | Expo (dernier SDK stable), Expo Router, Zustand (+ persistance SecureStore pour les jetons), `react-i18next`, client API, écran plaque + téléphone (saisie structurée identique au web), écran OTP (6 cases, bouton dev 10.4), refresh transparent, déconnexion, `EXPO_PUBLIC_API_URL` vers l'IP LAN | 05, 09 | Parcours de connexion sur simulateur avec `make dev-otp` ; jeton expiré → refresh → requête rejouée ; appareil révoqué par l'admin → retour à l'écran de connexion |
| 15 | `spec_FE_15_mobile_suivi` | Liste des véhicules, écran dossier (stepper vertical : faites / en cours / à venir / non concernées, fourchette « estimation », règlement, bandeau clos/annulé), historique daté, dossiers passés, enregistrement du jeton push après permission, réception (premier plan, arrière-plan, deep link), rafraîchissement à la réception | 14, 08 | Push réel reçu sur un development build Android **ou** iOS pour un `advance` effectué dans le back-office ; capture d'écran jointe à `PROGRESS.md` ; étapes non applicables rendues distinctement |
| 16 | `spec_BE_16_recette` | Parcours de démonstration bout-en-bout scripté (`make demo` : up, migrate, seed, instructions), revue de conformité de chaque règle non négociable (section 5 du prompt : append-only, Decimal, TIMESTAMPTZ, auteur), revue des licences des dépendances (`pip-licenses`, `license-checker`), mise à jour finale de `_ai/*`, `CLAUDE.md` et `README.md` racine | 10, 13, 15 | Check-list signée dans `PROGRESS.md` ; aucune dépendance GPL/AGPL ; `make demo` fonctionne sur une machine vierge (Docker + uv + Node) |
| 17 | `spec_17_modules_optionnels` | Table `app_setting` (§4.4 bis), migration `0002`, `GET /app-config` public, `GET`/`PUT /admin/settings` (P25), garde `MODULE_DISABLED` sur `PUT /repair-orders/{id}/payment-status`, masquage du règlement dans le back-office (bandeau, colonne, formulaire, chronologie) et dans l'application client, écran « Réglages » du back-office | 16 | Bascule par le super admin effective sans redémarrage ; agent refusé en 403 sur la lecture et l'écriture des réglages ; module coupé → `403 MODULE_DISABLED` et données existantes intactes, restituées à la réactivation |

Notes :
- Les specs FE 11–13 peuvent techniquement démarrer dès BE 07 ; la séquence reste linéaire par choix de simplicité pour deux sessions d'implémentation.
- Chaque spec vit dans `_ai/specs/spec_XX_YY_nom.md` (à rédiger par la session d'implémentation à partir de ce document, avant de coder) ; `_ai/SPECS_INDEX.md` en tient le statut.

---

## 13. Questions ouvertes

Chaque question indique le défaut appliqué en l'absence de réponse et ce qu'une réponse différente change.

| # | Question | Défaut proposé | Impact si autre réponse |
|---|---|---|---|
| Q-01 | Un véhicule peut-il avoir plusieurs dossiers ouverts simultanément ? | **Un seul** (index partiel `uq_repair_order_vehicle_open`, erreur `VEHICLE_HAS_OPEN_ORDER`) | Supprimer l'index et l'erreur ; `active_order` devient une liste dans les DTO ; l'écran client doit choisir un dossier |
| Q-02 | Format de la référence de dossier ? Existe-t-il une référence dans le logiciel HFSQL à reprendre ou à saisir manuellement ? | `AAAA-NNNN` généré (ex. `2026-0042`), remise à 1 chaque année, extension à 5 chiffres au-delà de 9999 | Si référence externe : champ `reference` saisi, unicité conservée, plus de `reference_sequence` ; si préfixe souhaité (`SAS-`), simple changement de format |
| Q-03 | Le statut de règlement est-il visible du client dès le début, ou seulement à partir d'une étape ? | **Dès la création** | Ajouter une règle d'affichage côté DTO client (`payment_status = null` avant l'étape X) |
| Q-04 | Que se passe-t-il à `PRETE` puis récupération ? Le client garde-t-il l'accès à l'historique ? | Action « Clôturer » (restitution) par l'agent, dossier figé sauf règlement, notification `ORDER_CLOSED`, **historique accessible sans limite** | Si clôture automatique après N jours en `PRETE` : nécessite un scheduler, hors stack v1 |
| Q-05 | Un client peut-il avoir plusieurs numéros ? Un véhicule plusieurs clients (société, conjoint) ? | **Un numéro par client, un client par véhicule.** Deux clients peuvent partager un numéro (pas d'unicité sur `phone_hash`) ; un conjoint est enregistré comme un autre client si besoin | Multi-numéros : table `customer_phone` ; multi-clients : table de liaison `vehicle_customer` et login sur n'importe lequel — les deux sont des migrations lourdes à faire **avant** la migration initiale si voulues |
| Q-06 | Un dossier peut-il être annulé ou abandonné ? Par qui ? | **Oui**, super admin uniquement, commentaire obligatoire, clôture `ANNULE`, notification `ORDER_CANCELLED` | Si agent aussi : ligne supplémentaire dans la matrice ; si non : retirer `CANCEL`, `ANNULE`, `ANNULATION` |
| Q-07 | Valides-tu les valeurs de 8.4 (durées, seuils, essais) ? | Valeurs de 8.4 | Simple changement de `.env` ; les tests utilisent leurs propres valeurs |
| Q-08 | Convention de saisie de la plaque série normale : quel groupe à gauche, quel groupe à droite dans le champ structuré ? Écrit-on `TU`, `TUN`, ou `تونس` dans le logiciel actuel ? Peux-tu fournir 20 immatriculations réelles (ou réalistes) couvrant les séries rencontrées, pour les vecteurs de test ? | Placeholder `123 تونس 4567` (ordre à confirmer), `TUN` → `TU` | La règle 9.1 ne change pas ; seuls l'interface et les vecteurs de test dépendent de la réponse |
| Q-09 | La recherche par plaque doit-elle être partielle (ex. taper `4567` seulement) ? | **Exacte** après normalisation (conséquence du chiffrement) ; la liste des dossiers ouverts est courte et scannable | Partielle : ajouter une colonne `plate_group_hashes CHAR(64)[]` (hash de chaque groupe numérique) avec index GIN — à poser **dès la migration initiale** |
| Q-10 | Le super admin peut-il créer un compte agent directement (sans passer par la demande) ? | **Tranchée le 2026-09-09 : oui.** `POST /admin/users` crée un agent `ACTIF` avec mot de passe initial ; l'inscription + validation reste disponible | — |
| Q-11 | Un badge + liste dans le back-office suffit-il pour « recevoir » les demandes de compte ? (E-mail et web push sont hors stack.) | **Oui** | E-mail : nouveau canal, nouvelle abstraction, serveur SMTP local |
| Q-12 | Faut-il notifier le client d'un changement de règlement ? D'un changement d'applicabilité post-diagnostic ? | **Non** pour les deux | Ajouter les gabarits et déclencheurs ; trivial |
| Q-13 | La fourchette de sortie est-elle obligatoire avant de quitter une étape (ex. `DEVIS`) ? Peut-on l'effacer ? | **Non obligatoire, non effaçable** | Garde supplémentaire sur `ADVANCE` (`RELEASE_WINDOW_REQUIRED`) |
| Q-14 | Modifier le téléphone d'un client doit-il révoquer ses sessions mobiles ? | **Non** (correction de faute de frappe courante) ; l'admin dispose de `revoke-access` | Révocation automatique dans `PUT /customers/{id}` |
| Q-15 | Faut-il enregistrer le montant d'un acompte ? | **Non** (facturation hors périmètre) | Colonne `deposit_amount NUMERIC(12,3)` sur `payment_status_history`, `Decimal` en Python |
| Q-16 | Qui clôture un dossier à la restitution : l'agent ou seulement le super admin ? | **L'agent** | Retirer P17 de `AGENT` |
| Q-17 | Un agent peut-il consulter le détail et l'historique des dossiers clos ? Le prompt réserve « l'historique complet, y compris clos » au super admin. | **Oui, en lecture** (un véhicule qui revient est courant à l'accueil) ⚠ Désaccord assumé avec la lettre du prompt | Restreindre `scope=closed|all` et le détail des dossiers clos à `SUPER_ADMIN` |
| Q-18 | Le client voit-il ses dossiers clos, et combien de temps ? | **Oui, sans limite** | Filtre de durée dans les DTO client |
| Q-19 | Le client doit-il distinguer une correction admin d'une progression, et voir les commentaires ? | **Non** : types aplatis, aucun commentaire, aucun auteur | Exposer `transition_type` brut et/ou `comment` dans le DTO client |
| Q-20 | Faut-il chiffrer aussi nom et prénom ? | **Non** (recherche partielle) | Chiffrement + perte de la recherche partielle par nom ; à poser dès la migration initiale |
| Q-21 | La notification push doit-elle contenir la plaque dans le titre (visible sur écran verrouillé) ? | **Tranchée le 2026-09-09 : non.** Titre `SAS Auto · {marque modèle}` ; aucune plaque dans les notifications | — |
| Q-22 | Push réel : disposes-tu d'un compte Expo/EAS, d'identifiants FCM, d'un compte Apple Developer ? Sur quelle plateforme veux-tu valider le push en v1 ? | Android sur development build | Sans ces prérequis, le push réel n'est pas testable ; `PUSH_PROVIDER=log` couvre tout le reste |
| Q-23 | Faut-il un champ « notes internes » sur le dossier (ex. « attente pièce fournisseur ») ? | **Non** en v1 | Colonne `internal_notes TEXT` + historique ou non ; jamais exposée au client |
| Q-24 | Faut-il stocker le VIN, le kilométrage, ou le nom de l'assureur/assistance (usage interne) ? | **Non** en v1 | Colonnes sur `vehicle` / `repair_order`, jamais exposées au client |
| Q-25 | Énumérations métier en français (`PRETE`, `ACTIF`, `RESTITUE`…) et identifiants techniques en anglais : confirmes-tu ce compromis, ou préfères-tu tout en anglais (`READY`, `ACTIVE`, `DELIVERED`) ? | **Français pour le métier** [D-03] | Renommage global avant la migration initiale, coût nul maintenant, élevé après |
| Q-26 | La date d'entrée est-elle une date (jour) ou un horodatage ? | **Date** | `TIMESTAMPTZ` |
| Q-27 | Y a-t-il des contraintes réglementaires tunisiennes sur les données personnelles ou les SMS que tu veux voir prises en compte dès la v1 ? Je n'en affirme aucune. | Aucune règle spécifique au-delà du chiffrement demandé | À intégrer en 8.5 selon la réponse |

---

## 14. Décisions prises

| # | Décision | Justification |
|---|---|---|
| D-01 | Deux frontends distincts (web back-office, mobile Expo) | Imposé ; tableaux denses vs push natif |
| D-02 | Table `customer`, rôle `CLIENT` conservé | Évite la confusion « client HTTP » dans le code tout en gardant le rôle imposé |
| D-03 | Énumérations métier en français (valeurs du prompt), énumérations techniques et identifiants en anglais | Le vocabulaire métier est lu par le gérant (base, exports, logs) ; le prompt fixe déjà les valeurs principales en français [Q-25] |
| D-04 | UUID générés par PostgreSQL (`gen_random_uuid()`) | Pas de clé naturelle, pas de fuite de cardinalité, prêt pour le multi-tenant |
| D-05 | `VARCHAR` + `CHECK` au lieu de types `ENUM` PostgreSQL | Ajout/renommage de valeur par simple migration transactionnelle |
| D-06 | Quatre tables d'historique append-only, protégées par trigger **et** privilèges | Défense en profondeur : le code, le rôle et le trigger doivent tous être contournés pour altérer l'historique |
| D-07 | `current_status` et `payment_status` dénormalisés sur `repair_order` | Listes et filtres performants ; l'historique reste la source de vérité et un test vérifie la cohérence |
| D-08 | Deux hash séparés (plaque, téléphone) plutôt qu'un hash combiné | Permet la recherche back-office par l'un ou l'autre ; le login joint les deux |
| D-09 | AES-256-GCM avec AAD `table.colonne` et préfixe de version | Authentifié, standard, rotation possible sans changer le type de colonne |
| D-10 | HMAC-SHA256 à pepper pour les index de recherche et l'OTP, salé par l'id du challenge | Espaces de valeurs trop petits pour un hash non secret ; HMAC est rapide et déterministe (nécessaire pour un index) |
| D-11 | Challenge OTP « fantôme » pour les couples inconnus, envoi SMS différé après la réponse | Même chemin de code, même réponse, même comptage ; la seule différence (une ligne `notification_log` et une tâche d'envoi post-réponse) est invisible de l'extérieur |
| D-12 | Rate limiting calculé en base (`otp_attempt`, `staff_login_attempt`) | Pas de Redis dans la stack ; auditabilité gratuite ; volumes faibles |
| D-13 | `asyncpg` plutôt que `psycopg` | `psycopg` est LGPL ; le prompt interdit le copyleft fort mais je préfère éviter toute ambiguïté |
| D-14 | Refresh token rotatif avec détection de réutilisation par famille | Un jeton volé puis rejoué révoque l'appareil entier |
| D-15 | Web : refresh en cookie `HttpOnly` ; mobile : `SecureStore` | Le refresh ne doit pas être lisible par du JavaScript injecté |
| D-16 | Statut du compte / de l'appareil vérifié en base à chaque requête | Révocation immédiate sans liste noire de JWT, au prix d'une lecture indexée par requête |
| D-17 | Clôture = attribut du dossier + ligne `CLOTURE` dans l'historique, pas de dixième statut | Le processus client reste à neuf étapes ; la chronologie reste complète |
| D-18 | Annulation = clôture avec motif `ANNULE` | Même mécanisme, pas de statut parasite dans la progression |
| D-19 | Applicabilité modifiable seulement pour les étapes strictement après la courante | Garantit l'invariant « le statut courant est applicable » sans cas particulier |
| D-20 | Pas de push pour règlement et applicabilité | Le prompt cible statut et fourchette ; éviter le bruit |
| D-21 | Envoi post-commit via `BackgroundTasks`, sans file ni réessai | Pas de worker dans la stack ; l'échec est journalisé et visible par l'admin |
| D-22 | Exposition dev de l'OTP par store mémoire + route `/_dev/otp`, refusée au démarrage hors `local` | Le code n'est ni loggé ni persisté ; impossible à activer par accident en production |
| D-23 | Codes d'erreur stables, messages traduits par les frontends | Prépare l'arabe ; le backend ne connaît pas la langue de l'agent |
| D-24 | Noms en clair, téléphone et plaque chiffrés | Périmètre du prompt ; la recherche par nom doit rester partielle |
| D-25 | Recherche exacte sur plaque/téléphone via hash, partielle sur nom via trigrammes | Conséquence directe du chiffrement applicatif |
| D-26 | Un dossier ouvert par véhicule (index partiel) | Simplifie l'écran client et la fiche ; réversible tant que la migration initiale n'est pas figée [Q-01] |
| D-27 | Référence `AAAA-NNNN` par table de séquence verrouillée | Lisible, sans trou, sans dépendance à un logiciel externe [Q-02] |
| D-28 | Fourchette et date d'entrée en `DATE` | Le métier raisonne en jours ; évite les erreurs de fuseau |
| D-29 | Demandes de compte signalées par badge in-app | Aucun canal staff (e-mail, web push) dans la stack |
| D-30 | Premier super admin créé par CLI | Aucune route publique ne doit pouvoir créer un super admin |
| D-31 | Aucune colonne monétaire en v1 ; convention `NUMERIC(12,3)` / `Decimal` documentée et vérifiée par lint (interdiction de `float` dans `app/domain`) | Le prompt l'exige pour tout montant futur |
| D-32 | Pas de `organization_id` en v1 ; liste des contraintes à élargir (4.4) | Demandé : prêt sans construire |
| D-33 | `react-i18next` sur web et mobile, catalogue serveur pour les push | Un seul outil i18n, MIT, support RTL prévu |
| D-34 | Rôle PostgreSQL applicatif sans `DELETE` et sans `UPDATE` sur l'historique | Aucune suppression métier en v1 ; défense en profondeur |
| D-35 | `expected_status` obligatoire sur `advance` + verrou de ligne | L'action la plus fréquente, sur tactile, doit être idempotente face au double-tap |
| D-36 | Toute écriture métier a un auteur `app_user` ; le client n'écrit jamais | Règle du prompt ; simplifie l'audit |
| D-37 | Séquence de specs backend d'abord, puis web, puis mobile, recette en dernier | Chaque frontend s'appuie sur une API testée ; deux sessions d'implémentation linéaires |
| D-38 | Tests de domaine purs, tests API sur PostgreSQL réel (pas SQLite) | Les CHECK, triggers, index partiels et privilèges font partie de la spec et doivent être testés |
| D-39 | Licences : uniquement MIT, BSD, Apache-2.0, ISC, PostgreSQL ; vérification automatisée en spec 16 | Licence propriétaire du produit |
| D-40 | Aucun commentaire obligatoire sur un changement d'applicabilité, dans aucune phase | Décision du propriétaire du 2026-09-09 : c'est un constat d'atelier, pas une correction. Le commentaire obligatoire reste sur ce qui réécrit l'histoire du dossier : `CORRECT`, `CANCEL`, retour arrière de règlement |
| D-41 | L'applicabilité se déclare à la création, se modifie librement pendant `DIAGNOSTIC`, et est **rappelée pour validation dans la confirmation d'« Avancer » depuis `DIAGNOSTIC`** | Décision du propriétaire du 2026-09-09 : le diagnostic est le moment où l'atelier sait quelles étapes s'appliquent ; le rappel évite de découvrir l'oubli trois étapes plus loin, sans ajouter d'écran ni d'appel API |
| D-40 | Versions non figées (Expo SDK, Vite, React) : « dernière stable au moment de l'implémentation », figées dans les lockfiles | Éviter de spécifier une version que je ne peux pas vérifier aujourd'hui |

---

*Fin de la spécification. En attente de validation des questions de la section 13 avant toute implémentation.*
