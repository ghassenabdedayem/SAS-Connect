import { type FormEvent, useState } from "react";
import { Link, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../api/client";
import { useCustomer, useInvalidateOrder } from "../../api/hooks";
import { isSuperAdmin, useAuth } from "../../auth/store";
import { PlateInput } from "../../components/PlateInput";
import { ConfirmSheet, ErrorBanner, Field, Spinner, StatusBadge } from "../../components/ui";
import { formatPhone, vehicleLabel } from "../../lib/format";

export function CustomerPage() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const { user } = useAuth();
  const customer = useCustomer(id);
  const invalidate = useInvalidateOrder();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ first_name: "", last_name: "", phone: "" });
  const [vehicle, setVehicle] = useState({ plate: "", make: "", model: "", color: "", year: "" });
  const [addingVehicle, setAddingVehicle] = useState(false);
  const [revoke, setRevoke] = useState(false);
  const [resetPassword, setResetPassword] = useState(false);
  const [newPassword, setNewPassword] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState<unknown>(null);

  if (customer.isPending) return <Spinner />;
  const data = customer.data;
  if (!data) return <ErrorBanner error={customer.error} />;

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      unwrap(await api.PUT("/api/v1/customers/{customer_id}", { params: { path: { customer_id: id } }, body: { ...form, preferred_language: "fr" } }));
      await invalidate();
      setEditing(false);
    } catch (err) {
      setError(err);
    }
  }

  async function addVehicle(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      unwrap(
        await api.POST("/api/v1/customers/{customer_id}/vehicles", {
          params: { path: { customer_id: id } },
          body: { plate: vehicle.plate, make: vehicle.make, model: vehicle.model, color: vehicle.color || null, year: vehicle.year ? Number(vehicle.year) : null },
        }),
      );
      await invalidate();
      setAddingVehicle(false);
      setVehicle({ plate: "", make: "", model: "", color: "", year: "" });
    } catch (err) {
      setError(err);
    }
  }

  async function revokeAccess() {
    setError(null);
    try {
      unwrap(await api.POST("/api/v1/admin/customers/{customer_id}/revoke-access", { params: { path: { customer_id: id } } }));
      setMessage(t("customer.revoked"));
      setRevoke(false);
    } catch (err) {
      setError(err);
    }
  }

  // Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de l'OTP
  // de SPECS §7.3/§8.2, décision du propriétaire du projet.
  async function doResetPassword() {
    setError(null);
    try {
      const body = unwrap(
        await api.POST("/api/v1/customers/{customer_id}/reset-password", { params: { path: { customer_id: id } } }),
      );
      setNewPassword(body.temporary_password);
      setResetPassword(false);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link to="/customers" className="text-sm text-blue-700 underline">
            {t("app.back")}
          </Link>
          <h1 className="text-2xl font-bold">
            {data.last_name} {data.first_name}
          </h1>
          <div className="text-slate-700">{formatPhone(data.phone)}</div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              setForm({ first_name: data.first_name, last_name: data.last_name, phone: data.phone });
              setEditing(!editing);
            }}
          >
            {t("customer.edit")}
          </button>
          <button type="button" className="btn-secondary" onClick={() => setResetPassword(true)}>
            {t("customer.resetPassword")}
          </button>
          {isSuperAdmin(user) ? (
            <button type="button" className="btn-danger" onClick={() => setRevoke(true)}>
              {t("customer.revokeAccess")}
            </button>
          ) : null}
        </div>
      </div>
      <ErrorBanner error={error} />
      {message ? <p className="rounded-lg bg-green-50 px-3 py-2 text-green-800">{message}</p> : null}
      {newPassword ? (
        <div className="card space-y-2 border-2 border-amber-400 bg-amber-50">
          <h2 className="font-semibold">{t("customer.newPasswordTitle")}</h2>
          <p className="text-sm text-slate-700">{t("customer.newPasswordHint")}</p>
          <p className="select-all rounded-lg bg-white px-3 py-2 font-mono text-lg tracking-wide">{newPassword}</p>
          <button type="button" className="btn-primary" onClick={() => setNewPassword(null)}>
            {t("customer.newPasswordAcknowledge")}
          </button>
        </div>
      ) : null}

      {editing ? (
        <form onSubmit={save} className="card grid gap-3 sm:grid-cols-4">
          <Field label={t("customer.lastName")}>
            <input className="input" value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} required />
          </Field>
          <Field label={t("customer.firstName")}>
            <input className="input" value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} required />
          </Field>
          <Field label={t("customer.phone")}>
            <input className="input" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} required />
          </Field>
          <div className="flex items-end">
            <button type="submit" className="btn-primary w-full">
              {t("app.save")}
            </button>
          </div>
        </form>
      ) : null}

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">{t("customer.vehicles")}</h2>
          <button type="button" className="btn-secondary min-h-9 text-sm" onClick={() => setAddingVehicle(!addingVehicle)}>
            {t("customer.addVehicle")}
          </button>
        </div>
        {addingVehicle ? (
          <form onSubmit={addVehicle} className="card space-y-3">
            <PlateInput value={vehicle.plate} onChange={(plate) => setVehicle({ ...vehicle, plate })} />
            <div className="grid gap-3 sm:grid-cols-4">
              <Field label={t("vehicle.make")}>
                <input className="input" value={vehicle.make} onChange={(e) => setVehicle({ ...vehicle, make: e.target.value })} required />
              </Field>
              <Field label={t("vehicle.model")}>
                <input className="input" value={vehicle.model} onChange={(e) => setVehicle({ ...vehicle, model: e.target.value })} required />
              </Field>
              <Field label={t("vehicle.color")}>
                <input className="input" value={vehicle.color} onChange={(e) => setVehicle({ ...vehicle, color: e.target.value })} />
              </Field>
              <Field label={t("vehicle.year")}>
                <input className="input" inputMode="numeric" value={vehicle.year} onChange={(e) => setVehicle({ ...vehicle, year: e.target.value })} />
              </Field>
            </div>
            <button type="submit" className="btn-primary">
              {t("app.save")}
            </button>
          </form>
        ) : null}
        <ul className="grid gap-2 md:grid-cols-2">
          {data.vehicles.map((v) => (
            <li key={v.id} className="card flex items-center justify-between gap-2">
              <div>
                <Link to={`/vehicles/${v.id}`} className="text-lg font-semibold text-blue-800">
                  {v.plate}
                </Link>
                <div className="text-sm text-slate-600">{vehicleLabel(v)}</div>
              </div>
              {v.active_order ? (
                <Link to={`/orders/${v.active_order.id}`} className="flex flex-col items-end gap-1 text-sm">
                  <StatusBadge status={v.active_order.current_status} />
                  <span className="text-slate-500">{t("orders.reference", { reference: v.active_order.reference })}</span>
                </Link>
              ) : (
                <span className="text-sm text-slate-500">{t("vehicle.noActiveOrder")}</span>
              )}
            </li>
          ))}
        </ul>
      </section>

      <ConfirmSheet open={revoke} title={t("customer.revokeTitle")} body={t("customer.revokeBody")} danger onConfirm={revokeAccess} onClose={() => setRevoke(false)} />
      <ConfirmSheet open={resetPassword} title={t("customer.resetPasswordTitle")} body={t("customer.resetPasswordBody")} onConfirm={doResetPassword} onClose={() => setResetPassword(false)} />
    </div>
  );
}
