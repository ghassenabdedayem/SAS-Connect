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
| — | Bloc 2 prompt C : OpenAPI figé + client TS partagé | Fait (client TS non généré : Node absent) | 2026-09-09 | `0a5386a`, `shared/api` |
| 11 | Web — socle | Fait (non vérifié) | 2026-09-09 | `318a76c` ; Node absent |
| 12 | Web — atelier | Fait (non vérifié) | 2026-09-09 | `318a76c` |
| 13 | Web — admin | Fait (non vérifié) | 2026-09-09 | `318a76c` |
| 14 | Mobile — socle | Fait (non vérifié) | 2026-09-09 | `318a76c` |
| 15 | Mobile — suivi et push | Fait (non vérifié) | 2026-09-09 | `318a76c` ; push réel non testé (EAS/FCM/development build requis, Q-22) |
| 16 | Recette bout-en-bout | Fait au niveau API | 2026-09-09 | `scripts/acceptance_v1.ps1` ; recette frontend à faire après installation de Node |

## Reste à faire après installation de Node.js

1. `make api-client` (génère `shared/api/src/schema.d.ts`).
2. `cd web && npm install && npm run typecheck && npm run lint && npm run test && npm run dev` ; vérifier la liste des dossiers en 360 / 768 / 1280 px et l'avancement en deux interactions.
3. `cd mobile && npm install && npm run typecheck && npx expo start` ; parcours OTP avec `make dev-otp` ; push réel sur development build (Q-22).
4. Revue des licences JS (`npx license-checker --summary`) : aucune GPL/AGPL attendue (React, Vite, Tailwind, TanStack, i18next, Expo, Zustand, openapi-fetch/typescript sont MIT).
