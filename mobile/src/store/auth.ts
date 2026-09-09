import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  deviceId: string | null;
  customerId: string | null;
  firstName: string | null;
  lastPushToken: string | null;
  hydrated: boolean;
  signIn: (s: { accessToken: string; refreshToken: string; deviceId: string; customerId: string; firstName: string }) => void;
  setAccessToken: (accessToken: string, refreshToken: string) => void;
  setLastPushToken: (token: string | null) => void;
  signOut: () => void;
}

// Les jetons ne vont jamais dans AsyncStorage : SecureStore uniquement (SPECS D-15).
const secureStorage = {
  getItem: (name: string) => SecureStore.getItemAsync(name),
  setItem: (name: string, value: string) => SecureStore.setItemAsync(name, value),
  removeItem: (name: string) => SecureStore.deleteItemAsync(name),
};

// `expo-secure-store` n'a pas d'implémentation web. Le web n'est qu'une cible de recette :
// les jetons y restent en mémoire de l'onglet courant, jamais dans localStorage (décision du
// 2026-09-10). Conséquence assumée : un rechargement de page réclame une nouvelle connexion.
const memory = new Map<string, string>();
const memoryStorage = {
  getItem: async (name: string) => memory.get(name) ?? null,
  setItem: async (name: string, value: string) => {
    memory.set(name, value);
  },
  removeItem: async (name: string) => {
    memory.delete(name);
  },
};

const tokenStorage = Platform.OS === "web" ? memoryStorage : secureStorage;

export const useAuth = create<AuthState>()(
  persist(
    (set): AuthState => ({
      accessToken: null,
      refreshToken: null,
      deviceId: null,
      customerId: null,
      firstName: null,
      lastPushToken: null,
      hydrated: false,
      signIn: (s) => set({ ...s }),
      setAccessToken: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      setLastPushToken: (lastPushToken) => set({ lastPushToken }),
      signOut: () =>
        set({ accessToken: null, refreshToken: null, deviceId: null, customerId: null, firstName: null, lastPushToken: null }),
    }),
    {
      name: "sas-connect-auth",
      storage: createJSONStorage(() => tokenStorage),
      // Appelé que la lecture ait réussi ou échoué : sans cela, une erreur de stockage
      // laisserait l'application bloquée sur l'écran de chargement.
      onRehydrateStorage: () => () => useAuth.setState({ hydrated: true }),
      partialize: (s) => ({
        accessToken: s.accessToken,
        refreshToken: s.refreshToken,
        deviceId: s.deviceId,
        customerId: s.customerId,
        firstName: s.firstName,
        lastPushToken: s.lastPushToken,
      }),
    },
  ),
);
