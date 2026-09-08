import { useQuery } from "@tanstack/react-query";
import { Stack, router, useLocalSearchParams } from "expo-router";
import { Pressable, ScrollView, StyleSheet, Text } from "react-native";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../../src/api/client";
import { Card, ErrorText, Loading } from "../../../src/components/ui";
import { formatDate } from "../../../src/lib/dates";

export default function VehicleScreen() {
  const { t } = useTranslation();
  const { id } = useLocalSearchParams<{ id: string }>();
  const vehicle = useQuery({
    queryKey: ["me", "vehicle", id],
    queryFn: async () => unwrap(await api.GET("/api/v1/me/vehicles/{vehicle_id}", { params: { path: { vehicle_id: id ?? "" } } })),
    enabled: Boolean(id),
  });
  if (vehicle.isPending) return <Loading />;
  const data = vehicle.data;
  if (!data) return <ErrorText error={vehicle.error} />;

  return (
    <>
      <Stack.Screen options={{ title: data.plate }} />
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.model}>
          {data.make} {data.model} {data.year ? `· ${data.year}` : ""}
        </Text>
        <Text style={styles.section}>{t("vehicles.history")}</Text>
        {data.orders.map((o) => (
          <Pressable key={o.id} onPress={() => router.push({ pathname: "/(app)/orders/[id]", params: { id: o.id } })} accessibilityRole="button">
            <Card>
              <Text style={styles.reference}>{t("order.title", { reference: o.reference })}</Text>
              <Text style={styles.meta}>
                {formatDate(o.entry_date)} · {t(`status.${o.current_status}`)}
                {o.closure_reason ? ` · ${t(`transition.${o.closure_reason === "RESTITUE" ? "CLOTURE" : "ANNULATION"}`)}` : ""}
              </Text>
            </Card>
          </Pressable>
        ))}
      </ScrollView>
    </>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 12, backgroundColor: "#f8fafc" },
  model: { color: "#334155", fontSize: 16 },
  section: { fontSize: 14, fontWeight: "600", color: "#64748b", textTransform: "uppercase", marginTop: 8 },
  reference: { fontWeight: "700", color: "#1e40af" },
  meta: { color: "#64748b", fontSize: 12 },
});
