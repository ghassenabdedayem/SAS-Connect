import { useState } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { useCustomers } from "../../api/hooks";
import { ErrorBanner, Spinner } from "../../components/ui";
import { formatPhone } from "../../lib/format";

export function CustomersPage() {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const customers = useCustomers(search);
  return (
    <div className="space-y-3">
      <h1 className="text-xl font-bold">{t("customer.title")}</h1>
      <input type="search" className="input" placeholder={t("orders.searchPlaceholder")} value={search} onChange={(e) => setSearch(e.target.value)} />
      <ErrorBanner error={customers.error} />
      {customers.isPending ? <Spinner /> : null}
      {customers.data?.items.length === 0 ? <p className="text-slate-500">{t("customer.empty")}</p> : null}
      <ul className="divide-y rounded-xl border border-slate-200 bg-white">
        {(customers.data?.items ?? []).map((c) => (
          <li key={c.id}>
            <Link to={`/customers/${c.id}`} className="flex min-h-12 items-center justify-between px-3 py-2 hover:bg-slate-50">
              <span className="font-medium">
                {c.last_name} {c.first_name}
              </span>
              <span className="text-sm text-slate-500">
                {formatPhone(c.phone)} · {t("customer.vehiclesCount", { count: c.vehicles_count })}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
