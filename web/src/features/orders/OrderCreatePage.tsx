import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../../api/client";
import { type OrderStatus, useCustomers, useCustomer, useInvalidateOrder } from "../../api/hooks";
import { PlateInput } from "../../components/PlateInput";
import { ErrorBanner, Field } from "../../components/ui";
import { todayLocal } from "../../lib/dates";
import { formatPhone } from "../../lib/format";

const CONDITIONAL: OrderStatus[] = ["TOLERIE", "PEINTURE", "MECANIQUE_ELECTRIQUE"];

export function OrderCreatePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const invalidate = useInvalidateOrder();

  const [customerMode, setCustomerMode] = useState<"existing" | "new">("new");
  const [customerSearch, setCustomerSearch] = useState("");
  const [customerId, setCustomerId] = useState<string | null>(null);
  const [customer, setCustomer] = useState({ first_name: "", last_name: "", phone: "" });

  const [vehicleMode, setVehicleMode] = useState<"existing" | "new">("new");
  const [vehicleId, setVehicleId] = useState<string | null>(null);
  const [vehicle, setVehicle] = useState({ plate: "", make: "", model: "", color: "", year: "" });

  const [entryDate, setEntryDate] = useState(todayLocal());
  const [releaseMin, setReleaseMin] = useState("");
  const [releaseMax, setReleaseMax] = useState("");
  const [notApplicable, setNotApplicable] = useState<OrderStatus[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const customers = useCustomers(customerMode === "existing" ? customerSearch : "");
  const selected = useCustomer(customerId ?? "");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = {
        customer:
          customerMode === "existing" && customerId
            ? { id: customerId }
            : { ...customer, preferred_language: "fr" as const },
        vehicle:
          vehicleMode === "existing" && vehicleId
            ? { id: vehicleId }
            : { plate: vehicle.plate, make: vehicle.make, model: vehicle.model, color: vehicle.color || null, year: vehicle.year ? Number(vehicle.year) : null },
        order: {
          entry_date: entryDate || null,
          release_min: releaseMin || null,
          release_max: releaseMax || null,
          not_applicable_steps: notApplicable,
        },
      };
      const created = unwrap(await api.POST("/api/v1/repair-orders", { body }));
      await invalidate(created.id);
      // Écart signalé (PROGRESS.md) : authentification client par mot de passe, en plus de
      // l'OTP de SPECS §7.3/§8.2 — présent uniquement quand un nouveau client vient d'être créé.
      navigate(`/orders/${created.id}`, {
        state: created.customer_temporary_password
          ? { customerTemporaryPassword: created.customer_temporary_password }
          : undefined,
      });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const modeButton = (active: boolean) => `btn min-h-9 px-3 text-sm ${active ? "bg-blue-100 text-blue-900" : "bg-slate-100"}`;

  return (
    <form onSubmit={submit} className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-xl font-bold">{t("create.title")}</h1>

      <section className="card space-y-3">
        <h2 className="font-semibold">{t("create.stepCustomer")}</h2>
        <div className="flex gap-2">
          <button type="button" className={modeButton(customerMode === "new")} onClick={() => setCustomerMode("new")}>
            {t("create.newCustomer")}
          </button>
          <button type="button" className={modeButton(customerMode === "existing")} onClick={() => setCustomerMode("existing")}>
            {t("create.existingCustomer")}
          </button>
        </div>
        {customerMode === "existing" ? (
          <>
            <input type="search" className="input" placeholder={t("create.searchCustomer")} value={customerSearch} onChange={(e) => setCustomerSearch(e.target.value)} />
            <ul className="max-h-56 divide-y overflow-auto rounded-lg border border-slate-200">
              {(customers.data?.items ?? []).map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    className={`flex w-full items-center justify-between px-3 py-2 text-left ${customerId === c.id ? "bg-blue-50" : ""}`}
                    onClick={() => {
                      setCustomerId(c.id);
                      setVehicleId(null);
                    }}
                  >
                    <span>
                      {c.last_name} {c.first_name}
                    </span>
                    <span className="text-sm text-slate-500">{formatPhone(c.phone)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("customer.lastName")}>
              <input className="input" value={customer.last_name} onChange={(e) => setCustomer({ ...customer, last_name: e.target.value })} required />
            </Field>
            <Field label={t("customer.firstName")}>
              <input className="input" value={customer.first_name} onChange={(e) => setCustomer({ ...customer, first_name: e.target.value })} required />
            </Field>
            <Field label={t("customer.phone")} hint={t("customer.phoneHint")}>
              <input className="input" inputMode="tel" value={customer.phone} onChange={(e) => setCustomer({ ...customer, phone: e.target.value })} required />
            </Field>
          </div>
        )}
      </section>

      <section className="card space-y-3">
        <h2 className="font-semibold">{t("create.stepVehicle")}</h2>
        {customerMode === "existing" && customerId ? (
          <div className="flex gap-2">
            <button type="button" className={modeButton(vehicleMode === "new")} onClick={() => setVehicleMode("new")}>
              {t("create.newVehicle")}
            </button>
            <button type="button" className={modeButton(vehicleMode === "existing")} onClick={() => setVehicleMode("existing")}>
              {t("create.existingVehicle")}
            </button>
          </div>
        ) : null}
        {vehicleMode === "existing" && customerId ? (
          <ul className="divide-y rounded-lg border border-slate-200">
            {(selected.data?.vehicles ?? []).map((v) => (
              <li key={v.id}>
                <button
                  type="button"
                  className={`flex w-full items-center justify-between px-3 py-2 text-left ${vehicleId === v.id ? "bg-blue-50" : ""}`}
                  onClick={() => setVehicleId(v.id)}
                  disabled={Boolean(v.active_order)}
                >
                  <span className="font-medium">{v.plate}</span>
                  <span className="text-sm text-slate-500">
                    {v.make} {v.model} {v.active_order ? `· ${t("vehicle.activeOrder")}` : ""}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <div className="space-y-3">
            <PlateInput value={vehicle.plate} onChange={(plate) => setVehicle({ ...vehicle, plate })} />
            <div className="grid gap-3 sm:grid-cols-2">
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
          </div>
        )}
      </section>

      <section className="card space-y-3">
        <h2 className="font-semibold">{t("create.stepOrder")}</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label={t("create.entryDate")}>
            <input className="input" type="date" value={entryDate} onChange={(e) => setEntryDate(e.target.value)} required />
          </Field>
          <Field label={t("orders.releaseMin")}>
            <input className="input" type="date" value={releaseMin} onChange={(e) => setReleaseMin(e.target.value)} />
          </Field>
          <Field label={t("orders.releaseMax")}>
            <input className="input" type="date" value={releaseMax} onChange={(e) => setReleaseMax(e.target.value)} />
          </Field>
        </div>
        <fieldset>
          <legend className="mb-1 text-sm font-medium text-slate-700">{t("create.notApplicableSteps")}</legend>
          <div className="flex flex-wrap gap-3">
            {CONDITIONAL.map((step) => (
              <label key={step} className="flex min-h-11 items-center gap-2">
                <input
                  type="checkbox"
                  checked={notApplicable.includes(step)}
                  onChange={(e) => setNotApplicable(e.target.checked ? [...notApplicable, step] : notApplicable.filter((s) => s !== step))}
                />
                {t(`status.${step}`)}
              </label>
            ))}
          </div>
        </fieldset>
      </section>

      <ErrorBanner error={error} />
      <button type="submit" className="btn-primary w-full" disabled={busy}>
        {t("create.submit")}
      </button>
    </form>
  );
}
