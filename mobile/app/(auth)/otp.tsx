import * as Device from "expo-device";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { Platform, ScrollView, StyleSheet, Text } from "react-native";
import { useTranslation } from "react-i18next";

import { API_URL, DEV_OTP_ENABLED, api, unwrap } from "../../src/api/client";
import { Button, ErrorText, Input } from "../../src/components/ui";
import { useAuth } from "../../src/store/auth";

export default function OtpScreen() {
  const { t } = useTranslation();
  const { plate, phone } = useLocalSearchParams<{ plate: string; phone: string }>();
  const [code, setCode] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const signIn = useAuth((s) => s.signIn);

  async function verify() {
    setBusy(true);
    setError(null);
    try {
      const body = unwrap(
        await api.POST("/api/v1/auth/customer/otp/verify", {
          body: {
            plate: plate ?? "",
            phone: phone ?? "",
            code,
            device: { platform: Platform.OS === "ios" ? "IOS" : "ANDROID", device_name: Device.modelName ?? null, push_token: null },
          },
        }),
      );
      signIn({
        accessToken: body.access_token,
        refreshToken: body.refresh_token,
        deviceId: body.device_id,
        customerId: body.customer.id,
        firstName: body.customer.first_name,
      });
      router.replace("/(app)");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setError(null);
    try {
      unwrap(await api.POST("/api/v1/auth/customer/otp/request", { body: { plate: plate ?? "", phone: phone ?? "" } }));
    } catch (err) {
      setError(err);
    }
  }

  // Développement uniquement (SPECS §10.4). La route /_dev/otp n'appartient pas au contrat
  // OpenAPI figé (SPECS §7.7) : appel brut, hors client typé.
  async function fetchDevCode() {
    try {
      const response = await fetch(
        `${API_URL}/api/v1/_dev/otp?phone=${encodeURIComponent(phone ?? "")}`,
      );
      if (!response.ok) return;
      const body = (await response.json()) as { code?: string };
      if (typeof body.code === "string") setCode(body.code);
    } catch {
      // Silencieux : bouton de confort, l'utilisateur peut saisir le code manuellement.
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      <Text style={styles.title}>{t("auth.codeTitle")}</Text>
      <Text style={styles.hint}>{t("auth.sentIfMatch")}</Text>
      <Input label={t("auth.codeHint")} value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={8} autoFocus textContentType="oneTimeCode" />
      <ErrorText error={error} />
      <Button label={t("auth.verify")} onPress={verify} disabled={busy || code.length < 4} />
      <Button label={t("auth.resend")} onPress={resend} variant="secondary" />
      {DEV_OTP_ENABLED ? <Button label={t("auth.devFetch")} onPress={fetchDevCode} variant="secondary" /> : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flexGrow: 1, justifyContent: "center", padding: 24, gap: 16, backgroundColor: "#f8fafc" },
  title: { fontSize: 22, fontWeight: "700", color: "#0f172a" },
  hint: { color: "#475569" },
});
