/** `+21620123456` → `+216 20 123 456` ; autres indicatifs : groupes de 3 après l'indicatif. */
export function formatPhone(value: string | null | undefined): string {
  if (!value) return "—";
  if (value.startsWith("+216") && value.length === 12) {
    const local = value.slice(4);
    return `+216 ${local.slice(0, 2)} ${local.slice(2, 5)} ${local.slice(5)}`;
  }
  return value.replace(/(\d{3})(?=\d)/g, "$1 ");
}

/**
 * Saisie structurée de la série normale : « [gauche] تونس [droite] » (SPECS §9.1, Q-08).
 * La convention d'ordre des groupes reste à confirmer par le garage ; ici gauche = série.
 */
export function composePlate(left: string, right: string): string {
  return `${left.trim()} تونس ${right.trim()}`.trim();
}

export function vehicleLabel(v: { make: string; model: string; color?: string | null }): string {
  return [v.make, v.model, v.color ? `(${v.color})` : ""].filter(Boolean).join(" ");
}
