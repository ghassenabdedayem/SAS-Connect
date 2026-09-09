import { NavLink, Outlet, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { useOverview } from "../api/hooks";
import { logout } from "../auth/api";
import { isSuperAdmin, useAuth } from "../auth/store";

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `btn min-h-10 px-3 text-sm ${isActive ? "bg-blue-700 text-white" : "text-slate-700 hover:bg-slate-200"}`;

export function Layout() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const admin = isSuperAdmin(user);
  const overview = useOverview(admin);
  const navigate = useNavigate();
  const pending = overview.data?.pending_user_requests ?? 0;

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-3 py-2">
          <span className="mr-2 font-bold text-blue-800">{t("app.name")}</span>
          <nav className="flex flex-wrap gap-1">
            <NavLink to="/" end className={linkClass}>
              {t("nav.orders")}
            </NavLink>
            <NavLink to="/customers" className={linkClass}>
              {t("nav.customers")}
            </NavLink>
            <NavLink to="/orders/new" className={linkClass}>
              {t("nav.newOrder")}
            </NavLink>
            {admin ? (
              <>
                <NavLink to="/admin" end className={linkClass}>
                  {t("nav.overview")}
                </NavLink>
                <NavLink to="/admin/users" className={linkClass}>
                  {t("nav.users")}
                  {pending > 0 ? (
                    <span className="badge ml-1 bg-amber-400 text-slate-900" aria-label={t("admin.pendingUsers")}>
                      {pending}
                    </span>
                  ) : null}
                </NavLink>
                <NavLink to="/admin/settings" className={linkClass}>
                  {t("nav.settings")}
                </NavLink>
                <NavLink to="/admin/notifications" className={linkClass}>
                  {t("nav.notifications")}
                </NavLink>
              </>
            ) : null}
          </nav>
          <div className="ml-auto flex items-center gap-2 text-sm">
            <span className="hidden text-slate-600 sm:inline">{user?.full_name}</span>
            <button
              type="button"
              className="btn-secondary min-h-9 px-3 text-sm"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
            >
              {t("app.logout")}
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-3 py-4">
        <Outlet />
      </main>
    </div>
  );
}
