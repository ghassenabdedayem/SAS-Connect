import { useQuery } from "@tanstack/react-query";
import { Link, router } from "expo-router";
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, View } from "react-native";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../src/api/client";
import { Card, ErrorText, Loading } from "../../src/components/ui";
import { formatDate } from "../../src/lib/dates";

export default function VehiclesScreen() {
  const { t } = useTranslation();
  const vehicles = useQuery({
    queryKey: ["me", "vehicles"],
    queryFn: async () => unwrap(await api.GET("/api/v1/me/vehicles")),
  });

  if (vehicles.isPending) return <Loading />;
  return (
    <View style={styles.screen}>
      <View style={styles.header}>
        <Text style={styles.title}>{t("vehicles.title")}</Text>
        <Link href="/(app)/settings" style={styles.link}>
          {t("settings.title")}
        </Link>
      </View>
      <ErrorText error={vehicles.error} />
      <FlatList
        data={vehicles.data ?? []}
        keyExtractor={(v) => v.id}
        contentContainerStyle={styles.list}
        refreshControl={<RefreshControl refreshing={vehicles.isRefetching} onRefresh={() => vehicles.refetch()} />}
        ListEmptyComponent={<Text style={styles.empty}>{t("vehicles.empty")}</Text>}
        renderItem={({ item }) => (
          <Pressable
            accessibilityRole="button"
            onPress={() =>
              item.active_order
                ? router.push({ pathname: "/(app)/orders/[id]", params: { id: item.active_order.id } })
                : router.push({ pathname: "/(app)/vehicles/[id]", params: { id: item.id } })
            }
          >
            <Card>
              <Text style={styles.plate}>{item.plate}</Text>
              <Text style={styles.model}>
                {item.make} {item.model} {item.color ? `· ${item.color}` : ""}
              </Text>
              {item.active_order ? (
                <View style={styles.badgeRow}>
                  <Text style={styles.badge}>{t(`status.${item.active_order.current_status}`)}</Text>
                  <Text style={styles.meta}>{t("order.entry", { date: formatDate(item.active_order.entry_date) })}</Text>
                </View>
              ) : (
                <Text style={styles.meta}>{t("vehicles.noOrder")}</Text>
              )}
            </Card>
          </Pressable>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#f8fafc" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: 16 },
  title: { fontSize: 22, fontWeight: "700", color: "#0f172a" },
  link: { color: "#1d4ed8", fontWeight: "600" },
  list: { padding: 16, gap: 12 },
  empty: { textAlign: "center", color: "#64748b", marginTop: 32 },
  plate: { fontSize: 20, fontWeight: "700", color: "#1e40af" },
  model: { color: "#334155" },
  badgeRow: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
  badge: { backgroundColor: "#dbeafe", color: "#1e3a8a", paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999, fontWeight: "600" },
  meta: { color: "#64748b", fontSize: 12 },
});
