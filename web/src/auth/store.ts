import { useSyncExternalStore } from "react";

import type { Schemas } from "@sas-connect/api-client";

export type StaffUser = Schemas["UserView"];

interface AuthState {
  accessToken: string | null; // en mémoire uniquement, jamais en localStorage (SPECS §8.3)
  user: StaffUser | null;
  ready: boolean; // vrai après la tentative de rafraîchissement initiale
}

let state: AuthState = { accessToken: null, user: null, ready: false };
const listeners = new Set<() => void>();

function emit() {
  for (const listener of listeners) listener();
}

export const authStore = {
  get: () => state,
  set(partial: Partial<AuthState>) {
    state = { ...state, ...partial };
    emit();
  },
  signIn(accessToken: string, user: StaffUser) {
    state = { accessToken, user, ready: true };
    emit();
  },
  signOut() {
    state = { accessToken: null, user: null, ready: true };
    emit();
  },
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};

export function useAuth(): AuthState {
  return useSyncExternalStore(authStore.subscribe, authStore.get, authStore.get);
}

export function isSuperAdmin(user: StaffUser | null): boolean {
  return user?.role === "SUPER_ADMIN";
}
