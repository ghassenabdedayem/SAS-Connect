// Stockage UTC, affichage Africa/Tunis (SPECS §4.1, §10.5) — sans bibliothèque.
export const DISPLAY_TIMEZONE = "Africa/Tunis";

const dateFormatter = new Intl.DateTimeFormat("fr-TN", {
  timeZone: DISPLAY_TIMEZONE,
  day: "numeric",
  month: "short",
  year: "numeric",
});
const dateTimeFormatter = new Intl.DateTimeFormat("fr-TN", {
  timeZone: DISPLAY_TIMEZONE,
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});
const shortDateFormatter = new Intl.DateTimeFormat("fr-TN", {
  timeZone: DISPLAY_TIMEZONE,
  day: "numeric",
  month: "short",
});

/** `YYYY-MM-DD` (date métier, sans heure) → « 12 sept. 2026 ». */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const [y, m, d] = value.split("-").map(Number);
  return dateFormatter.format(new Date(Date.UTC(y, m - 1, d, 12)));
}

export function formatShortDate(value: string | null | undefined): string {
  if (!value) return "—";
  const [y, m, d] = value.split("-").map(Number);
  return shortDateFormatter.format(new Date(Date.UTC(y, m - 1, d, 12)));
}

/** ISO 8601 UTC → « 12 sept. 14:05 » en heure de Tunis. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return dateTimeFormatter.format(new Date(value));
}

/** Date du jour en Africa/Tunis, au format `YYYY-MM-DD`. */
export function todayLocal(): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: DISPLAY_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}
