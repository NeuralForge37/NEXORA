import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  ExecutionMode,
  MCPApprovalRequest,
  MCPDiscoveredTool,
  MCPExecutionRecord,
  MCPExposurePolicy,
  MCPServerRegistration,
  MCPTransportType,
} from "../../shared/types/api";

type MCPTab = "dashboard" | "servers" | "tools" | "history" | "exposure";

export function MCPGatewayPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [tab, setTab] = useState<MCPTab>("dashboard");
  const [servers, setServers] = useState<MCPServerRegistration[]>([]);
  const [tools, setTools] = useState<MCPDiscoveredTool[]>([]);
  const [approvals, setApprovals] = useState<MCPApprovalRequest[]>([]);
  const [executions, setExecutions] = useState<MCPExecutionRecord[]>([]);
  const [exposures, setExposures] = useState<MCPExposurePolicy[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Server registration form
  const [srvName, setSrvName] = useState("");
  const [srvSlug, setSrvSlug] = useState("");
  const [srvDesc, setSrvDesc] = useState("");
  const [srvTransport, setSrvTransport] = useState<MCPTransportType>("LOCAL_IN_MEMORY_TEST");
  const [srvEnv, setSrvEnv] = useState<ExecutionMode>("LOCAL");
  const [srvUrl, setSrvUrl] = useState("");

  // Tool execution tester
  const [execToolId, setExecToolId] = useState("");
  const [execArgsJson, setExecArgsJson] = useState('{"query":"acme"}');

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [srvRes, toolsRes, expRes] = await Promise.all([
        apiRequest<MCPServerRegistration[]>("/mcp/servers"),
        apiRequest<MCPDiscoveredTool[]>("/mcp/tools"),
        apiRequest<MCPExposurePolicy[]>("/mcp/exposures"),
      ]);
      setServers(srvRes.data);
      setTools(toolsRes.data);
      setExposures(expRes.data);

      if (hasPermission("mcp:history:read")) {
        const [execRes, apprRes] = await Promise.all([
          apiRequest<MCPExecutionRecord[]>("/mcp/executions?limit=25"),
          apiRequest<MCPApprovalRequest[]>("/mcp/approvals"),
        ]);
        setExecutions(execRes.data);
        setApprovals(apprRes.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to load MCP Gateway state.", "MCP Geçidi durumu yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [hasPermission, tx]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleRegisterServer(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    const connectionConfig =
      srvTransport === "STREAMABLE_HTTP"
        ? { url: srvUrl, verify_tls: true }
        : srvTransport === "LOCAL_IN_MEMORY_TEST"
          ? { test_profile: "standard_governance_fixture" }
          : { command: srvUrl, args: [] };

    try {
      const res = await apiRequest<MCPServerRegistration>("/mcp/servers", {
        method: "POST",
        body: JSON.stringify({
          name: srvName,
          slug: srvSlug,
          description: srvDesc,
          workspace_id: activeWorkspace?.id ?? null,
          transport_type: srvTransport,
          environment_mode: srvEnv,
          connection_config: connectionConfig,
        }),
      });
      setNotice(
        `Registered MCP server "${res.data.name}" in DRAFT/PENDING state. Approval is required before connecting.`
      );
      setSrvName("");
      setSrvSlug("");
      setSrvDesc("");
      setSrvUrl("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Server registration failed.");
    }
  }

  async function handleServerAction(
    serverId: string,
    action: "submit-review" | "approve" | "reject" | "disable" | "discover"
  ) {
    setError(null);
    setNotice(null);
    try {
      const body =
        action === "approve"
          ? JSON.stringify({ trust_classification: "LOCAL_TEST", reason: "Approved via MCP Gateway UI" })
          : action === "reject"
            ? JSON.stringify({ trust_classification: "UNTRUSTED", reason: "Rejected via MCP Gateway UI" })
            : undefined;
      await apiRequest(`/mcp/servers/${serverId}/${action}`, {
        method: "POST",
        body,
      });
      setNotice(`Completed server action: ${action}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Server action '${action}' failed.`);
    }
  }

  async function handleToggleTool(tool: MCPDiscoveredTool) {
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/mcp/tools/${tool.id}/policy`, {
        method: "PATCH",
        body: JSON.stringify({
          is_enabled: !tool.is_enabled,
          approve_current_schema: !tool.is_enabled,
        }),
      });
      setNotice(
        `${!tool.is_enabled ? "Enabled and schema-approved" : "Disabled"} tool "${tool.namespaced_name}".`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Tool policy update failed.");
    }
  }

  async function handleExecuteTool(e: React.FormEvent) {
    e.preventDefault();
    if (!execToolId) return;
    setError(null);
    setNotice(null);
    try {
      const parsedArgs = JSON.parse(execArgsJson) as Record<string, unknown>;
      const res = await apiRequest<MCPExecutionRecord>(`/mcp/tools/${execToolId}/execute`, {
        method: "POST",
        body: JSON.stringify({
          arguments: parsedArgs,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setNotice(
        `Execution finished: ${res.data.status} (policy: ${res.data.policy_decision}, ${res.data.duration_ms}ms).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid arguments JSON or execution failed.");
    }
  }

  async function handleDecideApproval(approvalId: string, decision: "APPROVE" | "REJECT") {
    setError(null);
    try {
      await apiRequest(`/mcp/approvals/${approvalId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, reason: `${decision} via MCP Gateway UI` }),
      });
      setNotice(`Approval request ${decision.toLowerCase()}d.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Approval decision failed.");
    }
  }

  async function handleToggleExposure(policy: MCPExposurePolicy) {
    setError(null);
    try {
      await apiRequest(`/mcp/exposures/${policy.capability_key}`, {
        method: "PUT",
        body: JSON.stringify({
          is_enabled: !policy.is_enabled,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setNotice(
        `${!policy.is_enabled ? "Enabled" : "Disabled"} outbound MCP exposure for "${policy.exposed_tool_name}".`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Exposure update failed.");
    }
  }

  const connectedCount = servers.filter((s) => s.status === "CONNECTED").length;
  const approvedCount = servers.filter((s) => s.approval_status === "APPROVED").length;
  const failedExecCount = executions.filter(
    (e) => e.status === "FAILED" || e.status === "DENIED" || e.status === "TIMED_OUT"
  ).length;
  const pendingApprovalsCount = approvals.filter((a) => a.status === "PENDING").length;

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.mcp.title")}</h1>
          <p className="page-subtitle">
            {t("page.mcp.subtitle")}
          </p>
        </div>
        <ModeBadge mode="LOCAL" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--accent)" }}>
          {notice}
        </div>
      )}

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 16 }}>
        {(
          [
            ["dashboard", tx("Dashboard", "Özet")],
            ["servers", tx(`Servers (${servers.length})`, `Sunucular (${servers.length})`)],
            ["tools", tx(`Tool Registry (${tools.length})`, `Araç Kaydı (${tools.length})`)],
            ["history", tx(`Executions & Approvals (${executions.length})`, `Çalıştırmalar ve Onaylar (${executions.length})`)],
            ["exposure", tx(`Outbound Exposure (${exposures.filter((e) => e.is_enabled).length})`, `Dışa Açılım (${exposures.filter((e) => e.is_enabled).length})`)],
          ] as Array<[MCPTab, string]>
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`btn ${tab === key ? "btn-primary" : ""}`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <LoadingState label={tx("Loading MCP Gateway state...", "MCP Geçidi durumu yükleniyor...")} />
      ) : (
        <>
          {tab === "dashboard" && (
            <div style={{ display: "grid", gap: 16 }}>
              <div className="kpi-strip">
                <div className="kpi-card">
                  <div className="kpi-label">{tx("Registered Servers", "Kayıtlı Sunucular")}</div>
                  <div className="kpi-value">{servers.length}</div>
                  <div className="kpi-meta">
                    {tx("Approved", "Onaylı")}: {approvedCount} • {tx("Connected", "Bağlı")}: {connectedCount}
                  </div>
                </div>
                <div className="kpi-card accent-lime">
                  <div className="kpi-label">{tx("Discovered Tools", "Keşfedilen Araçlar")}</div>
                  <div className="kpi-value">{tools.length}</div>
                  <div className="kpi-meta">
                    {tx("Enabled", "Etkin")}: {tools.filter((toolItem) => toolItem.is_enabled).length} • {tx("Revalidation Needed", "Yeniden Doğrulama Gerekli")}:{" "}
                    {tools.filter((toolItem) => toolItem.revalidation_required).length}
                  </div>
                </div>
                <div className="kpi-card accent-amber">
                  <div className="kpi-label">{tx("Pending Approvals", "Bekleyen Onaylar")}</div>
                  <div className="kpi-value">{pendingApprovalsCount}</div>
                  <div className="kpi-meta">{tx("Recent failures/denials", "Son hatalar/retler")}: {failedExecCount}</div>
                </div>
              </div>

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Server Health & Diagnostics", "Sunucu Sağlığı ve Tanılama")}</h2>
                {servers.length === 0 ? (
                  <EmptyState
                    title={tx("No MCP servers registered", "Kayıtlı MCP sunucusu yok")}
                    description={tx("Register a controlled local test server or an explicitly allowlisted HTTPS server in the Servers tab.", "Sunucular sekmesinden kontrollü yerel test sunucusu veya açıkça izin verilen bir HTTPS sunucusu kaydedin.")}
                  />
                ) : (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>{tx("Server", "Sunucu")}</th>
                          <th>{tx("Transport / Env", "Aktarım / Ortam")}</th>
                          <th>{tx("Status / Approval", "Durum / Onay")}</th>
                          <th>{tx("Health", "Sağlık")}</th>
                          <th>{tx("Last Connected / Error", "Son Bağlantı / Hata")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {servers.map((s) => (
                          <tr key={s.id}>
                            <td>
                              <strong>{s.name}</strong> (<code>{s.slug}</code>)
                            </td>
                            <td>
                              {s.transport_type} • <ModeBadge mode={s.environment_mode} />
                            </td>
                            <td>
                              {s.status} / {s.approval_status}
                            </td>
                            <td>{s.health_status}</td>
                            <td style={{ fontSize: 12 }}>
                              {s.last_error_summary
                                ? `${tx("Error", "Hata")}: ${s.last_error_summary}`
                                : s.last_connected_at ?? tx("Not connected yet", "Henüz bağlanmadı")}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          )}

          {tab === "servers" && (
            <div style={{ display: "grid", gap: 16 }}>
              {hasPermission("mcp:servers:register") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Register MCP Server", "MCP Sunucusu Kaydet")}</h2>
                  <form
                    onSubmit={(e) => void handleRegisterServer(e)}
                    style={{ display: "grid", gap: 10 }}
                  >
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      <input
                        className="input"
                        placeholder={tx("Server name", "Sunucu adı")}
                        value={srvName}
                        onChange={(e) => setSrvName(e.target.value)}
                        required
                      />
                      <input
                        className="input"
                        placeholder={tx("slug (e.g. local-governance-mcp)", "kısa ad (örn. local-governance-mcp)")}
                        value={srvSlug}
                        onChange={(e) => setSrvSlug(e.target.value)}
                        required
                      />
                    </div>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      <select
                        className="select"
                        value={srvTransport}
                        onChange={(e) => setSrvTransport(e.target.value as MCPTransportType)}
                      >
                        <option value="LOCAL_IN_MEMORY_TEST">
                          {tx("LOCAL_IN_MEMORY_TEST (Local Protocol Test Fixture)", "LOCAL_IN_MEMORY_TEST (Yerel Protokol Test Fikstürü)")}
                        </option>
                        <option value="STREAMABLE_HTTP">
                          {tx("STREAMABLE_HTTP (HTTPS + Host Allowlist)", "STREAMABLE_HTTP (HTTPS + Alan Adı İzin Listesi)")}
                        </option>
                        <option value="STDIO">{tx("STDIO (Disabled by Default)", "STDIO (Varsayılan Olarak Kapalı)")}</option>
                      </select>
                      <select
                        className="select"
                        value={srvEnv}
                        onChange={(e) => setSrvEnv(e.target.value as ExecutionMode)}
                      >
                        <option value="LOCAL">{tx("Environment: LOCAL", "Ortam: LOCAL")}</option>
                        <option value="SIMULATION">{tx("Environment: SIMULATION", "Ortam: SIMULATION")}</option>
                        <option value="SANDBOX">{tx("Environment: SANDBOX", "Ortam: SANDBOX")}</option>
                        <option value="LIVE">{tx("Environment: LIVE", "Ortam: LIVE")}</option>
                      </select>
                    </div>
                    {srvTransport !== "LOCAL_IN_MEMORY_TEST" && (
                      <input
                        className="input"
                        placeholder={
                          srvTransport === "STREAMABLE_HTTP"
                            ? "https://allowlisted-mcp.example.com/mcp"
                            : tx("Absolute allowlisted executable path", "İzin verilen tam çalıştırılabilir dosya yolu")
                        }
                        value={srvUrl}
                        onChange={(e) => setSrvUrl(e.target.value)}
                        required
                      />
                    )}
                    <input
                      className="input"
                      placeholder={tx("Description & business boundary", "Açıklama ve iş kapsamı")}
                      value={srvDesc}
                      onChange={(e) => setSrvDesc(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary">
                      {tx("Register Server (Starts Untrusted / DRAFT)", "Sunucuyu Kaydet (Güvenilmeyen / TASLAK Başlar)")}
                    </button>
                  </form>
                </section>
              )}

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Server Lifecycle Controls", "Sunucu Yaşam Döngüsü Kontrolleri")}</h2>
                {servers.length === 0 ? (
                  <EmptyState
                    title={tx("No servers registered yet", "Henüz kayıtlı sunucu yok")}
                    description={tx("Create a server registration above; newly registered servers remain untrusted until approved.", "Yukarıdan sunucu kaydı oluşturun; yeni sunucular onaylanana kadar güvenilmeyen durumda kalır.")}
                  />
                ) : (
                  <div style={{ display: "grid", gap: 10 }}>
                    {servers.map((s) => (
                      <div
                        key={s.id}
                        style={{
                          padding: 12,
                          border: "1px solid var(--border)",
                          borderRadius: "var(--radius-sm)",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                          <strong>
                            {s.name} (<code>{s.slug}</code>) • {s.status} ({s.approval_status})
                          </strong>
                          <span className="badge badge-neutral">{tx("Trust", "Güven")}: {s.trust_classification}</span>
                        </div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                          {s.transport_type} | {s.environment_mode} | {tx("Resources", "Kaynaklar")}:{" "}
                          {s.discovered_resources.length} | {tx("Prompts", "İstemler")}: {s.discovered_prompts.length}
                        </div>
                        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
                          {hasPermission("mcp:servers:configure") && s.status === "DRAFT" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleServerAction(s.id, "submit-review")}
                            >
                              {tx("Submit for Review", "İncelemeye Gönder")}
                            </button>
                          )}
                          {hasPermission("mcp:servers:approve") && s.approval_status !== "APPROVED" && (
                            <>
                              <button
                                type="button"
                                className="btn btn-primary"
                                onClick={() => void handleServerAction(s.id, "approve")}
                              >
                                {tx("Approve Server", "Sunucuyu Onayla")}
                              </button>
                              <button
                                type="button"
                                className="btn btn-danger"
                                onClick={() => void handleServerAction(s.id, "reject")}
                              >
                                {tx("Reject", "Reddet")}
                              </button>
                            </>
                          )}
                          {hasPermission("mcp:tools:discover") &&
                            s.approval_status === "APPROVED" &&
                            s.status !== "DISABLED" && (
                              <button
                                type="button"
                                className="btn btn-primary"
                                onClick={() => void handleServerAction(s.id, "discover")}
                              >
                                {tx("Discover Tools", "Araçları Keşfet")}
                              </button>
                            )}
                          {hasPermission("mcp:servers:disable") && s.status !== "DISABLED" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleServerAction(s.id, "disable")}
                            >
                              {tx("Disable", "Devre Dışı Bırak")}
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          )}

          {tab === "tools" && (
            <div style={{ display: "grid", gap: 16 }}>
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Discovered Tool Registry", "Keşfedilen Araç Kaydı")}</h2>
                {tools.length === 0 ? (
                  <EmptyState
                    title={tx("No discovered MCP tools", "Keşfedilen MCP aracı yok")}
                    description={tx("Approve a server and run Discover Tools to inspect schemas and risk classifications.", "Şemaları ve risk sınıflarını incelemek için bir sunucuyu onaylayıp Araçları Keşfet'i çalıştırın.")}
                  />
                ) : (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>{tx("Namespaced Tool", "Ad Alanlı Araç")}</th>
                          <th>{tx("Risk Class", "Risk Sınıfı")}</th>
                          <th>{tx("Approval", "Onay")}</th>
                          <th>{tx("Schema Fingerprint", "Şema Parmak İzi")}</th>
                          <th>{tx("State", "Durum")}</th>
                          <th>{t("common.actions")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {tools.map((toolItem) => (
                          <tr key={toolItem.id}>
                            <td>
                              <code>{toolItem.namespaced_name}</code>
                              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                                {toolItem.description}
                              </div>
                              {toolItem.description_has_injection_signal && (
                                <span className="badge badge-warning">
                                  {tx("Untrusted Injection Pattern Flagged", "Güvenilmeyen Enjeksiyon Örüntüsü İşaretlendi")}
                                </span>
                              )}
                            </td>
                            <td>
                              <span className="badge badge-neutral">{toolItem.risk_class}</span>
                            </td>
                            <td>{toolItem.requires_approval ? tx("Required", "Zorunlu") : tx("Policy", "Politika")}</td>
                            <td style={{ fontSize: 11 }}>
                              <code>{toolItem.schema_fingerprint.slice(0, 12)}</code>
                              {toolItem.revalidation_required && (
                                <div style={{ color: "#fda4af" }}>{tx("Revalidation Required", "Yeniden Doğrulama Gerekli")}</div>
                              )}
                            </td>
                            <td>{toolItem.is_enabled ? "ENABLED" : "DISABLED"}</td>
                            <td>
                              {hasPermission("mcp:policies:manage") && (
                                <button
                                  type="button"
                                  className="btn"
                                  onClick={() => void handleToggleTool(toolItem)}
                                >
                                  {toolItem.is_enabled ? tx("Disable", "Devre Dışı") : tx("Approve Schema & Enable", "Şemayı Onayla ve Etkinleştir")}
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              {hasPermission("mcp:tools:execute") && tools.length > 0 && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Controlled Tool Execution", "Kontrollü Araç Çalıştırma")}</h2>
                  <form
                    onSubmit={(e) => void handleExecuteTool(e)}
                    style={{ display: "grid", gap: 10 }}
                  >
                    <select
                      className="select"
                      value={execToolId}
                      onChange={(e) => setExecToolId(e.target.value)}
                      required
                    >
                      <option value="">{tx("Select discovered tool...", "Keşfedilen araç seçin...")}</option>
                      {tools.map((toolItem) => (
                        <option key={toolItem.id} value={toolItem.id}>
                          {toolItem.namespaced_name} ({toolItem.risk_class} • {toolItem.is_enabled ? "ENABLED" : "DISABLED"})
                        </option>
                      ))}
                    </select>
                    <textarea
                      className="input mono"
                      rows={3}
                      value={execArgsJson}
                      onChange={(e) => setExecArgsJson(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary" disabled={!execToolId}>
                      {tx("Execute Through Policy Engine", "Politika Motoru Üzerinden Çalıştır")}
                    </button>
                  </form>
                </section>
              )}
            </div>
          )}

          {tab === "history" && (
            <div style={{ display: "grid", gap: 16 }}>
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Bound Approval Requests", "Bağlı Onay Talepleri")}</h2>
                {approvals.length === 0 ? (
                  <EmptyState
                    title={tx("No approval requests", "Onay talebi yok")}
                    description={tx("Sensitive-write and external-communication MCP tool calls create single-use bound approvals here.", "Hassas yazma ve harici iletişim MCP araç çağrıları burada tek kullanımlık bağlı onaylar oluşturur.")}
                  />
                ) : (
                  <div style={{ display: "grid", gap: 10 }}>
                    {approvals.map((a) => (
                      <div
                        key={a.id}
                        style={{
                          padding: 10,
                          border: "1px solid var(--border)",
                          borderRadius: "var(--radius-sm)",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <strong>{a.action_summary}</strong>
                          <span className="badge badge-neutral">{a.status}</span>
                        </div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                          {tx("Args Hash", "Argüman Özeti")}: <code>{a.arguments_sha256.slice(0, 12)}</code> • {tx("Schema", "Şema")}:{" "}
                          <code>{a.schema_fingerprint.slice(0, 12)}</code>
                        </div>
                        {a.status === "PENDING" && hasPermission("mcp:approvals:decide") && (
                          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                            <button
                              type="button"
                              className="btn btn-primary"
                              onClick={() => void handleDecideApproval(a.id, "APPROVE")}
                            >
                              {tx("Approve (Single-Use)", "Onayla (Tek Kullanımlık)")}
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger"
                              onClick={() => void handleDecideApproval(a.id, "REJECT")}
                            >
                              {tx("Reject", "Reddet")}
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("MCP Execution History", "MCP Çalıştırma Geçmişi")}</h2>
                {executions.length === 0 ? (
                  <EmptyState
                    title={tx("No MCP executions recorded", "Kayıtlı MCP çalıştırması yok")}
                    description={tx("Authorized or policy-blocked MCP tool invocations will appear here with full audit traceability.", "Yetkili veya politika tarafından engellenen MCP araç çağrıları tam denetim izlenebilirliği ile burada görünür.")}
                  />
                ) : (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>{tx("Tool", "Araç")}</th>
                          <th>{tx("Decision", "Karar")}</th>
                          <th>{t("common.status")}</th>
                          <th>{tx("Duration", "Süre")}</th>
                          <th>{t("common.details")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {executions.map((ex) => (
                          <tr key={ex.id}>
                            <td>
                              <code>{ex.namespaced_tool_name}</code>
                            </td>
                            <td>{ex.policy_decision}</td>
                            <td>{ex.status}</td>
                            <td className="mono">{ex.duration_ms}ms</td>
                            <td style={{ fontSize: 12 }}>
                              {ex.error_message || JSON.stringify(ex.result_summary).slice(0, 140)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          )}

          {tab === "exposure" && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>
                {tx(
                  "NEXORA Outbound MCP Server Exposure (Allowlisted Read-Only)",
                  "NEXORA Giden MCP Sunucusu Dışa Açılımı (İzin Listeli Salt Okunur)"
                )}
              </h2>
              <p style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 0 }}>
                {tx(
                  "Only explicitly allowlisted read-only NEXORA capabilities may be exposed through NEXORA's MCP server in LOCAL_ONLY mode. Secrets Vault, raw database access, unrestricted audit data, shell, and unapproved writes can never be exposed.",
                  "Yalnızca açıkça izin listesine alınan salt okunur NEXORA yetenekleri LOCAL_ONLY modunda dışa açılabilir. Gizli Kasa, ham veritabanı erişimi, sınırsız denetim verisi, kabuk ve onaysız yazmalar asla dışa açılamaz."
                )}
              </p>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{tx("Exposed Tool", "Açılan Araç")}</th>
                      <th>{tx("Risk / Permission", "Risk / İzin")}</th>
                      <th>{t("common.mode")}</th>
                      <th>{tx("State", "Durum")}</th>
                      <th>{t("common.actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {exposures.map((pol) => (
                      <tr key={pol.capability_key}>
                        <td>
                          <code>{pol.exposed_tool_name}</code>
                          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                            {pol.description}
                          </div>
                        </td>
                        <td style={{ fontSize: 12 }}>
                          {pol.risk_class} • <code>{pol.required_permission}</code>
                        </td>
                        <td>
                          <ModeBadge mode={pol.exposure_mode} />
                        </td>
                        <td>{pol.is_enabled ? "EXPOSED (LOCAL)" : "DISABLED"}</td>
                        <td>
                          {hasPermission("mcp:exposure:manage") && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleToggleExposure(pol)}
                            >
                              {pol.is_enabled ? tx("Disable Exposure", "Açılımı Kapat") : tx("Enable (LOCAL_ONLY)", "Etkinleştir (LOCAL_ONLY)")}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
