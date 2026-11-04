import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Schemas } from "@sas-connect/api-client";

import { api, unwrap } from "./client";

export type OrderSummary = Schemas["RepairOrderSummary"];
export type OrderDetail = Schemas["RepairOrderDetail"];
export type OrderStatus = Schemas["OrderStatus"];
export type PaymentStatus = Schemas["PaymentStatus"];
export type CustomerView = Schemas["CustomerView"];
export type VehicleView = Schemas["VehicleView"];

export interface OrderFilters {
  scope?: "open" | "closed" | "all";
  status?: OrderStatus[];
  late?: boolean;
  search?: string;
  sort?: "status" | "entry_date" | "release_max" | "updated_at";
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export const keys = {
  orders: (filters: OrderFilters) => ["orders", filters] as const,
  order: (id: string) => ["order", id] as const,
  customers: (search: string) => ["customers", search] as const,
  customer: (id: string) => ["customer", id] as const,
  vehicle: (id: string) => ["vehicle", id] as const,
  overview: ["overview"] as const,
  users: (status?: string) => ["users", status ?? "all"] as const,
  notifications: (page: number) => ["notifications", page] as const,
  appConfig: ["app-config"] as const,
};

/** Modules actifs (SPECS §4.4 bis). Sert uniquement à masquer l'interface : le refus
 * d'écriture reste serveur. */
export function useAppConfig() {
  return useQuery({
    queryKey: keys.appConfig,
    queryFn: async () => unwrap(await api.GET("/api/v1/app-config")),
    staleTime: 5 * 60_000,
  });
}

/** `true` tant que la configuration n'est pas chargée n'aurait aucun sens : on masque par
 * défaut et on affiche dès la réponse. */
export function usePaymentModule(): boolean {
  return useAppConfig().data?.payment_module_enabled ?? false;
}

export function useUpdateSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { payment_module_enabled: boolean }) =>
      unwrap(await api.PUT("/api/v1/admin/settings", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.appConfig }),
  });
}

export function useOrders(filters: OrderFilters) {
  return useQuery({
    queryKey: keys.orders(filters),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/repair-orders", { params: { query: { page_size: 200, ...filters } } })),
    refetchInterval: 60_000,
  });
}

export function useOrder(id: string, enabled = true) {
  return useQuery({
    queryKey: keys.order(id),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/repair-orders/{order_id}", { params: { path: { order_id: id } } })),
    enabled: enabled && Boolean(id),
  });
}

export function useCustomers(search: string) {
  return useQuery({
    queryKey: keys.customers(search),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/customers", { params: { query: { search: search || undefined, page_size: 100 } } })),
  });
}

export function useCustomer(id: string) {
  return useQuery({
    queryKey: keys.customer(id),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/customers/{customer_id}", { params: { path: { customer_id: id } } })),
  });
}

export function useVehicle(id: string) {
  return useQuery({
    queryKey: keys.vehicle(id),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/vehicles/{vehicle_id}", { params: { path: { vehicle_id: id } } })),
  });
}

export function useOverview(enabled: boolean) {
  return useQuery({
    queryKey: keys.overview,
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/overview")),
    enabled,
    refetchInterval: 60_000,
  });
}

export function useUsers(status?: Schemas["UserStatus"]) {
  return useQuery({
    queryKey: keys.users(status),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/admin/users", { params: { query: { status: status ? [status] : undefined, page_size: 200 } } })),
  });
}

export function useNotifications(page: number) {
  return useQuery({
    queryKey: keys.notifications(page),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/admin/notifications", { params: { query: { page, page_size: 50 } } })),
  });
}

/** Invalide tout ce qui dépend d'un dossier après une action. */
export function useInvalidateOrder() {
  const queryClient = useQueryClient();
  return async (orderId?: string) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["orders"] }),
      queryClient.invalidateQueries({ queryKey: ["overview"] }),
      queryClient.invalidateQueries({ queryKey: ["vehicle"] }),
      queryClient.invalidateQueries({ queryKey: ["customer"] }),
      orderId ? queryClient.invalidateQueries({ queryKey: keys.order(orderId) }) : Promise.resolve(),
    ]);
  };
}

type OrderPath = { params: { path: { order_id: string } } };

export function useOrderActions() {
  const invalidate = useInvalidateOrder();
  const run = <TBody,>(
    call: (id: string, body: TBody) => Promise<{ data?: OrderDetail; error?: unknown; response: Response }>,
  ) =>
    useMutation({
      mutationFn: async ({ id, body }: { id: string; body: TBody }) => unwrap(await call(id, body)),
      onSettled: (_data, _error, variables) => invalidate(variables.id),
    });
  const path = (id: string): OrderPath => ({ params: { path: { order_id: id } } });

  return {
    advance: run((id, body: { expected_status: OrderStatus }) =>
      api.POST("/api/v1/repair-orders/{order_id}/advance", { ...path(id), body }),
    ),
    releaseWindow: run((id, body: { release_min: string; release_max: string }) =>
      api.PUT("/api/v1/repair-orders/{order_id}/release-window", { ...path(id), body }),
    ),
    payment: run((id, body: { payment_status: PaymentStatus; comment?: string | null }) =>
      api.PUT("/api/v1/repair-orders/{order_id}/payment-status", { ...path(id), body }),
    ),
    close: run((id, body: { comment?: string | null }) =>
      api.POST("/api/v1/repair-orders/{order_id}/close", { ...path(id), body }),
    ),
    correct: run((id, body: { to_status: OrderStatus; comment: string }) =>
      api.POST("/api/v1/admin/repair-orders/{order_id}/correct-status", { ...path(id), body }),
    ),
    cancel: run((id, body: { comment: string }) =>
      api.POST("/api/v1/admin/repair-orders/{order_id}/cancel", { ...path(id), body }),
    ),
    applicability: useMutation({
      mutationFn: async ({
        id,
        step,
        body,
      }: {
        id: string;
        step: OrderStatus;
        body: { applicable: boolean; comment?: string | null };
      }) =>
        unwrap(
          await api.PUT("/api/v1/repair-orders/{order_id}/steps/{step}/applicability", {
            params: { path: { order_id: id, step } },
            body,
          }),
        ),
      onSettled: (_d, _e, v) => invalidate(v.id),
    }),
  };
}
