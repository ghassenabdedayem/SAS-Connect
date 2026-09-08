import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { useOverview } from "../../api/hooks";
import { ErrorBanner, Spinner } from "../../components/ui";

export function OverviewPage() {
  const { t } = useTranslation();
  const overview = useOverview(true);
  if (overview.isPending) return <Spinner />;
  const data = overview.data;
  if (!data) return <ErrorBanner error={overview.error} />;

  const tiles = [
    { label: t("admin.openTotal"), value: data.open_total, to: "/" },
    { label: t("admin.lateTotal"), value: data.late_total, to: "/?late=1", tone: data.late_total ? "text-red-700" : "" },
    { label: t("admin.missingWindow"), value: data.missing_window_total, to: "/" },
    { label: t("admin.pendingUsers"), value: data.pending_user_requests, to: "/admin/users", tone: data.pending_user_requests ? "text-amber-700" : "" },
  ];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">{t("admin.overview")}</h1>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map((tile) => (
          <Link key={tile.label} to={tile.to} className="card">
            <div className="text-sm text-slate-500">{tile.label}</div>
            <div className={`text-3xl font-bold ${tile.tone ?? ""}`}>{tile.value}</div>
          </Link>
        ))}
      </div>
      <section className="card">
        <h2 className="mb-2 font-semibold">{t("admin.byStatus")}</h2>
        <ul className="divide-y">
          {data.by_status.map((row) => (
            <li key={row.status} className="flex items-center justify-between py-2">
              <span>{t(`status.${row.status}`)}</span>
              <span className="flex items-center gap-2">
                <span className="badge bg-blue-100 text-blue-900">{row.count}</span>
                {row.late_count ? (
                  <span className="badge bg-red-100 text-red-900">
                    {t("orders.late")} {row.late_count}
                  </span>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
