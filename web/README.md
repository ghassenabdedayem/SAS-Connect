# SAS-Connect — back-office web (atelier + admin)

React 19 + Vite + TypeScript + Tailwind v4, responsive PC / tablette / téléphone. Consomme l'API via
le client typé `shared/api` (généré depuis `openapi.json`, lecture seule).

```
npm install          # après `make api-client` (génération de shared/api/src/schema.d.ts)
npm run dev          # http://localhost:5173, proxy /api → http://localhost:8000
npm run typecheck    # tsc
npm run test         # vitest (dates, formats)
npm run lint         # eslint + i18next/no-literal-string
```

Points d'attention :
- **Avancer un dossier = deux interactions** depuis la liste : bouton « Avancer → étape » sur la
  carte, puis feuille de confirmation. `expected_status` est envoyé ; un `STALE_STATE` rafraîchit
  la liste.
- Jeton d'accès en mémoire, rafraîchissement par cookie `HttpOnly` (`X-Requested-With: SAS-Connect`).
- Toutes les chaînes passent par `src/i18n/fr.json` (l'arabe RTL viendra par un second catalogue).
- Les gardes de route côté client sont un confort : chaque route serveur porte son contrôle de rôle.
