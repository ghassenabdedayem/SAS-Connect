import { ActivityIndicator, Pressable, StyleSheet, Text, type TextInputProps, TextInput, View } from "react-native";
import { useTranslation } from "react-i18next";

import { RequestError } from "../api/client";

export function Button({ label, onPress, disabled, variant = "primary" }: { label: string; onPress: () => void; disabled?: boolean; variant?: "primary" | "secondary" }) {
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [styles.button, variant === "secondary" && styles.buttonSecondary, (pressed || disabled) && styles.pressed]}
    >
      <Text style={[styles.buttonText, variant === "secondary" && styles.buttonTextSecondary]}>{label}</Text>
    </Pressable>
  );
}

export function Input(props: TextInputProps & { label: string }) {
  const { label, ...rest } = props;
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput {...rest} style={styles.input} placeholderTextColor="#94a3b8" />
    </View>
  );
}

export function ErrorText({ error }: { error: unknown }) {
  const { t } = useTranslation();
  if (!error) return null;
  const code = error instanceof RequestError ? error.code : "UNKNOWN";
  return (
    <Text style={styles.error} accessibilityRole="alert">
      {t(`errors.${code}`, { defaultValue: t("app.unknownError") })}
    </Text>
  );
}

export function Loading() {
  return (
    <View style={styles.center}>
      <ActivityIndicator />
    </View>
  );
}

export function Card({ children }: { children: React.ReactNode }) {
  return <View style={styles.card}>{children}</View>;
}

const styles = StyleSheet.create({
  button: { minHeight: 48, borderRadius: 12, backgroundColor: "#1d4ed8", alignItems: "center", justifyContent: "center", paddingHorizontal: 16 },
  buttonSecondary: { backgroundColor: "#fff", borderWidth: 1, borderColor: "#cbd5e1" },
  pressed: { opacity: 0.6 },
  buttonText: { color: "#fff", fontWeight: "600", fontSize: 16 },
  buttonTextSecondary: { color: "#0f172a" },
  field: { gap: 4 },
  label: { fontSize: 14, fontWeight: "500", color: "#334155" },
  input: { minHeight: 48, borderWidth: 1, borderColor: "#cbd5e1", borderRadius: 12, paddingHorizontal: 12, fontSize: 18, backgroundColor: "#fff" },
  error: { color: "#b91c1c", backgroundColor: "#fef2f2", padding: 10, borderRadius: 8 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", padding: 24 },
  card: { backgroundColor: "#fff", borderRadius: 16, padding: 16, gap: 8, borderWidth: 1, borderColor: "#e2e8f0" },
});
