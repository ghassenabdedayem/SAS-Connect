import { router } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text } from "react-native";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../src/api/client";
import { Button, ErrorText, Input } from "../../src/components/ui";

export default function LoginScreen() {
  const { t } = useTranslation();
  const [plate, setPlate] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      unwrap(await api.POST("/api/v1/auth/customer/otp/request", { body: { plate, phone } }));
      router.push({ pathname: "/(auth)/otp", params: { plate, phone } });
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
        <ErrorText error={error} />
        <Button label={t("auth.sendCode")} onPress={send} disabled={busy || !plate || !phone} />
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: "#f8fafc" },
  container: { flexGrow: 1, justifyContent: "center", padding: 24, gap: 16 },
  brand: { fontSize: 28, fontWeight: "800", color: "#1e40af", textAlign: "center" },
  title: { fontSize: 18, color: "#334155", textAlign: "center", marginBottom: 8 },
});
