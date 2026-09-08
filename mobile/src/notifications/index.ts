import Constants from "expo-constants";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import { router } from "expo-router";
import { Platform } from "react-native";

import { api } from "../api/client";
import { useAuth } from "../store/auth";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

/**
 * Demande la permission (après la première connexion, jamais avant), obtient le jeton Expo et
 * l'enregistre via `PUT /me/device` si différent du dernier connu (SPECS §11.4).
 * Prérequis pour un push réel : projet EAS (`extra.eas.projectId`) et identifiants FCM.
 */
export async function registerPushToken(): Promise<string | null> {
  if (!Device.isDevice) return null;
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("default", {
      name: "default",
      importance: Notifications.AndroidImportance.HIGH,
    });
  }
  const existing = await Notifications.getPermissionsAsync();
  const status = existing.granted ? existing : await Notifications.requestPermissionsAsync();
  if (!status.granted) return null;
  const projectId = Constants.expoConfig?.extra?.eas?.projectId as string | undefined;
  const token = (await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined)).data;
  const { lastPushToken, setLastPushToken } = useAuth.getState();
  if (token !== lastPushToken) {
    const result = await api.PUT("/api/v1/me/device", { body: { push_token: token } });
    if (result.response.ok) setLastPushToken(token);
  }
  return token;
}

export async function disablePush(): Promise<void> {
  await api.PUT("/api/v1/me/device", { body: { push_token: null } });
  useAuth.getState().setLastPushToken(null);
}

/** Appui sur une notification → écran du dossier (données `type` / `repair_order_id`). */
export function subscribeToNotificationTaps(onReceived: () => void): () => void {
  const received = Notifications.addNotificationReceivedListener(onReceived);
  const tapped = Notifications.addNotificationResponseReceivedListener((response) => {
    const data = response.notification.request.content.data as { type?: string; repair_order_id?: string };
    if (data.type === "REPAIR_ORDER" && data.repair_order_id) {
      router.push({ pathname: "/(app)/orders/[id]", params: { id: data.repair_order_id } });
    }
  });
  return () => {
    received.remove();
    tapped.remove();
  };
}
