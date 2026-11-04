import { useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { type OrderDetail, type OrderStatus, type PaymentStatus, useOrder, useOrderActions, usePaymentModule } from "../../api/hooks";
import { isSuperAdmin, useAuth } from "../../auth/store";
import { Stepper } from "../../components/Stepper";
import { ConfirmSheet, ErrorBanner, Field, PaymentBadge, Spinner, StatusBadge } from "../../components/ui";
import { formatDate, formatDateTime } from "../../lib/dates";
import { formatPhone, vehicleLabel } from "../../lib/format";
import { AdvanceSheet } from "./AdvanceSheet";
import { releaseText } from "./OrdersListPage";

type Sheet = "advance" | "close" | "correct" | "cancel" | null;

interface TimelineItem {
  at: string;
  kind: "status" | "release" | "payment" | "applicability";
  text: string;
  author: string;
  highlight: boolean;
}

function buildTimeline(
  order: OrderDetail,
  t: (k: string, o?: Record<string, unknown>) => string,
  paymentEnabled: boolean,
): TimelineItem[] {
  const items: TimelineItem[] = [];
  for (const h of order.status_history) {
    const base = t(`transition.${h.transition_type}`);
    const move = h.from_status && h.from_status !== h.to_status ? ` : ${t(`status.${h.from_status}`)} → ${t(`status.${h.to_status}`)}` : h.from_status ? "" : ` : ${t(`status.${h.to_status}`)}`;
    items.push({
      at: h.occurred_at,
      kind: "status",
      text: `${base}${move}${h.comment ? ` — « ${h.comment} »` : ""}`,
      author: h.author.full_name,
      highlight: h.transition_type === "CORRECTION_ADMIN" || h.transition_type === "ANNULATION",
    });
  }
  for (const r of order.release_window_history) {
    const before = r.min_before ? `${formatDate(r.min_before)} – ${formatDate(r.max_before)}` : t("app.none");
    items.push({
      at: r.occurred_at,
      kind: "release",
      text: t("orders.releaseChanged", { before, after: `${formatDate(r.min_after)} – ${formatDate(r.max_after)}` }),
      author: r.author.full_name,
      highlight: false,
    });
  }
  for (const p of paymentEnabled ? order.payment_history : []) {
    items.push({
      at: p.occurred_at,
      kind: "payment",
      text: `${t("orders.paymentChanged", { from: t(`payment.${p.from_status}`), to: t(`payment.${p.to_status}`) })}${p.comment ? ` — « ${p.comment} »` : ""}`,
      author: p.author.full_name,
      highlight: false,
    });
  }
  for (const a of order.applicability_history) {
    items.push({
      at: a.occurred_at,
      kind: "applicability",
      text: `${t("orders.applicabilityChanged", { step: t(`status.${a.step}`), state: a.applicable_after ? t("orders.applicable") : t("orders.notApplicable") })} (${t(`orders.phase.${a.phase}`)})${a.comment ? ` — « ${a.comment} »` : ""}`,
      author: a.author.full_name,
      highlight: a.phase === "CORRECTION_ADMIN",
    });
  }
  return items.sort((a, b) => b.at.localeCompare(a.at));
}

export function OrderDetailPage() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const location = useLocation();
  const navigate = useNavigate();
  // Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP
  // de SPECS §7.3/§8.2 — présent une seule fois, juste après la création d'un nouveau client.
  const [newCustomerPassword, setNewCustomerPassword] = useState<string | null>(
    (location.state as { customerTemporaryPassword?: string } | null)?.customerTemporaryPassword ?? null,
  );
  const { user } = useAuth();
  const admin = isSuperAdmin(user);
  const order = useOrder(id);
  const actions = useOrderActions();
  const [sheet, setSheet] = useState<Sheet>(null);
  const [comment, setComment] = useState("");
  const [target, setTarget] = useState<OrderStatus | "">("");
  const [error, setError] = useState<unknown>(null);
  const [releaseMin, setReleaseMin] = useState("");
  const [releaseMax, setReleaseMax] = useState("");
  const [payment, setPayment] = useState<PaymentStatus | "">("");
  const [paymentComment, setPaymentComment] = useState("");
  const [applicabilityComment, setApplicabilityComment] = useState("");
  const paymentEnabled = usePaymentModule();

  const data = order.data;
  const timeline = useMemo(
    () => (data ? buildTimeline(data, t, paymentEnabled) : []),
    [data, t, paymentEnabled],
  );
  if (order.isPending) return <Spinner />;
  if (!data) return <ErrorBanner error={order.error} />;

  const closed = Boolean(data.closed_at);
  const busy = Object.values(actions).some((m) => m.isPending);

  async function run(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      setSheet(null);
      setComment("");
      setTarget("");
    } catch (err) {
      setError(err);
    }
  }

  const applicableTargets = data.steps.filter((s) => s.applicable && s.step !== data.current_status).map((s) => s.step);
  const conditionalSteps = data.steps.filter((s) => s.is_conditional);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link to="/" className="text-sm text-blue-700 underline">
            {t("app.back")}
          </Link>
          <h1 className="text-2xl font-bold">{data.vehicle.plate}</h1>
          <div className="text-slate-700">
            {vehicleLabel(data.vehicle)} · {t("orders.reference", { reference: data.reference })} · {t("orders.entry", { date: formatDate(data.entry_date) })}
          </div>
          <div className="text-sm text-slate-600">
            <Link to={`/customers/${data.customer.id}`} className="underline">
              {data.customer.last_name} {data.customer.first_name}
            </Link>{" "}
            · {formatPhone(data.customer.phone)} ·{" "}
            <Link to={`/vehicles/${data.vehicle.id}`} className="underline">
              {t("orders.vehicle")}
            </Link>
          </div>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusBadge status={data.current_status} />
          {paymentEnabled ? <PaymentBadge status={data.payment_status} /> : null}
          {closed ? (
            <span className="badge bg-slate-200 text-slate-700">
              {t(`closure.${data.closure_reason}`)} · {t("orders.closed", { date: formatDateTime(data.closed_at) })}
              {data.closed_by ? ` ${t("orders.closedBy", { name: data.closed_by.full_name })}` : ""}
            </span>
          ) : null}
        </div>
      </div>

      <ErrorBanner error={error} />
      {newCustomerPassword ? (
        <div className="card space-y-2 border-2 border-amber-400 bg-amber-50">
          <h2 className="font-semibold">{t("customer.newPasswordTitle")}</h2>
          <p className="text-sm text-slate-700">{t("customer.newPasswordHint")}</p>
          <p className="select-all rounded-lg bg-white px-3 py-2 font-mono text-lg tracking-wide">{newCustomerPassword}</p>
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              setNewCustomerPassword(null);
              navigate(location.pathname, { replace: true });
            }}
          >
            {t("customer.newPasswordAcknowledge")}
          </button>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="card space-y-3 lg:col-span-1">
          <h2 className="font-semibold">{t("orders.steps")}</h2>
          <Stepper steps={data.steps} />
          <p className={`text-sm ${data.is_late ? "font-semibold text-red-700" : "text-slate-600"}`}>
            {t("orders.release")} : {releaseText(t, data)}
            {data.is_late ? ` · ${t("orders.late")}` : ""}
          </p>
          {!closed ? (
            <div className="grid gap-2">
              {data.next_step ? (
                <button type="button" className="btn-primary" onClick={() => setSheet("advance")} disabled={busy}>
                  {t("orders.advance")} {t("orders.advanceTo", { step: t(`status.${data.next_step}`) })}
                </button>
              ) : (
                <button type="button" className="btn-primary" onClick={() => setSheet("close")} disabled={busy}>
                  {t("orders.closeOrder")}
                </button>
              )}
              {admin ? (
                <>
                  <button type="button" className="btn-secondary" onClick={() => setSheet("correct")} disabled={busy}>
                    {t("orders.correct")}
                  </button>
                  <button type="button" className="btn-danger" onClick={() => setSheet("cancel")} disabled={busy}>
                    {t("orders.cancelOrder")}
                  </button>
                </>
              ) : null}
            </div>
          ) : null}
        </section>

        <section className="space-y-4 lg:col-span-2">
          {!closed ? (
            <div className="card space-y-3">
              <h2 className="font-semibold">{t("orders.setRelease")}</h2>
              <form
                className="grid gap-3 sm:grid-cols-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  void run(() => actions.releaseWindow.mutateAsync({ id, body: { release_min: releaseMin, release_max: releaseMax } }));
                }}
              >
                <Field label={t("orders.releaseMin")}>
                  <input className="input" type="date" value={releaseMin || data.release_min || ""} onChange={(e) => setReleaseMin(e.target.value)} required />
                </Field>
                <Field label={t("orders.releaseMax")}>
                  <input className="input" type="date" value={releaseMax || data.release_max || ""} onChange={(e) => setReleaseMax(e.target.value)} required />
                </Field>
                <div className="flex items-end">
                  <button type="submit" className="btn-secondary w-full" disabled={busy}>
                    {t("app.save")}
                  </button>
                </div>
              </form>
            </div>
          ) : null}

          {paymentEnabled ? (
          <div className="card space-y-3">
            <h2 className="font-semibold">{t("orders.setPayment")}</h2>
            <form
              className="grid gap-3 sm:grid-cols-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (!payment) return;
                void run(() => actions.payment.mutateAsync({ id, body: { payment_status: payment, comment: paymentComment || null } }));
              }}
            >
              <Field label={t("payment.label")}>
                <select className="input" value={payment || data.payment_status} onChange={(e) => setPayment(e.target.value as PaymentStatus)}>
                  {(["NON_REGLE", "ACOMPTE_VERSE", "REGLE"] as const).map((p) => (
                    <option key={p} value={p}>
                      {t(`payment.${p}`)}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={t("orders.comment")}>
                <input className="input" value={paymentComment} onChange={(e) => setPaymentComment(e.target.value)} />
              </Field>
              <div className="flex items-end">
                <button type="submit" className="btn-secondary w-full" disabled={busy || !payment}>
                  {t("app.save")}
                </button>
              </div>
            </form>
          </div>
          ) : null}

          {!closed ? (
            <div className="card space-y-3">
              <h2 className="font-semibold">{t("orders.applicability")}</h2>
              <div className="grid gap-2 sm:grid-cols-3">
                {conditionalSteps.map((s) => (
                  <label key={s.step} className="flex min-h-11 items-center gap-2">
                    <input
                      type="checkbox"
                      checked={s.applicable}
                      disabled={busy || s.state === "DONE" || s.state === "CURRENT"}
                      onChange={(e) =>
                        void run(() =>
                          actions.applicability.mutateAsync({ id, step: s.step, body: { applicable: e.target.checked, comment: applicabilityComment || null } }),
                        )
                      }
                    />
                    {t(`status.${s.step}`)}
                  </label>
                ))}
              </div>
              <Field label={t("orders.comment")} hint={t("orders.applicabilityHint")}>
                <input className="input" value={applicabilityComment} onChange={(e) => setApplicabilityComment(e.target.value)} />
              </Field>
            </div>
          ) : null}

          <div className="card">
            <h2 className="mb-2 font-semibold">{t("orders.timeline")}</h2>
            <ol className="space-y-2">
              {timeline.map((item, i) => (
                <li key={i} className={`rounded-lg border-l-4 px-3 py-2 ${item.highlight ? "border-amber-500 bg-amber-50" : "border-slate-200"}`}>
                  <div className="text-sm">{item.text}</div>
                  <div className="text-xs text-slate-500">
                    {formatDateTime(item.at)} · {t("orders.by", { name: item.author })}
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </div>

      <AdvanceSheet order={sheet === "advance" ? data : null} onClose={() => setSheet(null)} />
      <ConfirmSheet
        open={sheet === "close"}
        title={t("orders.closeTitle")}
        body={t("orders.closeBody")}
        busy={busy}
        onConfirm={() => void run(() => actions.close.mutateAsync({ id, body: { comment: comment || null } }))}
        onClose={() => setSheet(null)}
      >
        <Field label={t("orders.comment")}>
          <input className="input" value={comment} onChange={(e) => setComment(e.target.value)} />
        </Field>
      </ConfirmSheet>
      <ConfirmSheet
        open={sheet === "correct"}
        title={t("orders.correctTitle")}
        busy={busy}
        onConfirm={() => target && void run(() => actions.correct.mutateAsync({ id, body: { to_status: target, comment } }))}
        onClose={() => setSheet(null)}
      >
        <Field label={t("orders.correctTarget")}>
          <select className="input" value={target} onChange={(e) => setTarget(e.target.value as OrderStatus)} required>
            <option value="">{t("app.none")}</option>
            {applicableTargets.map((s) => (
              <option key={s} value={s}>
                {t(`status.${s}`)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t("orders.commentRequired")}>
          <textarea className="input py-2" value={comment} onChange={(e) => setComment(e.target.value)} required />
        </Field>
      </ConfirmSheet>
      <ConfirmSheet
        open={sheet === "cancel"}
        title={t("orders.cancelTitle")}
        danger
        busy={busy}
        onConfirm={() => void run(() => actions.cancel.mutateAsync({ id, body: { comment } }))}
        onClose={() => setSheet(null)}
      >
        <Field label={t("orders.commentRequired")}>
          <textarea className="input py-2" value={comment} onChange={(e) => setComment(e.target.value)} required />
        </Field>
      </ConfirmSheet>
    </div>
  );
}
