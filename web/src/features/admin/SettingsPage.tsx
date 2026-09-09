import { useTranslation } from "react-i18next";

import { useAppConfig, useUpdateSettings } from "../../api/hooks";
import { ErrorBanner, Spinner } from "../../components/ui";

/** Modules optionnels (SPECS §4.4 bis). Désactiver ne supprime aucune donnée : la colonne et
 * l'historique restent en base, seules l'écriture et la présentation sont coupées. */
export function SettingsPage() {
  const { t } = useTranslation();
  const config = useAppConfig();
  const update = useUpdateSettings();

  if (config.isPending) return <Spinner />;
  const data = config.data;
  if (!data) return <ErrorBanner error={config.error} />;

  return (
    <div className="space-y-3">
      <h1 className="text-xl font-bold">{t("admin.settings")}</h1>
      {update.error ? <ErrorBanner error={update.error} /> : null}
      <div className="card space-y-3">
        <label className="flex items-start gap-3">
          <input
            type="checkbox"
            className="mt-1 h-5 w-5"
            checked={data.payment_module_enabled}
            disabled={update.isPending}
            onChange={(e) => update.mutate({ payment_module_enabled: e.target.checked })}
          />
          <span>
            <span className="font-semibold">{t("admin.paymentModule")}</span>
            <span className="mt-1 block text-sm text-slate-600">{t("admin.paymentModuleHelp")}</span>
          </span>
        </label>
      </div>
    </div>
  );
}
