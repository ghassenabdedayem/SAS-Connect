import { useEffect } from "react";
import { Navigate, Route, Routes } from "react-router";
import { useTranslation } from "react-i18next";

import { refreshSession } from "../api/client";
import { LoginPage, PendingPage, RegisterPage } from "../auth/pages";
import { isSuperAdmin, useAuth } from "../auth/store";
import { Spinner } from "../components/ui";
import { NotificationsPage } from "../features/admin/NotificationsPage";
import { OverviewPage } from "../features/admin/OverviewPage";
import { SettingsPage } from "../features/admin/SettingsPage";
import { UsersPage } from "../features/admin/UsersPage";
import { CustomerPage } from "../features/customers/CustomerPage";
import { CustomersPage } from "../features/customers/CustomersPage";
import { VehiclePage } from "../features/customers/VehiclePage";
import { OrderCreatePage } from "../features/orders/OrderCreatePage";
import { OrderDetailPage } from "../features/orders/OrderDetailPage";
import { OrdersListPage } from "../features/orders/OrdersListPage";
import { Layout } from "./Layout";

/** Garde côté client (confort). Le contrôle réel est serveur, sur chaque route (SPECS §3.2). */
function RequireStaff({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  if (!ready) return <Spinner />;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function RequireSuperAdmin({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const { t } = useTranslation();
  if (!isSuperAdmin(user)) return <p className="p-6 text-slate-600">{t("errors.FORBIDDEN")}</p>;
  return children;
}

export function App() {
  const { t } = useTranslation();
  useEffect(() => {
    void refreshSession();
  }, []);

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/pending" element={<PendingPage />} />
      <Route
        element={
          <RequireStaff>
            <Layout />
          </RequireStaff>
        }
      >
        <Route index element={<OrdersListPage />} />
        <Route path="/orders/new" element={<OrderCreatePage />} />
        <Route path="/orders/:id" element={<OrderDetailPage />} />
        <Route path="/customers" element={<CustomersPage />} />
        <Route path="/customers/:id" element={<CustomerPage />} />
        <Route path="/vehicles/:id" element={<VehiclePage />} />
        <Route
          path="/admin"
          element={
            <RequireSuperAdmin>
              <OverviewPage />
            </RequireSuperAdmin>
          }
        />
        <Route
          path="/admin/users"
          element={
            <RequireSuperAdmin>
              <UsersPage />
            </RequireSuperAdmin>
          }
        />
        <Route
          path="/admin/settings"
          element={
            <RequireSuperAdmin>
              <SettingsPage />
            </RequireSuperAdmin>
          }
        />
        <Route
          path="/admin/notifications"
          element={
            <RequireSuperAdmin>
              <NotificationsPage />
            </RequireSuperAdmin>
          }
        />
      </Route>
      <Route path="*" element={<p className="p-6">{t("app.notFound")}</p>} />
    </Routes>
  );
}
