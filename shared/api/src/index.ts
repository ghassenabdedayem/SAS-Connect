/**
 * Client HTTP typé, partagé par `web/` et `mobile/` (prompt C, bloc 2).
 *
 * `schema.d.ts` est généré par `npm run generate` à partir de `openapi.json` (lui-même exporté par
 * `make openapi`). Ces deux fichiers sont en lecture seule pour les frontends : toute évolution de
 * l'API passe par le backend, puis par une régénération explicite.
 */
import createClient, { type Middleware } from "openapi-fetch";

import type { components, paths } from "./schema";

export type Paths = paths;
export type Schemas = components["schemas"];

/** Enveloppe d'erreur de SPECS §7.1 (non décrite comme composant dans le schéma OpenAPI). */
export interface ApiError {
  code: string;
  message: string;
  details: Record<string, unknown>;
  request_id: string | null;
}

export interface ClientOptions {
  baseUrl: string;
  /** Fournit le jeton d'accès courant (mémoire ou SecureStore). */
  getAccessToken: () => string | null | Promise<string | null>;
  /** Appelé sur 401 : tente un rafraîchissement et renvoie le nouveau jeton, ou null. */
  onUnauthorized?: () => Promise<string | null>;
  /** En-têtes supplémentaires (ex. `X-Requested-With` pour le refresh staff). */
  extraHeaders?: Record<string, string>;
  credentials?: RequestCredentials;
}

export function createApiClient(options: ClientOptions) {
  const client = createClient<paths>({
    baseUrl: options.baseUrl,
    credentials: options.credentials,
  });

  const auth: Middleware = {
    async onRequest({ request }) {
      const token = await options.getAccessToken();
      if (token) request.headers.set("Authorization", `Bearer ${token}`);
      for (const [key, value] of Object.entries(options.extraHeaders ?? {})) {
        request.headers.set(key, value);
      }
      return request;
    },
    async onResponse({ request, response }) {
      if (response.status !== 401 || !options.onUnauthorized) return response;
      if (request.url.includes("/auth/")) return response;
      const fresh = await options.onUnauthorized();
      if (!fresh) return response;
      const retry = request.clone();
      retry.headers.set("Authorization", `Bearer ${fresh}`);
      return fetch(retry);
    },
  };
  client.use(auth);
  return client;
}

export type ApiClient = ReturnType<typeof createApiClient>;

/** Extrait l'enveloppe d'erreur de SPECS §7.1 depuis une réponse openapi-fetch. */
export function asApiError(error: unknown): ApiError | null {
  if (error && typeof error === "object" && "code" in error && "message" in error) {
    return error as ApiError;
  }
  return null;
}
