import { useMemo, useState } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { RequestError } from "../../api/client";
import {
  type OrderFilters,
  type OrderStatus,
  type OrderSummary,
  useOrderActions,
  useOrders,
  usePaymentModule,
} from "../../api/hooks";
import { ConfirmSheet, ErrorBanner, PaymentBadge, Spinner, StatusBadge } from "../../components/ui";
import { formatDate, formatShortDate } from "../../lib/dates";
import { formatPhone, vehicleLabel } from "../../lib/format";

const STATUSES: OrderStatus[] = [
  "DIAGNOSTIC",
  "DEVIS",
  "COMMANDE_PIECES",
  "TOLERIE",
  "PEINTURE",
  "MECANIQUE_ELECTRIQUE",
  "CONTROLE_QUALITE",
  "LAVAGE",
  "PRETE",
];

export function releaseText(t: (k: string, o?: Record<string, unknown>) => string, order: OrderSummary): string {
  if (!order.release_min || !order.release_max) return t("orders.noRelease");
  if (order.release_min === order.release_max) return t("orders.releaseSingle", { date: formatShortDate(order.release_min) });
  return t("orders.releaseRange", { min: formatShortDate(order.release_min), max: formatShortDate(order.release_max) });
}

export function OrdersListPage() {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const [scope, setScope] = useState<OrderFilters["scope"]>("open");
  const [late, setLate] = useState(false);
  const [status, setStatus] = useState<OrderStatus | "">("");
  const [grouped, setGrouped] = useState(true);
  const [pending, setPending] = useState<OrderSummary | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const paymentEnabled = usePaymentModule();

  const filters: OrderFilters = useMemo(
    () => ({ scope, late: late || undefined, search: search.trim() || undefined, status: status ? [status] : undefined }),
    [scope, late, search, status],
  );
  const orders = useOrders(filters);
  const { advance } = useOrderActions();

  const groups = useMemo(() => {
    const items = orders.data?.items ?? [];
    if (!grouped) return [{ status: null, items }];
    return STATUSES.map((s) => ({ status: s, items: items.filter((o) => o.current_status === s) })).filter((g) => g.items.length);
  }, [orders.data, grouped]);

  async function confirmAdvance() {
    if (!pending) return;
    setActionError(null);
    try {
      await advance.mutateAsync({ id: pending.id, body: { expected_status: pending.current_status } });
      setPending(null);
    } catch (err) {
      setActionError(err);
      if (err instanceof RequestError && err.code === "STALE_STATE") setPending(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-bold">{t("orders.title")}</h1>
        <span className="text-sm text-slate-500">{t("orders.count", { count: orders.data?.total ?? 0 })}</span>
      </div>

      <div className="sticky top-14 z-20 space-y-2 bg-slate-50 py-2">
        <input
          type="search"
          className="input"
          placeholder={t("orders.searchPlaceholder")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label={t("app.search")}
        />
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {(["open", "closed", "all"] as const).map((s) => (
            <button
              key={s}
              type="button"
              className={`btn min-h-9 px-3 text-sm ${scope === s ? "bg-blue-700 text-white" : "bg-white border border-slate-300"}`}
              onClick={() => setScope(s)}
            >
              {t(`orders.scope.${s}`)}
            </button>
          ))}
          <select className="input min-h-9 w-auto py-1" value={status} onChange={(e) => setStatus(e.target.value as OrderStatus | "")} aria-label={t("orders.steps")}>
            <option value="">{t("orders.steps")}</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`status.${s}`)}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={late} onChange={(e) => setLate(e.target.checked)} /> {t("orders.onlyLate")}
          </label>
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={grouped} onChange={(e) => setGrouped(e.target.checked)} /> {t("orders.groupByStatus")}
          </label>
        </div>
      </div>

      <ErrorBanner error={actionError ?? orders.error} />
      {orders.isPending ? <Spinner /> : null}
      {orders.data && orders.data.items.length === 0 ? <p className="text-slate-500">{t("orders.empty")}</p> : null}

      {groups.map((group) => (
        <section key={group.status ?? "all"} className="space-y-2">
          {group.status ? (
            <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500">
              {t(`status.${group.status}`)} <span className="badge bg-slate-200 text-slate-700">{group.items.length}</span>
            </h2>
          ) : null}
          <ul className="grid gap-2 md:grid-cols-2">
            {group.items.map((order) => (
              <li key={order.id} className={`card flex flex-col gap-2 ${order.is_late ? "border-red-300 bg-red-50" : ""}`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <Link to={`/orders/${order.id}`} className="block truncate text-lg font-semibold text-blue-800">
                      {order.vehicle.plate}
                    </Link>
                    <div className="truncate text-sm text-slate-700">
                      {vehicleLabel(order.vehicle)} · {order.customer.first_name} {order.customer.last_name}
                    </div>
                    <div className="text-xs text-slate-500">
                      {t("orders.reference", { reference: order.reference })} · {t("orders.entry", { date: formatDate(order.entry_date) })} ·{" "}
                      {formatPhone(order.customer.phone)}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <StatusBadge status={order.current_status} />
                    {paymentEnabled ? <PaymentBadge status={order.payment_status} /> : null}
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className={`text-sm ${order.is_late ? "font-semibold text-red-700" : "text-slate-600"}`}>
                    {order.is_late ? `${t("orders.late")} · ` : ""}
                    {releaseText(t, order)}
                  </span>
                  {order.closed_at ? (
                    <span className="badge bg-slate-200 text-slate-700">{t(`closure.${order.closure_reason}`)}</span>
                  ) : order.next_step ? (
                    // Interaction 1/2 : le bouton porte déjà l'étape cible.
                    <button type="button" className="btn-primary" onClick={() => setPending(order)} disabled={advance.isPending}>
                      {t("orders.advance")} {t("orders.advanceTo", { step: t(`status.${order.next_step}`) })}
                    </button>
                  ) : (
                    <span className="badge bg-green-100 text-green-900">{t("orders.lastStep")}</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}

      <ConfirmSheet
        open={pending !== null}
        title={t("orders.advanceTitle")}
        body={
          pending
            ? t("orders.advanceBody", {
                reference: pending.reference,
                vehicle: pending.vehicle.plate,
                from: t(`status.${pending.current_status}`),
                to: pending.next_step ? t(`status.${pending.next_step}`) : "",
              })
            : ""
        }
        confirmLabel={t("orders.advance")}
        busy={advance.isPending}
        onConfirm={confirmAdvance}
        onClose={() => setPending(null)}
      />
    </div>
  );
}
