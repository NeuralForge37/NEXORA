import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { AuthProvider } from "./app/AuthContext";
import { ProtectedRoute } from "./app/ProtectedRoute";
import { AgentsPage } from "./modules/agents/AgentsPage";
import { ApprovalsPage } from "./modules/approvals/ApprovalsPage";
import { AuditPage } from "./modules/audit/AuditPage";
import { LoginPage } from "./modules/auth/LoginPage";
import { RegisterPage } from "./modules/auth/RegisterPage";
import { CapabilitiesPage } from "./modules/capabilities/CapabilitiesPage";
import { CRMPage } from "./modules/crm/CRMPage";
import { DashboardPage } from "./modules/dashboard/DashboardPage";
import { DataManagementPage } from "./modules/data_management/DataManagementPage";
import { EvaluationsPage } from "./modules/evaluations/EvaluationsPage";
import { IntegrationsHubPage } from "./modules/integrations/IntegrationsHubPage";
import { MarketplacePage } from "./modules/marketplace/MarketplacePage";
import { MCPGatewayPage } from "./modules/mcp_gateway/MCPGatewayPage";
import { NotificationsPage } from "./modules/notifications/NotificationsPage";
import { ObservabilityPage } from "./modules/observability/ObservabilityPage";
import { OperationsPage } from "./modules/operations/OperationsPage";
import { PromptStudioPage } from "./modules/prompts/PromptStudioPage";
import { KnowledgePage } from "./modules/rag/KnowledgePage";
import { ReliabilityCenterPage } from "./modules/reliability/ReliabilityCenterPage";
import { ReliabilityLabPage } from "./modules/reliability_lab/ReliabilityLabPage";
import { ReportsPage } from "./modules/reports/ReportsPage";
import { SecurityTestingPage } from "./modules/security_testing/SecurityTestingPage";
import { SettingsPage } from "./modules/settings/SettingsPage";
import { VaultPage } from "./modules/vault/VaultPage";
import { VoiceOpsPage } from "./modules/voice/VoiceOpsPage";
import { WhatsAppHubPage } from "./modules/whatsapp/WhatsAppHubPage";
import { WorkflowsPage } from "./modules/workflows/WorkflowsPage";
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
            <Route path="agents" element={<AgentsPage />} />
            <Route path="knowledge" element={<KnowledgePage />} />
            <Route path="prompts" element={<PromptStudioPage />} />
            <Route path="evaluations" element={<EvaluationsPage />} />
            <Route path="mcp" element={<MCPGatewayPage />} />
            <Route path="workflows" element={<WorkflowsPage />} />
            <Route path="integrations" element={<IntegrationsHubPage />} />
            <Route path="marketplace" element={<MarketplacePage />} />
            <Route path="whatsapp" element={<WhatsAppHubPage />} />
            <Route path="voice" element={<VoiceOpsPage />} />
            <Route path="notifications" element={<NotificationsPage />} />
            <Route path="approvals" element={<ApprovalsPage />} />
            <Route path="security-testing" element={<SecurityTestingPage />} />
            <Route path="reliability" element={<ReliabilityCenterPage />} />
            <Route path="observability" element={<ObservabilityPage />} />
            <Route path="reliability-lab" element={<ReliabilityLabPage />} />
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
