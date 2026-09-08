import { type FormEvent, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { RequestError } from "../api/client";
import { ErrorBanner, Field } from "../components/ui";
import { login, register } from "./api";
import { useAuth } from "./store";

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-8">
      <h1 className="mb-1 text-center text-2xl font-bold text-blue-800">{t("app.name")}</h1>
      <p className="mb-6 text-center text-slate-500">{t("app.workshop")}</p>
      <section className="card space-y-4">
        <h2 className="text-lg font-semibold">{title}</h2>
        {children}
      </section>
    </main>
  );
}

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
      navigate("/");
    } catch (err) {
      if (err instanceof RequestError && err.code === "ACCOUNT_NOT_ACTIVE") {
        navigate("/pending", { state: { status: err.error?.details?.status } });
        return;
      }
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title={t("auth.login")}>
      <form onSubmit={submit} className="space-y-3">
        <Field label={t("auth.username")}>
          <input className="input" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </Field>
        <Field label={t("auth.password")}>
          <input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <ErrorBanner error={error} />
        <button type="submit" className="btn-primary w-full" disabled={busy}>
          {t("auth.signIn")}
        </button>
      </form>
      <Link to="/register" className="block text-center text-sm text-blue-700 underline">
        {t("auth.register")}
      </Link>
    </Shell>
  );
}

export function RegisterPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", password: "", full_name: "" });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form.username, form.password, form.full_name);
      navigate("/pending", { state: { registered: true } });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title={t("auth.registerTitle")}>
      <form onSubmit={submit} className="space-y-3">
        <Field label={t("auth.fullName")}>
          <input className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
        </Field>
        <Field label={t("auth.username")}>
          <input className="input" autoComplete="username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
        </Field>
        <Field label={t("auth.password")}>
          <input className="input" type="password" autoComplete="new-password" minLength={10} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
        </Field>
        <ErrorBanner error={error} />
        <button type="submit" className="btn-primary w-full" disabled={busy}>
          {t("auth.submitRequest")}
        </button>
      </form>
      <Link to="/login" className="block text-center text-sm text-blue-700 underline">
        {t("auth.haveAccount")}
      </Link>
    </Shell>
  );
}

export function PendingPage() {
  const { t } = useTranslation();
  const status = (history.state?.usr?.status as string | undefined) ?? "EN_ATTENTE_VALIDATION";
  const registered = Boolean(history.state?.usr?.registered);
  return (
    <Shell title={t("auth.pendingTitle")}>
      <p className="text-slate-700">
        {registered ? t("auth.registered") : status === "DESACTIVE" ? t("auth.deactivatedBody") : t("auth.pendingBody")}
      </p>
      <Link to="/login" className="btn-secondary w-full">
        {t("auth.login")}
      </Link>
    </Shell>
  );
}
