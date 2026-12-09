import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { AuthProvider } from "./app/AuthContext";
import { ProtectedRoute } from "./app/ProtectedRoute";
import { LoadingState } from "./shared/components/StatusWidgets";
import { LocaleProvider } from "./shared/i18n/LocaleContext";
import { ThemeProvider } from "./shared/theme/ThemeContext";

const AgentsPage = lazy(() => import("./modules/agents/AgentsPage").then((m) => ({ default: m.AgentsPage })));
const ApprovalsPage = lazy(() => import("./modules/approvals/ApprovalsPage").then((m) => ({ default: m.ApprovalsPage })));
const AuditPage = lazy(() => import("./modules/audit/AuditPage").then((m) => ({ default: m.AuditPage })));
const ForgotPasswordPage = lazy(() => import("./modules/auth/ForgotPasswordPage").then((m) => ({ default: m.ForgotPasswordPage })));
const GoogleCallbackPage = lazy(() => import("./modules/auth/GoogleCallbackPage").then((m) => ({ default: m.GoogleCallbackPage })));
const LoginPage = lazy(() => import("./modules/auth/LoginPage").then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() => import("./modules/auth/RegisterPage").then((m) => ({ default: m.RegisterPage })));
const ResetPasswordPage = lazy(() => import("./modules/auth/ResetPasswordPage").then((m) => ({ default: m.ResetPasswordPage })));
const CapabilitiesPage = lazy(() => import("./modules/capabilities/CapabilitiesPage").then((m) => ({ default: m.CapabilitiesPage })));
const CRMPage = lazy(() => import("./modules/crm/CRMPage").then((m) => ({ default: m.CRMPage })));
const DashboardPage = lazy(() => import("./modules/dashboard/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const DataManagementPage = lazy(() => import("./modules/data_management/DataManagementPage").then((m) => ({ default: m.DataManagementPage })));
const DocsOnboardingPage = lazy(() => import("./modules/docs_onboarding/DocsOnboardingPage").then((m) => ({ default: m.DocsOnboardingPage })));
const EvaluationsPage = lazy(() => import("./modules/evaluations/EvaluationsPage").then((m) => ({ default: m.EvaluationsPage })));
const InboxPage = lazy(() => import("./modules/inbox/InboxPage").then((m) => ({ default: m.InboxPage })));
const IntegrationsHubPage = lazy(() => import("./modules/integrations/IntegrationsHubPage").then((m) => ({ default: m.IntegrationsHubPage })));
const MarketplacePage = lazy(() => import("./modules/marketplace/MarketplacePage").then((m) => ({ default: m.MarketplacePage })));
const MCPGatewayPage = lazy(() => import("./modules/mcp_gateway/MCPGatewayPage").then((m) => ({ default: m.MCPGatewayPage })));
const NotificationsPage = lazy(() => import("./modules/notifications/NotificationsPage").then((m) => ({ default: m.NotificationsPage })));
const ObservabilityPage = lazy(() => import("./modules/observability/ObservabilityPage").then((m) => ({ default: m.ObservabilityPage })));
const OperationsPage = lazy(() => import("./modules/operations/OperationsPage").then((m) => ({ default: m.OperationsPage })));
const OwnerConsolePage = lazy(() => import("./modules/owner_admin/OwnerConsolePage").then((m) => ({ default: m.OwnerConsolePage })));
const PromptStudioPage = lazy(() => import("./modules/prompts/PromptStudioPage").then((m) => ({ default: m.PromptStudioPage })));
const KnowledgePage = lazy(() => import("./modules/rag/KnowledgePage").then((m) => ({ default: m.KnowledgePage })));
const ReliabilityCenterPage = lazy(() => import("./modules/reliability/ReliabilityCenterPage").then((m) => ({ default: m.ReliabilityCenterPage })));
const ReliabilityLabPage = lazy(() => import("./modules/reliability_lab/ReliabilityLabPage").then((m) => ({ default: m.ReliabilityLabPage })));
const ReportsPage = lazy(() => import("./modules/reports/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const SecurityTestingPage = lazy(() => import("./modules/security_testing/SecurityTestingPage").then((m) => ({ default: m.SecurityTestingPage })));
const SettingsPage = lazy(() => import("./modules/settings/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const SupportPage = lazy(() => import("./modules/support/SupportPage").then((m) => ({ default: m.SupportPage })));
const TrainingAcademyPage = lazy(() => import("./modules/training/TrainingAcademyPage").then((m) => ({ default: m.TrainingAcademyPage })));
const VaultPage = lazy(() => import("./modules/vault/VaultPage").then((m) => ({ default: m.VaultPage })));
const VoiceOpsPage = lazy(() => import("./modules/voice/VoiceOpsPage").then((m) => ({ default: m.VoiceOpsPage })));
const WhatsAppHubPage = lazy(() => import("./modules/whatsapp/WhatsAppHubPage").then((m) => ({ default: m.WhatsAppHubPage })));
const WorkflowsPage = lazy(() => import("./modules/workflows/WorkflowsPage").then((m) => ({ default: m.WorkflowsPage })));
const WorkspacesPage = lazy(() => import("./modules/workspaces/WorkspacesPage").then((m) => ({ default: m.WorkspacesPage })));

export function App() {
  return (
    <ThemeProvider>
      <LocaleProvider>
        <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={<div style={{ padding: 28 }}><LoadingState /></div>}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
              <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />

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
                <Route path="inbox" element={<InboxPage />} />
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
                <Route path="docs-onboarding" element={<DocsOnboardingPage />} />
                <Route path="training" element={<TrainingAcademyPage />} />
                <Route path="support" element={<SupportPage />} />
                <Route path="owner-console" element={<OwnerConsolePage />} />
                <Route path="settings" element={<SettingsPage />} />
              </Route>

              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
        </AuthProvider>
      </LocaleProvider>
    </ThemeProvider>
  );
}

export default App;
