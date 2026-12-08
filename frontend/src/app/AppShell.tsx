import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Boxes,
  Briefcase,
  CheckSquare,
  Database,
  FileCode2,
  FlaskConical,
  FolderKanban,
  GitBranch,
  HeartPulse,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  PhoneCall,
  Plug,
  ScrollText,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Store,
  UserCheck,
  Webhook,
} from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { ModeBadge } from "../shared/components/StatusWidgets";

export function AppShell() {
  const {
    user,
    workspaces,
    activeWorkspace,
    executionMode,
    hasPermission,
    switchOrganization,
    selectWorkspace,
    logout,
  } = useAuth();

  return (
    <div className="app-layout">
      <aside className="sidebar" aria-label="Main navigation">
        <div className="brand-header">
          <span className="brand-title">NEXORA</span>
          <ModeBadge mode={executionMode} />
        </div>

        <nav className="nav-list">
          {hasPermission("dashboard:read") && (
            <NavLink to="/dashboard" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <LayoutDashboard size={17} />
              <span>Dashboard</span>
            </NavLink>
          )}

          <NavLink to="/capabilities" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            <Boxes size={17} />
            <span>Capabilities</span>
          </NavLink>

          {hasPermission("crm:read") && (
            <NavLink to="/crm" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Briefcase size={17} />
              <span>CRM &amp; Pipeline</span>
            </NavLink>
          )}

          {hasPermission("ops:read") && (
            <NavLink to="/operations" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <CheckSquare size={17} />
              <span>Operations</span>
            </NavLink>
          )}

          {(hasPermission("data:import") || hasPermission("data:export")) && (
            <NavLink to="/data" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Database size={17} />
              <span>Data Import/Export</span>
            </NavLink>
          )}

          {hasPermission("reports:read") && (
            <NavLink to="/reports" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <BarChart3 size={17} />
              <span>Reports</span>
            </NavLink>
          )}

          {hasPermission("agents:read") && (
            <NavLink to="/agents" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Bot size={17} />
              <span>AI Agents</span>
            </NavLink>
          )}

          {hasPermission("rag:read") && (
            <NavLink to="/knowledge" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <BookOpen size={17} />
              <span>Knowledge (RAG)</span>
            </NavLink>
          )}

          {hasPermission("prompts:read") && (
            <NavLink to="/prompts" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <FileCode2 size={17} />
              <span>Prompt Studio</span>
            </NavLink>
          )}

          {hasPermission("evals:read") && (
            <NavLink to="/evaluations" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <FlaskConical size={17} />
              <span>AI Evaluations</span>
            </NavLink>
          )}

          {hasPermission("mcp:servers:read") && (
            <NavLink to="/mcp" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Plug size={17} />
              <span>MCP Gateway</span>
            </NavLink>
          )}

          {hasPermission("workflows:read") && (
            <NavLink to="/workflows" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <GitBranch size={17} />
              <span>Workflows</span>
            </NavLink>
          )}

          {(hasPermission("connectors:read") || hasPermission("webhooks:history:read")) && (
            <NavLink to="/integrations" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Webhook size={17} />
              <span>API &amp; Webhooks</span>
            </NavLink>
          )}

          {hasPermission("marketplace:read") && (
            <NavLink to="/marketplace" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Store size={17} />
              <span>Marketplace</span>
            </NavLink>
          )}

          {hasPermission("whatsapp:read") && (
            <NavLink to="/whatsapp" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <MessageSquare size={17} />
              <span>WhatsApp Hub</span>
            </NavLink>
          )}

          {hasPermission("voice:read") && (
            <NavLink to="/voice" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <PhoneCall size={17} />
              <span>Voice Ops</span>
            </NavLink>
          )}

          {hasPermission("notifications:read") && (
            <NavLink to="/notifications" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Bell size={17} />
              <span>Notifications</span>
            </NavLink>
          )}

          {hasPermission("approvals:read") && (
            <NavLink to="/approvals" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <UserCheck size={17} />
              <span>Approvals</span>
            </NavLink>
          )}

          {hasPermission("security:read") && (
            <NavLink to="/security-testing" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <ShieldAlert size={17} />
              <span>Security Center</span>
            </NavLink>
          )}

          {hasPermission("reliability:read") && (
            <NavLink to="/reliability" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <HeartPulse size={17} />
              <span>Reliability &amp; DLQ</span>
            </NavLink>
          )}

          {hasPermission("observability:read") && (
            <NavLink to="/observability" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Activity size={17} />
              <span>Observability</span>
            </NavLink>
          )}

          {hasPermission("reliability_lab:read") && (
            <NavLink to="/reliability-lab" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <ShieldCheck size={17} />
              <span>AI Reliability Lab</span>
            </NavLink>
          )}

          <NavLink to="/workspaces" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            <FolderKanban size={17} />
            <span>Workspaces</span>
          </NavLink>

          {hasPermission("vault:read_meta") && (
            <NavLink to="/vault" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <KeyRound size={17} />
              <span>Secrets Vault</span>
            </NavLink>
          )}

          {hasPermission("audit:read") && (
            <NavLink to="/audit" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <ScrollText size={17} />
              <span>Audit Trail</span>
            </NavLink>
          )}

          <NavLink to="/settings" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            <Settings size={17} />
            <span>Account &amp; Team</span>
          </NavLink>
        </nav>

        <div style={{ marginTop: "auto", fontSize: 12, color: "#94a3b8", padding: "8px" }}>
          <div>Signed in as</div>
          <strong style={{ color: "#f8fafc" }}>{user?.full_name}</strong>
          <div>{user?.active_organization.role}</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-controls">
            <label htmlFor="org-switcher" style={{ fontWeight: 600, fontSize: 13 }}>
              Organization:
            </label>
            <select
              id="org-switcher"
              className="select"
              style={{ width: "auto", minWidth: 180 }}
              value={user?.active_organization.id ?? ""}
              onChange={(e) => void switchOrganization(e.target.value)}
            >
              {user?.organizations.map((org) => (
                <option key={org.id} value={org.id}>
                  {org.name} ({org.role})
                </option>
              ))}
            </select>

            <label htmlFor="ws-switcher" style={{ fontWeight: 600, fontSize: 13 }}>
              Workspace:
            </label>
            <select
              id="ws-switcher"
              className="select"
              style={{ width: "auto", minWidth: 180 }}
              value={activeWorkspace?.id ?? ""}
              onChange={(e) => selectWorkspace(e.target.value)}
            >
              {workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name} ({ws.status})
                </option>
              ))}
            </select>
          </div>

          <div className="topbar-controls">
            <span className="badge badge-neutral">Platform Mode: {executionMode}</span>
            <button type="button" className="btn" onClick={() => void logout()}>
              <LogOut size={15} />
              <span>Sign out</span>
            </button>
          </div>
        </header>

        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
