import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { type OrderStatus, type OrderSummary, useOrder, useOrderActions } from "../../api/hooks";
import { ConfirmSheet, ErrorBanner } from "../../components/ui";

/**
 * Deuxième (et dernière) interaction de l'action « Avancer ».
 *
 * Depuis `DIAGNOSTIC`, la feuille rappelle les trois étapes conditionnelles et leur état, modifiables
 * sur place avant de confirmer (SPECS §6.6, [D-41]) : c'est le moment où l'atelier sait ce qui
 * s'applique. Les écarts sont envoyés en autant d'appels `PUT .../applicability`, puis l'avancement
 * part ; aucun commentaire n'est demandé [D-40].
 */
export function AdvanceSheet({ order, onClose }: { order: OrderSummary | null; onClose: () => void }) {
  const { t } = useTranslation();
  const { advance, applicability } = useOrderActions();
  const review = order?.current_status === "DIAGNOSTIC";
  const detail = useOrder(order?.id ?? "", Boolean(order) && review);
  const [wanted, setWanted] = useState<Partial<Record<OrderStatus, boolean>>>({});
  const [error, setError] = useState<unknown>(null);

  // Une nouvelle feuille repart de l'état serveur : aucune coche ne survit au dossier précédent.
  useEffect(() => {
    setWanted({});
    setError(null);
  }, [order?.id]);

  if (!order) return null;

  const conditional = review ? (detail.data?.steps.filter((s) => s.is_conditional) ?? []) : [];
  const loading = review && detail.isPending;
  const busy = advance.isPending || applicability.isPending || loading;

  async function confirm() {
    if (!order) return;
    setError(null);
    try {
      for (const step of conditional) {
        const value = wanted[step.step];
        if (value !== undefined && value !== step.applicable) {
          await applicability.mutateAsync({ id: order.id, step: step.step, body: { applicable: value } });
        }
      }
      await advance.mutateAsync({ id: order.id, body: { expected_status: order.current_status } });
      onClose();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <ConfirmSheet
      open
      title={t("orders.advanceTitle")}
      body={t("orders.advanceBody", {
        reference: order.reference,
        vehicle: order.vehicle.plate,
        from: t(`status.${order.current_status}`),
        to: order.next_step ? t(`status.${order.next_step}`) : "",
      })}
      confirmLabel={t("orders.advance")}
      busy={busy}
      onConfirm={() => void confirm()}
      onClose={onClose}
    >
      {review ? (
        <fieldset className="rounded-lg border border-slate-200 p-3">
          <legend className="px-1 text-sm font-medium text-slate-700">{t("orders.applicabilityReview")}</legend>
          <p className="mb-2 text-xs text-slate-500">{t("orders.applicabilityReviewHint")}</p>
          {loading ? (
            <p className="text-sm text-slate-500">{t("app.loading")}</p>
          ) : (
            <div className="grid gap-1">
              {conditional.map((step) => (
                <label key={step.step} className="flex min-h-11 items-center gap-2">
                  <input
                    type="checkbox"
                    checked={wanted[step.step] ?? step.applicable}
                    disabled={busy}
                    onChange={(e) => setWanted((prev) => ({ ...prev, [step.step]: e.target.checked }))}
                  />
                  {t(`status.${step.step}`)}
                </label>
              ))}
            </div>
          )}
        </fieldset>
      ) : null}
      <ErrorBanner error={error} />
    </ConfirmSheet>
  );
}
