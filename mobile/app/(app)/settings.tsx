import { useQuery } from "@tanstack/react-query";
import { Stack, router } from "expo-router";
import { useState } from "react";
import { ScrollView, StyleSheet, Text } from "react-native";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../src/api/client";
import { Button, Card, ErrorText, Loading } from "../../src/components/ui";
import { disablePush, registerPushToken } from "../../src/notifications";
import { useAuth } from "../../src/store/auth";

export default function SettingsScreen() {
  const { t } = useTranslation();
  const { refreshToken, signOut } = useAuth();
  const [error, setError] = useState<unknown>(null);
  const me = useQuery({ queryKey: ["me"], queryFn: async () => unwrap(await api.GET("/api/v1/me")) });

  async function logout() {
    try {
      if (refreshToken) await api.POST("/api/v1/auth/customer/logout", { body: { refresh_token: refreshToken } });
    } finally {
      signOut();
      router.replace("/(auth)/login");
    }
  }

  if (me.isPending) return <Loading />;
  const enabled = me.data?.device.push_enabled ?? false;
  return (
    <>
      <Stack.Screen options={{ title: t("settings.title") }} />
      <ScrollView contentContainerStyle={styles.container}>
        <Card>
          <Text style={styles.label}>{t("settings.notifications")}</Text>
          <Text style={styles.value}>{enabled ? t("settings.enabled") : t("settings.disabled")}</Text>
          <Text style={styles.meta}>
            {t("settings.device")} : {me.data?.device.platform}
          </Text>
          <ErrorText error={error} />
          <Button
            label={enabled ? t("settings.disabled") : t("settings.enable")}
            variant="secondary"
            onPress={async () => {
              setError(null);
              try {
                if (enabled) await disablePush();
                else await registerPushToken();
                await me.refetch();
              } catch (err) {
                setError(err);
              }
            }}
          />
        </Card>
        <Button label={t("auth.logout")} onPress={logout} />
      </ScrollView>
    </>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 16, backgroundColor: "#f8fafc", flexGrow: 1 },
  label: { fontSize: 14, fontWeight: "600", color: "#64748b", textTransform: "uppercase" },
  value: { fontSize: 18, fontWeight: "600", color: "#0f172a" },
  meta: { color: "#64748b" },
});
