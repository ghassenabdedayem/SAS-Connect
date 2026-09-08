# Index des specs — SAS-Connect

Source : `SPECS.md` §12. Le numéro est l'ordre d'implémentation. Une spec ne démarre que si toutes les précédentes sont **Fait**.

Statuts : `À faire` · `En cours` · `Fait` · `Bloqué (raison)`

| # | Spec | Fichier | Statut | Démarrée | Terminée | Notes |
|---|---|---|---|---|---|---|
| 01 | Socle backend | `_ai/specs/spec_BE_01_socle.md` | À faire | | | |
| 02 | Schéma et migration initiale | `_ai/specs/spec_BE_02_schema.md` | À faire | | | Figer les réponses Q-01, Q-05, Q-09, Q-20, Q-25 **avant** |
| 03 | Domaine pur | `_ai/specs/spec_BE_03_domaine.md` | À faire | | | Vecteurs de plaques Q-08 |
| 04 | Authentification staff | `_ai/specs/spec_BE_04_auth_staff.md` | À faire | | | |
| 05 | Authentification client (OTP) | `_ai/specs/spec_BE_05_auth_client.md` | À faire | | | |
| 06 | Clients, véhicules, dossiers | `_ai/specs/spec_BE_06_dossiers.md` | À faire | | | Q-02 |
| 07 | Workflow | `_ai/specs/spec_BE_07_workflow.md` | À faire | | | Q-06, Q-13, Q-16 |
| 08 | Notifications | `_ai/specs/spec_BE_08_notifications.md` | À faire | | | Q-12, Q-21, Q-22 |
| 09 | Routes client | `_ai/specs/spec_BE_09_routes_client.md` | À faire | | | Q-03, Q-18, Q-19 |
| 10 | Seed et documentation | `_ai/specs/spec_BE_10_seed_docs.md` | À faire | | | |
| 11 | Web — socle | `_ai/specs/spec_FE_11_web_socle.md` | À faire | | | |
| 12 | Web — atelier | `_ai/specs/spec_FE_12_web_atelier.md` | À faire | | | Q-08, Q-09 |
| 13 | Web — admin | `_ai/specs/spec_FE_13_web_admin.md` | À faire | | | Q-10, Q-11 |
| 14 | Mobile — socle | `_ai/specs/spec_FE_14_mobile_socle.md` | À faire | | | |
| 15 | Mobile — suivi et push | `_ai/specs/spec_FE_15_mobile_suivi.md` | À faire | | | Q-22 |
| 16 | Recette bout-en-bout | `_ai/specs/spec_BE_16_recette.md` | À faire | | | |

## Procédure

1. Avant de coder une spec, rédiger son fichier dans `_ai/specs/` à partir de `SPECS.md` (objectif, fichiers touchés, tests, critères d'acceptation). Le fichier ne redéfinit rien : il **cite** les sections de `SPECS.md`.
2. Passer la ligne en `En cours` avec la date.
3. À la fin : critères vérifiés, sortie des commandes dans `PROGRESS.md`, ligne en `Fait`.
