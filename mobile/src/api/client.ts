import { asApiError, createApiClient, type ApiError } from "@sas-connect/api-client";

import { useAuth } from "../store/auth";

export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000";
export const DEV_OTP_ENABLED = __DEV__ && process.env.EXPO_PUBLIC_DEV_OTP_ENABLED === "true";

let refreshing: Promise<string | null> | null = null;

/** Rotation du refresh token (SPECS D-14). En cas d'échec : retour à l'écran de connexion. */
export async function refreshSession(): Promise<string | null> {
  if (!refreshing) {
    refreshing = (async () => {
      const { refreshToken } = useAuth.getState();
      if (!refreshToken) return null;
      try {
        const response = await fetch(`${API_URL}/api/v1/auth/customer/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (!response.ok) {
          useAuth.getState().signOut();
          return null;
        }
        const body = (await response.json()) as { access_token: string; refresh_token: string };
        useAuth.getState().setAccessToken(body.access_token, body.refresh_token);
        return body.access_token;
      } catch {
        return null;
      } finally {
        refreshing = null;
      }
    })();
  }
  return refreshing;
}

export const api = createApiClient({
  baseUrl: API_URL,
  getAccessToken: () => useAuth.getState().accessToken,
  onUnauthorized: refreshSession,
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

export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok) {
    throw new RequestError(result.response.status, asApiError(result.error));
  }
  return result.data as T;
}
