import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { RequestError } from "../api/client";

/**
 * Champs refusés par le serveur (SPECS §7.1 : `details.errors[].field`). Les chemins Pydantic
 * portent le nom du modèle de l'union (`vehicle.VehicleIn.plate`) : on ne garde que le dernier
 * segment en minuscules. Les erreurs de la branche `ExistingRef` d'une union sont du bruit :
 * elles décrivent la branche que le formulaire n'a pas utilisée.
 */
function invalidFields(error: unknown): string[] {
  if (!(error instanceof RequestError)) return [];
  const raw = (error.error?.details as { errors?: unknown } | undefined)?.errors;
  if (!Array.isArray(raw)) return [];
  const paths = raw
    .map((item) => (item as { field?: unknown } | null)?.field)
    .filter((field): field is string => typeof field === "string" && field.length > 0)
    .filter((field) => !field.includes("ExistingRef"))
    .map((field) => field.split(".").filter((part) => !/^[A-Z]/.test(part)).pop() ?? field);
  return [...new Set(paths)];
}

export function ErrorBanner({ error }: { error: unknown }) {
  const { t } = useTranslation();
  if (!error) return null;
  const code = error instanceof RequestError ? error.code : "UNKNOWN";
  const message = t(`errors.${code}`, { defaultValue: t("app.unknownError") });
  const fields = invalidFields(error);
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
      <p>{message}</p>
      {fields.length > 0 ? (
        <p className="mt-1">
          {t("app.invalidFields", {
            fields: fields.map((field) => t(`fields.${field}`, { defaultValue: field })).join(", "),
          })}
        </p>
      ) : null}
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {hint ? <span className="mt-1 block text-xs text-slate-500">{hint}</span> : null}
    </label>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return <span className="badge bg-blue-100 text-blue-900">{t(`status.${status}`)}</span>;
}

export function PaymentBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  const tone =
    status === "REGLE" ? "bg-green-100 text-green-900" : status === "ACOMPTE_VERSE" ? "bg-amber-100 text-amber-900" : "bg-slate-200 text-slate-800";
  return <span className={`badge ${tone}`}>{t(`payment.${status}`)}</span>;
}

/**
 * Feuille de confirmation en bas d'écran : deuxième (et dernière) interaction de l'action
 * « Avancer » depuis la liste (SPECS §4.1 du prompt A).
 */
export function ConfirmSheet({
  open,
  title,
  body,
  confirmLabel,
  danger,
  busy,
  onConfirm,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  body?: string;
  confirmLabel?: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/40 sm:items-center" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="w-full max-w-lg rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="text-lg font-semibold">{title}</h2>
        {body ? <p className="mt-2 text-slate-700">{body}</p> : null}
        {children ? <div className="mt-3 space-y-3">{children}</div> : null}
        <div className="mt-5 grid grid-cols-2 gap-3">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
            {t("app.cancel")}
          </button>
          <button type="button" className={danger ? "btn-danger" : "btn-primary"} onClick={onConfirm} disabled={busy}>
            {confirmLabel ?? t("app.confirm")}
          </button>
        </div>
      </div>
    </div>
  );
}

export function Spinner() {
  const { t } = useTranslation();
  return <p className="p-6 text-center text-slate-500">{t("app.loading")}</p>;
}
