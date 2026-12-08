import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { AuthProvider } from "./app/AuthContext";
import { ProtectedRoute } from "./app/ProtectedRoute";
import { AuditPage } from "./modules/audit/AuditPage";
import { LoginPage } from "./modules/auth/LoginPage";
import { RegisterPage } from "./modules/auth/RegisterPage";
import { CapabilitiesPage } from "./modules/capabilities/CapabilitiesPage";
import { CRMPage } from "./modules/crm/CRMPage";
import { DashboardPage } from "./modules/dashboard/DashboardPage";
import { DataManagementPage } from "./modules/data_management/DataManagementPage";
import { OperationsPage } from "./modules/operations/OperationsPage";
import { ReportsPage } from "./modules/reports/ReportsPage";
import { SettingsPage } from "./modules/settings/SettingsPage";
import { VaultPage } from "./modules/vault/VaultPage";
import { WorkspacesPage } from "./modules/workspaces/WorkspacesPage";

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppShell />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="capabilities" element={<CapabilitiesPage />} />
            <Route path="crm" element={<CRMPage />} />
            <Route path="operations" element={<OperationsPage />} />
            <Route path="data" element={<DataManagementPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="workspaces" element={<WorkspacesPage />} />
            <Route path="vault" element={<VaultPage />} />
            <Route path="audit" element={<AuditPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
