import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import type { Schemas } from "@sas-connect/api-client";

import { api, unwrap } from "../../api/client";
import { useUsers } from "../../api/hooks";
import { ErrorBanner, Field, Spinner } from "../../components/ui";
import { formatDateTime } from "../../lib/dates";

type UserStatus = Schemas["UserStatus"];

export function UsersPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<UserStatus | undefined>("EN_ATTENTE_VALIDATION");
  const users = useUsers(filter);
  const [error, setError] = useState<unknown>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ username: "", password: "", full_name: "" });

  async function act(userId: string, action: "validate" | "deactivate" | "reactivate") {
    setError(null);
    try {
      unwrap(await api.POST(`/api/v1/admin/users/{user_id}/${action}`, { params: { path: { user_id: userId } } }));
      await queryClient.invalidateQueries({ queryKey: ["users"] });
      await queryClient.invalidateQueries({ queryKey: ["overview"] });
    } catch (err) {
      setError(err);
    }
  }

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      unwrap(await api.POST("/api/v1/admin/users", { body: form }));
      setForm({ username: "", password: "", full_name: "" });
      setCreating(false);
      await queryClient.invalidateQueries({ queryKey: ["users"] });
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-bold">{t("admin.users")}</h1>
        <button type="button" className={`btn min-h-9 px-3 text-sm ${filter ? "bg-blue-700 text-white" : "bg-white border"}`} onClick={() => setFilter("EN_ATTENTE_VALIDATION")}>
          {t("admin.usersPending")}
        </button>
        <button type="button" className={`btn min-h-9 px-3 text-sm ${!filter ? "bg-blue-700 text-white" : "bg-white border"}`} onClick={() => setFilter(undefined)}>
          {t("admin.usersAll")}
        </button>
        <button type="button" className="btn-secondary ml-auto min-h-9 text-sm" onClick={() => setCreating(!creating)}>
          {t("admin.createUser")}
        </button>
      </div>
      <ErrorBanner error={error ?? users.error} />
      {creating ? (
        <form onSubmit={create} className="card grid gap-3 sm:grid-cols-4">
          <Field label={t("auth.fullName")}>
            <input className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
          </Field>
          <Field label={t("auth.username")}>
            <input className="input" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
          </Field>
          <Field label={t("auth.password")}>
            <input className="input" type="password" minLength={10} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
          </Field>
          <div className="flex items-end">
            <button type="submit" className="btn-primary w-full">
              {t("app.save")}
            </button>
          </div>
        </form>
      ) : null}
      {users.isPending ? <Spinner /> : null}
      <ul className="divide-y rounded-xl border border-slate-200 bg-white">
        {(users.data?.items ?? []).map((u) => (
          <li key={u.id} className="flex flex-wrap items-center gap-2 px-3 py-2">
            <div className="min-w-0 flex-1">
              <div className="font-medium">
                {u.full_name} <span className="text-slate-500">({u.username})</span>
              </div>
              <div className="text-xs text-slate-500">
                {t(`admin.role.${u.role}`)} · {t(`admin.userStatus.${u.status}`)} · {formatDateTime(u.created_at)}
              </div>
            </div>
            {u.role === "AGENT" ? (
              <div className="flex gap-2">
                {u.status === "EN_ATTENTE_VALIDATION" ? (
                  <button type="button" className="btn-primary min-h-9 text-sm" onClick={() => act(u.id, "validate")}>
                    {t("admin.validate")}
                  </button>
                ) : null}
                {u.status !== "DESACTIVE" ? (
                  <button type="button" className="btn-danger min-h-9 text-sm" onClick={() => act(u.id, "deactivate")}>
                    {t("admin.deactivate")}
                  </button>
                ) : (
                  <button type="button" className="btn-secondary min-h-9 text-sm" onClick={() => act(u.id, "reactivate")}>
                    {t("admin.reactivate")}
                  </button>
                )}
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
