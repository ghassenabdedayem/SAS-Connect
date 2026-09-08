import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useNotifications } from "../../api/hooks";
import { ErrorBanner, Spinner } from "../../components/ui";
import { formatDateTime } from "../../lib/dates";

export function NotificationsPage() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const logs = useNotifications(page);
  if (logs.isPending) return <Spinner />;
  const data = logs.data;
  if (!data) return <ErrorBanner error={logs.error} />;
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));

  return (
    <div className="space-y-3">
      <h1 className="text-xl font-bold">{t("admin.notifications")}</h1>
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">{t("admin.channel")}</th>
              <th className="px-3 py-2">{t("admin.template")}</th>
              <th className="px-3 py-2">{t("admin.recipient")}</th>
              <th className="px-3 py-2">{t("admin.result")}</th>
              <th className="px-3 py-2">{t("orders.timeline")}</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {data.items.map((row) => (
              <tr key={row.id} className={row.status === "FAILED" ? "bg-red-50" : ""}>
                <td className="px-3 py-2">
                  {row.channel} · {row.provider}
                </td>
                <td className="px-3 py-2">{row.template_key}</td>
                <td className="px-3 py-2 font-mono text-xs">{row.recipient_masked}</td>
                <td className="px-3 py-2">
                  {t(`admin.notifStatus.${row.status}`)}
                  {row.error_code ? <span className="ml-1 text-red-700">({row.error_code})</span> : null}
                </td>
                <td className="px-3 py-2 text-slate-500">{formatDateTime(row.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between text-sm">
        <button type="button" className="btn-secondary min-h-9" disabled={page <= 1} onClick={() => setPage(page - 1)}>
          ←
        </button>
        <span>
          {page} / {pages}
        </span>
        <button type="button" className="btn-secondary min-h-9" disabled={page >= pages} onClick={() => setPage(page + 1)}>
          →
        </button>
      </div>
    </div>
  );
}
