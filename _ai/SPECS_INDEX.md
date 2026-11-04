# Index des specs — SAS-Connect

Source : `SPECS.md` §12. Le numéro est l'ordre d'implémentation.

Statuts : `À faire` · `En cours` · `Fait` · `Fait (non vérifié)` · `Bloqué (raison)`

| # | Spec | Statut | Terminée | Commit / notes |
|---|---|---|---|---|
| 01 | Socle backend | Fait | 2026-09-08 | `edc004e` |
| 02 | Schéma et migration initiale | Fait | 2026-09-08 | `1afcd2a` ; Q-01, Q-05, Q-09, Q-20, Q-25 figés |
| 03 | Domaine pur | Fait | 2026-09-08 | `3726516` |
| 04 | Authentification staff | Fait | 2026-09-08 | `e188010`, `ba75f06` |
| 05 | Authentification client (OTP) | Fait | 2026-09-08 | `c88b208`, recette `55aa2af` |
| 06 | Clients, véhicules, dossiers | Fait | 2026-09-09 | `24e0609` ; Q-02 défaut `AAAA-NNNN` |
| 07 | Workflow | Fait | 2026-09-09 | `24e0609` ; Q-06, Q-13, Q-16 défauts |
| 08 | Notifications | Fait | 2026-09-09 | `24e0609` ; repli SMS et titre sans plaque décidés le 2026-09-09 ; reçus Expo par CLI |
| 09 | Routes client | Fait | 2026-09-09 | `24e0609` ; Q-03, Q-18, Q-19 défauts |
| 10 | Seed et documentation | Fait | 2026-09-09 | `8aa84f7` ; `purge-auth-data`, `check-push-receipts` |
| — | Bloc 2 prompt C : OpenAPI figé + client TS partagé | Fait | 2026-09-10 | `0a5386a`, `shared/api` ; `schema.d.ts` généré et committé (`c1d690b`) |
| 11 | Web — socle | Fait (compilé, recette manuelle en cours) | 2026-09-10 | `318a76c`, `c1d690b` |
| 12 | Web — atelier | Fait (compilé, recette manuelle en cours) | 2026-09-10 | `318a76c`, `c1d690b` |
| 13 | Web — admin | Fait (compilé, recette manuelle en cours) | 2026-09-10 | `318a76c`, `c1d690b` |
| 14 | Mobile — socle | Fait (compilé, recette web en cours) | 2026-09-10 | `318a76c`, `20319d1` |
| 15 | Mobile — suivi et push | Fait (compilé) ; push réel non testable sans development build | 2026-09-10 | `318a76c`, `20319d1` ; Q-22 |
| 16 | Recette bout-en-bout | Fait au niveau API ; recette frontend guidée livrée (phase D) | 2026-09-10 | `scripts/acceptance_v1.ps1` ; procédure dans le compte rendu de phase D |
| 17 | Modules optionnels (interrupteur du règlement) | Fait | 2026-09-09 | `app_setting`, migration `0002`, `MODULE_DISABLED`, écran Réglages |
| 18 | Applicabilité simplifiée (validation à la sortie du diagnostic, aucun commentaire obligatoire) | Fait | 2026-09-09 | [D-40], [D-41] ; `AdvanceSheet.tsx` ; aucune migration |

## Reste à faire

1. Dérouler la procédure de recette manuelle de la phase D (back-office responsive, avancement en deux interactions, parcours client sur Expo web, vue admin, étanchéité client).
2. Push réel : projet EAS, identifiants FCM, development build (Q-22).
3. Revue des licences : refaite en phase D, aucune GPL/AGPL/LGPL.
