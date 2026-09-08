# Index des specs — SAS-Connect

Source : `SPECS.md` §12. Le numéro est l'ordre d'implémentation. Une spec ne démarre que si toutes les précédentes sont **Fait**.

Statuts : `À faire` · `En cours` · `Fait` · `Bloqué (raison)`

| # | Spec | Fichier | Statut | Démarrée | Terminée | Notes |
|---|---|---|---|---|---|---|
| 01 | Socle backend | — (rédigée dans `PROGRESS.md`) | Fait | 2026-09-08 | 2026-09-08 | Commit `edc004e` |
| 02 | Schéma et migration initiale | — | Fait | 2026-09-08 | 2026-09-08 | Commit `1afcd2a` ; défauts Q-01, Q-05, Q-09, Q-20, Q-25 figés |
| 03 | Domaine pur | — | Fait | 2026-09-08 | 2026-09-08 | Commit `3726516` ; Q-08 `TUN`→`TU` par défaut |
| 04 | Authentification staff | — | Fait | 2026-09-08 | 2026-09-08 | Commits `e188010` (abstractions) et `ba75f06` |
| 05 | Authentification client (OTP) | — | Fait | 2026-09-08 | 2026-09-08 | Voir `PROGRESS.md` ; `ExpoPushSender` reporté à la 08 |
| 06 | Clients, véhicules, dossiers | `_ai/specs/spec_BE_06_dossiers.md` | À faire | | | Q-02 |
| 07 | Workflow | `_ai/specs/spec_BE_07_workflow.md` | À faire | | | Q-06, Q-13, Q-16 — le domaine (`workflow.py`) est déjà livré et testé |
| 08 | Notifications | `_ai/specs/spec_BE_08_notifications.md` | À faire | | | Q-12, Q-21, Q-22 — `ExpoPushSender`, déclencheurs, reçus |
| 09 | Routes client | `_ai/specs/spec_BE_09_routes_client.md` | À faire | | | Q-03, Q-18, Q-19 — `PUT /me/device` déjà livré |
| 10 | Seed et documentation | `_ai/specs/spec_BE_10_seed_docs.md` | À faire | | | `purge-auth-data`, `check-push-receipts` |
| 11 | Web — socle | `_ai/specs/spec_FE_11_web_socle.md` | À faire | | | |
| 12 | Web — atelier | `_ai/specs/spec_FE_12_web_atelier.md` | À faire | | | Q-08, Q-09 |
| 13 | Web — admin | `_ai/specs/spec_FE_13_web_admin.md` | À faire | | | Q-10, Q-11 |
| 14 | Mobile — socle | `_ai/specs/spec_FE_14_mobile_socle.md` | À faire | | | |
| 15 | Mobile — suivi et push | `_ai/specs/spec_FE_15_mobile_suivi.md` | À faire | | | Q-22 |
| 16 | Recette bout-en-bout | `_ai/specs/spec_BE_16_recette.md` | À faire | | | |

Phase B (prompt B) = specs 01 à 05. Phase C = specs 06 à 16.

## Procédure

1. Avant de coder une spec, rédiger son fichier dans `_ai/specs/` à partir de `SPECS.md` (objectif, fichiers touchés, tests, critères d'acceptation). Le fichier ne redéfinit rien : il **cite** les sections de `SPECS.md`. (Les specs 01–05 ont été conduites directement depuis `SPECS.md` et documentées dans `PROGRESS.md`.)
2. Passer la ligne en `En cours` avec la date.
3. À la fin : critères vérifiés, sortie des commandes dans `PROGRESS.md`, ligne en `Fait`.
