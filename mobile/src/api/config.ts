import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./client";

/** Modules actifs (SPECS §4.4 bis) : sert uniquement à masquer l'affichage. Route publique,
 * interrogeable avant même l'authentification. */
export function useAppConfig() {
  return useQuery({
    queryKey: ["app-config"],
    queryFn: async () => unwrap(await api.GET("/api/v1/app-config")),
    staleTime: 5 * 60_000,
  });
}

export function usePaymentModule(): boolean {
  return useAppConfig().data?.payment_module_enabled ?? false;
}
