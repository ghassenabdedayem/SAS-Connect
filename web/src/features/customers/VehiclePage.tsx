import { type FormEvent, useState } from "react";
import { Link, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../api/client";
import { useInvalidateOrder, usePaymentModule, useVehicle } from "../../api/hooks";
import { isSuperAdmin, useAuth } from "../../auth/store";
import { PlateInput } from "../../components/PlateInput";
import { Stepper } from "../../components/Stepper";
import { ErrorBanner, Field, PaymentBadge, Spinner, StatusBadge } from "../../components/ui";
import { formatDate, formatDateTime } from "../../lib/dates";
import { formatPhone, vehicleLabel } from "../../lib/format";

export function VehiclePage() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const { user } = useAuth();
  const vehicle = useVehicle(id);
  const invalidate = useInvalidateOrder();
  const paymentEnabled = usePaymentModule();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ plate: "", make: "", model: "", color: "", year: "", customer_id: "" });
  const [error, setError] = useState<unknown>(null);

  if (vehicle.isPending) return <Spinner />;
  const data = vehicle.data;
  if (!data) return <ErrorBanner error={vehicle.error} />;

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      unwrap(
        await api.PUT("/api/v1/vehicles/{vehicle_id}", {
          params: { path: { vehicle_id: id } },
          body: {
            plate: form.plate,
            make: form.make,
            model: form.model,
            color: form.color || null,
            year: form.year ? Number(form.year) : null,
            customer_id: form.customer_id || null,
          },
        }),
      );
      await invalidate();
      setEditing(false);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link to={`/customers/${data.customer.id}`} className="text-sm text-blue-700 underline">
            {t("app.back")}
          </Link>
          <h1 className="text-2xl font-bold">{data.plate}</h1>
          <div className="text-slate-700">
            {vehicleLabel(data)} {data.year ? `· ${data.year}` : ""}
          </div>
          <div className="text-sm text-slate-600">
            {t("vehicle.owner")} :{" "}
            <Link to={`/customers/${data.customer.id}`} className="underline">
              {data.customer.last_name} {data.customer.first_name}
            </Link>{" "}
            · {formatPhone(data.customer.phone)}
          </div>
        </div>
        <button
          type="button"
          className="btn-secondary"
          onClick={() => {
            setForm({ plate: data.plate, make: data.make, model: data.model, color: data.color ?? "", year: data.year ? String(data.year) : "", customer_id: "" });
            setEditing(!editing);
          }}
        >
          {t("vehicle.edit")}
        </button>
      </div>
      <ErrorBanner error={error} />

      {editing ? (
        <form onSubmit={save} className="card space-y-3">
          <PlateInput value={form.plate} onChange={(plate) => setForm({ ...form, plate })} />
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label={t("vehicle.make")}>
              <input className="input" value={form.make} onChange={(e) => setForm({ ...form, make: e.target.value })} required />
            </Field>
            <Field label={t("vehicle.model")}>
              <input className="input" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} required />
            </Field>
            <Field label={t("vehicle.color")}>
              <input className="input" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} />
            </Field>
            <Field label={t("vehicle.year")}>
              <input className="input" inputMode="numeric" value={form.year} onChange={(e) => setForm({ ...form, year: e.target.value })} />
            </Field>
            {isSuperAdmin(user) ? (
              <Field label={t("vehicle.reassign")}>
                <input className="input" value={form.customer_id} onChange={(e) => setForm({ ...form, customer_id: e.target.value })} />
              </Field>
            ) : null}
          </div>
          <button type="submit" className="btn-primary">
            {t("app.save")}
          </button>
        </form>
      ) : null}

      <section className="card space-y-3">
        <h2 className="font-semibold">{t("vehicle.activeOrder")}</h2>
        {data.active_order ? (
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <Link to={`/orders/${data.active_order.id}`} className="font-semibold text-blue-800 underline">
                {t("orders.reference", { reference: data.active_order.reference })}
              </Link>
              <div className="mt-1 flex gap-2">
                <StatusBadge status={data.active_order.current_status} />
                {paymentEnabled ? <PaymentBadge status={data.active_order.payment_status} /> : null}
              </div>
              <div className="mt-2 text-sm text-slate-600">{t("orders.entry", { date: formatDate(data.active_order.entry_date) })}</div>
              <ul className="mt-2 space-y-1 text-sm">
                {data.active_order.status_history.map((h) => (
                  <li key={h.id}>
                    {formatDateTime(h.occurred_at)} · {t(`transition.${h.transition_type}`)} → {t(`status.${h.to_status}`)}
                  </li>
                ))}
                {data.active_order.release_window_history.map((r) => (
                  <li key={r.id} className="text-slate-600">
                    {formatDateTime(r.occurred_at)} · {t("orders.release")} : {formatDate(r.min_after)} – {formatDate(r.max_after)}
                  </li>
                ))}
              </ul>
            </div>
            <Stepper steps={data.active_order.steps} />
          </div>
        ) : (
          <p className="text-slate-500">{t("vehicle.noActiveOrder")}</p>
        )}
      </section>

      <section className="card">
        <h2 className="mb-2 font-semibold">{t("vehicle.history")}</h2>
        <ul className="divide-y">
          {data.orders.map((o) => (
            <li key={o.id} className="flex items-center justify-between py-2">
              <Link to={`/orders/${o.id}`} className="underline">
                {t("orders.reference", { reference: o.reference })}
              </Link>
              <span className="text-sm text-slate-600">
                {formatDate(o.entry_date)} · <StatusBadge status={o.current_status} />{" "}
                {o.closure_reason ? <span className="badge bg-slate-200 text-slate-700">{t(`closure.${o.closure_reason}`)}</span> : null}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
