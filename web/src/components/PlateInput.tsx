import { useState } from "react";
import { useTranslation } from "react-i18next";

import { composePlate } from "../lib/format";
import { Field } from "./ui";

/**
 * Saisie d'immatriculation (SPECS §9.1) : champ structuré « [gauche] تونس [droite] » pour la série
 * normale, champ libre pour les autres séries. Aucune validation stricte côté client : le serveur
 * normalise et ne refuse qu'une saisie sans chiffre.
 */
export function PlateInput({ value, onChange }: { value: string; onChange: (plate: string) => void }) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<"structured" | "free">(value && !value.includes("تونس") ? "free" : "structured");
  const [left, setLeft] = useState(value.includes("تونس") ? value.split("تونس")[0].trim() : "");
  const [right, setRight] = useState(value.includes("تونس") ? value.split("تونس")[1]?.trim() ?? "" : "");

  return (
    <div className="space-y-2">
      <div className="flex gap-2 text-sm">
        <button
          type="button"
          className={`btn min-h-9 px-3 text-sm ${mode === "structured" ? "bg-blue-100 text-blue-900" : "bg-slate-100"}`}
          onClick={() => setMode("structured")}
        >
          {t("vehicle.plateStructured")}
        </button>
        <button
          type="button"
          className={`btn min-h-9 px-3 text-sm ${mode === "free" ? "bg-blue-100 text-blue-900" : "bg-slate-100"}`}
          onClick={() => setMode("free")}
        >
          {t("vehicle.plateFree")}
        </button>
      </div>
      {mode === "structured" ? (
        <div className="flex items-end gap-2">
          <Field label={t("vehicle.plateLeft")}>
            <input
              className="input"
              inputMode="numeric"
              placeholder="123"
              value={left}
              onChange={(e) => {
                setLeft(e.target.value);
                onChange(composePlate(e.target.value, right));
              }}
            />
          </Field>
          <span className="pb-3 text-lg font-semibold" dir="rtl">
            {t("vehicle.plateToken")}
          </span>
          <Field label={t("vehicle.plateRight")}>
            <input
              className="input"
              inputMode="numeric"
              placeholder="4567"
              value={right}
              onChange={(e) => {
                setRight(e.target.value);
                onChange(composePlate(left, e.target.value));
              }}
            />
          </Field>
        </div>
      ) : (
        <Field label={t("vehicle.plate")}>
          <input className="input" placeholder="RS 1234" value={value} onChange={(e) => onChange(e.target.value)} />
        </Field>
      )}
    </div>
  );
}
