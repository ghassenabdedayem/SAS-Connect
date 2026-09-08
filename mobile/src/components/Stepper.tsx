import { StyleSheet, Text, View } from "react-native";
import { useTranslation } from "react-i18next";

import type { Schemas } from "@sas-connect/api-client";

import { formatDateTime } from "../lib/dates";

type StepView = Schemas["StepView"];

const colors: Record<StepView["state"], { bg: string; fg: string; border: string }> = {
  DONE: { bg: "#15803d", fg: "#fff", border: "#15803d" },
  CURRENT: { bg: "#1d4ed8", fg: "#fff", border: "#93c5fd" },
  UPCOMING: { bg: "#fff", fg: "#64748b", border: "#cbd5e1" },
  NOT_APPLICABLE: { bg: "#f1f5f9", fg: "#94a3b8", border: "#cbd5e1" },
};

export function Stepper({ steps }: { steps: StepView[] }) {
  const { t } = useTranslation();
  return (
    <View style={styles.list} accessibilityRole="list">
      {steps.map((step, index) => {
        const color = colors[step.state];
        return (
          <View key={step.step} style={styles.row}>
            <View style={styles.rail}>
              <View style={[styles.dot, { backgroundColor: color.bg, borderColor: color.border }]}>
                <Text style={[styles.dotText, { color: color.fg }]}>{step.position}</Text>
              </View>
              {index < steps.length - 1 ? <View style={styles.line} /> : null}
            </View>
            <View style={styles.body}>
              <Text style={[styles.title, step.state === "NOT_APPLICABLE" && styles.strike]}>{t(`status.${step.step}`)}</Text>
              <Text style={styles.subtitle}>
                {t(`stepState.${step.state}`)}
                {step.reached_at ? ` · ${formatDateTime(step.reached_at)}` : ""}
              </Text>
            </View>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 0 },
  row: { flexDirection: "row", minHeight: 56 },
  rail: { width: 40, alignItems: "center" },
  dot: { width: 32, height: 32, borderRadius: 16, borderWidth: 3, alignItems: "center", justifyContent: "center" },
  dotText: { fontWeight: "700" },
  line: { flex: 1, width: 2, backgroundColor: "#cbd5e1", marginVertical: 2 },
  body: { flex: 1, paddingLeft: 8, paddingBottom: 12 },
  title: { fontSize: 16, fontWeight: "600", color: "#0f172a" },
  strike: { textDecorationLine: "line-through", color: "#94a3b8" },
  subtitle: { fontSize: 12, color: "#64748b" },
});
