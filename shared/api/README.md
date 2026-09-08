# Client API partagé

- `openapi.json` : schéma figé, exporté par `make openapi` (backend). Ne pas éditer à la main.
- `src/schema.d.ts` : types générés par `npm run generate` (`openapi-typescript`, MIT). Ne pas éditer.
- `src/index.ts` : fabrique `createApiClient` (`openapi-fetch`, MIT) avec injection du jeton et
  rejeu après rafraîchissement.

Régénération, uniquement après un changement d'API validé : `make api-client` (Node.js requis).
Les frontends consomment ce paquet en lecture seule.
