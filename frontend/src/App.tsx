import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./app/AuthContext";
import { AppShell } from "./app/AppShell";
import { ProtectedRoute } from "./app/ProtectedRoute";
import { AuditPage } from "./modules/audit/AuditPage";
import { LoginPage } from "./modules/auth/LoginPage";
import { RegisterPage } from "./modules/auth/RegisterPage";
import { CapabilitiesPage } from "./modules/capabilities/CapabilitiesPage";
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
            <Route index element={<Navigate to="/capabilities" replace />} />
            <Route path="capabilities" element={<CapabilitiesPage />} />
            <Route path="workspaces" element={<WorkspacesPage />} />
            <Route path="vault" element={<VaultPage />} />
            <Route path="audit" element={<AuditPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/capabilities" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
