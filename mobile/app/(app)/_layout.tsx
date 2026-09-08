import { useQueryClient } from "@tanstack/react-query";
import { Redirect, Stack } from "expo-router";
import { useEffect } from "react";

import { registerPushToken, subscribeToNotificationTaps } from "../../src/notifications";
import { useAuth } from "../../src/store/auth";

export default function AppLayout() {
  const { hydrated, accessToken } = useAuth();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!accessToken) return;
    void registerPushToken().catch(() => null);
    // Une notification reçue en premier plan rafraîchit les dossiers affichés.
    return subscribeToNotificationTaps(() => void queryClient.invalidateQueries());
  }, [accessToken, queryClient]);

  if (!hydrated) return null;
  if (!accessToken) return <Redirect href="/(auth)/login" />;
  return (
    <Stack screenOptions={{ headerTintColor: "#1e40af", headerTitleStyle: { fontWeight: "700" } }}>
      <Stack.Screen name="index" options={{ title: "SAS-Connect" }} />
    </Stack>
  );
}
