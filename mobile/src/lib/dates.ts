// Affichage Africa/Tunis (SPECS §10.5). Hermes fournit Intl depuis RN 0.70.
export const DISPLAY_TIMEZONE = "Africa/Tunis";

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const [y, m, d] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("fr-TN", { timeZone: DISPLAY_TIMEZONE, day: "numeric", month: "long" }).format(
    new Date(Date.UTC(y, m - 1, d, 12)),
  );
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat("fr-TN", {
    timeZone: DISPLAY_TIMEZONE,
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}
