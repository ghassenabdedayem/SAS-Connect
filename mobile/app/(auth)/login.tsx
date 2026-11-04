import * as Device from "expo-device";
import { router } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text } from "react-native";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../src/api/client";
import { Button, ErrorText, Input } from "../../src/components/ui";
import { useAuth } from "../../src/store/auth";

// Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP de
// SPECS §7.3/§8.2 (aucune passerelle SMS retenue pour le démarrage), décision du propriétaire
// du projet. Identité inchangée (plaque + téléphone) ; le mot de passe est attribué par l'agent
// à la création du client (ou après réinitialisation) et communiqué au client hors application.
export default function LoginScreen() {
  const { t } = useTranslation();
  const [plate, setPlate] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const signIn = useAuth((s) => s.signIn);

  async function signInSubmit() {
    setBusy(true);
    setError(null);
    try {
      const body = unwrap(
        await api.POST("/api/v1/auth/customer/login", {
          body: {
            plate,
            phone,
            password,
            device: {
              platform: Platform.OS === "ios" ? "IOS" : "ANDROID",
              device_name: Device.modelName ?? null,
              push_token: null,
            },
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

  return (
    <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        <Text style={styles.brand}>{t("app.name")}</Text>
        <Text style={styles.title}>{t("auth.title")}</Text>
        <Input label={t("auth.plate")} placeholder={t("auth.platePlaceholder")} value={plate} onChangeText={setPlate} autoCapitalize="characters" />
        <Input label={t("auth.phone")} placeholder={t("auth.phonePlaceholder")} value={phone} onChangeText={setPhone} keyboardType="phone-pad" />
        <Input label={t("auth.password")} value={password} onChangeText={setPassword} secureTextEntry textContentType="password" />
        <Text style={styles.hint}>{t("auth.passwordHint")}</Text>
        <ErrorText error={error} />
        <Button label={t("auth.signIn")} onPress={signInSubmit} disabled={busy || !plate || !phone || !password} />
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: "#f8fafc" },
  container: { flexGrow: 1, justifyContent: "center", padding: 24, gap: 16 },
  brand: { fontSize: 28, fontWeight: "800", color: "#1e40af", textAlign: "center" },
  title: { fontSize: 18, color: "#334155", textAlign: "center", marginBottom: 8 },
  hint: { fontSize: 13, color: "#64748b" },
});
