import { useQuery } from "@tanstack/react-query";
import { Stack, useLocalSearchParams } from "expo-router";
import { RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../../src/api/client";
import { usePaymentModule } from "../../../src/api/config";
import { Stepper } from "../../../src/components/Stepper";
import { Card, ErrorText, Loading } from "../../../src/components/ui";
import { formatDate, formatDateTime } from "../../../src/lib/dates";

export default function OrderScreen() {
  const { t } = useTranslation();
  const { id } = useLocalSearchParams<{ id: string }>();
  const paymentEnabled = usePaymentModule();
  const order = useQuery({
    queryKey: ["me", "order", id],
    queryFn: async () => unwrap(await api.GET("/api/v1/me/repair-orders/{order_id}", { params: { path: { order_id: id ?? "" } } })),
    enabled: Boolean(id),
  });

  if (order.isPending) return <Loading />;
  const data = order.data;
  if (!data) return <ErrorText error={order.error} />;

  const release =
    !data.release_min || !data.release_max
      ? t("order.noRelease")
      : data.release_min === data.release_max
        ? t("order.releaseSingle", { date: formatDate(data.release_min) })
        : t("order.releaseRange", { min: formatDate(data.release_min), max: formatDate(data.release_max) });

  return (
    <>
      <Stack.Screen options={{ title: data.vehicle.plate }} />
      <ScrollView contentContainerStyle={styles.container} refreshControl={<RefreshControl refreshing={order.isRefetching} onRefresh={() => order.refetch()} />}>
        <Text style={styles.reference}>{t("order.title", { reference: data.reference })}</Text>
        <Text style={styles.model}>
          {data.vehicle.make} {data.vehicle.model} · {t("order.entry", { date: formatDate(data.entry_date) })}
        </Text>

        {data.closure_reason === "ANNULE" ? <Text style={styles.warning}>{t("order.cancelled")}</Text> : null}
        {data.closure_reason === "RESTITUE" ? <Text style={styles.success}>{t("order.closed", { date: formatDateTime(data.closed_at) })}</Text> : null}
        {data.current_status === "PRETE" && !data.closed_at ? <Text style={styles.success}>{t("order.ready")}</Text> : null}

        <Card>
          <Text style={styles.cardTitle}>{t("order.release")}</Text>
          <Text style={styles.release}>{release}</Text>
          <Text style={styles.note}>{t("order.estimateNote")}</Text>
        </Card>

        {paymentEnabled ? (
          <Card>
            <Text style={styles.cardTitle}>{t("payment.label")}</Text>
            <Text style={styles.release}>{t(`payment.${data.payment_status}`)}</Text>
          </Card>
        ) : null}

        <Card>
          <Text style={styles.cardTitle}>{t("order.progress")}</Text>
          <Stepper steps={data.steps} />
        </Card>

        <Card>
          <Text style={styles.cardTitle}>{t("order.history")}</Text>
          {[...data.status_history].reverse().map((h, i) => (
            <View key={i} style={styles.historyRow}>
              <Text style={styles.historyText}>
                {t(`transition.${h.transition_type}`)} · {t(`status.${h.to_status}`)}
              </Text>
              <Text style={styles.note}>{formatDateTime(h.occurred_at)}</Text>
            </View>
          ))}
          {[...data.release_window_history].reverse().map((r, i) => (
            <View key={`r${i}`} style={styles.historyRow}>
              <Text style={styles.historyText}>
                {t("order.release")} : {formatDate(r.min_after)} – {formatDate(r.max_after)}
              </Text>
              <Text style={styles.note}>{formatDateTime(r.occurred_at)}</Text>
            </View>
          ))}
        </Card>
      </ScrollView>
    </>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 12, backgroundColor: "#f8fafc" },
  reference: { fontSize: 18, fontWeight: "700", color: "#0f172a" },
  model: { color: "#475569" },
  cardTitle: { fontSize: 14, fontWeight: "600", color: "#64748b", textTransform: "uppercase" },
  release: { fontSize: 18, fontWeight: "600", color: "#0f172a" },
  note: { fontSize: 12, color: "#64748b" },
  warning: { backgroundColor: "#fef3c7", color: "#92400e", padding: 12, borderRadius: 12 },
  success: { backgroundColor: "#dcfce7", color: "#166534", padding: 12, borderRadius: 12, fontWeight: "600" },
  historyRow: { paddingVertical: 6, borderTopWidth: 1, borderTopColor: "#f1f5f9" },
  historyText: { color: "#0f172a" },
});
