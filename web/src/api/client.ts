import { asApiError, createApiClient, type ApiError } from "@sas-connect/api-client";

import { authStore } from "../auth/store";

export const CSRF_HEADER = "X-Requested-With";
export const CSRF_VALUE = "SAS-Connect";

let refreshing: Promise<string | null> | null = null;

/** Rafraîchit la session staff via le cookie HttpOnly (une seule tentative à la fois). */
export async function refreshSession(): Promise<string | null> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const response = await fetch("/api/v1/auth/staff/refresh", {
          method: "POST",
          credentials: "include",
          headers: { [CSRF_HEADER]: CSRF_VALUE },
        });
        if (!response.ok) {
          authStore.signOut();
          return null;
        }
        const body = (await response.json()) as { access_token: string; user: never };
        authStore.signIn(body.access_token, body.user);
        return body.access_token;
      } catch {
        authStore.signOut();
        return null;
      } finally {
        refreshing = null;
      }
    })();
  }
  return refreshing;
}

export const api = createApiClient({
  baseUrl: "",
  credentials: "include",
  getAccessToken: () => authStore.get().accessToken,
  onUnauthorized: refreshSession,
  extraHeaders: { [CSRF_HEADER]: CSRF_VALUE },
});

export class RequestError extends Error {
  constructor(
    public readonly status: number,
    public readonly error: ApiError | null,
  ) {
    super(error?.message ?? `HTTP ${status}`);
  }
  get code(): string {
    return this.error?.code ?? "UNKNOWN";
  }
}

/** Convertit une réponse openapi-fetch en valeur ou lève `RequestError`. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok) {
    throw new RequestError(result.response.status, asApiError(result.error));
  }
  return result.data as T;
}
