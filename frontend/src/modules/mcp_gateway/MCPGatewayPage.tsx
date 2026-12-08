import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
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
      setError(err instanceof ApiError ? err.message : "Failed to load MCP Gateway state.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission]);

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
          <h1>MCP Gateway &amp; Tool Governance</h1>
          <p className="page-subtitle">
            Discover, govern, and execute authorized MCP tools with strict SSRF/stdio defenses, 6-tier risk policies, schema-drift revalidation, and single-use human approvals. Local test servers do not represent remote LIVE connectivity.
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
            ["dashboard", "Dashboard"],
            ["servers", `Servers (${servers.length})`],
            ["tools", `Tool Registry (${tools.length})`],
            ["history", `Executions & Approvals (${executions.length})`],
            ["exposure", `Outbound Exposure (${exposures.filter((e) => e.is_enabled).length})`],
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
        <LoadingState label="Loading MCP Gateway state..." />
      ) : (
        <>
          {tab === "dashboard" && (
            <div style={{ display: "grid", gap: 16 }}>
              <div className="grid-cards">
                <div className="card">
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Registered Servers</div>
                  <div style={{ fontSize: 28, fontWeight: 700 }}>{servers.length}</div>
                  <div style={{ fontSize: 12 }}>
                    Approved: {approvedCount} • Connected: {connectedCount}
                  </div>
                </div>
                <div className="card">
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Discovered Tools</div>
                  <div style={{ fontSize: 28, fontWeight: 700 }}>{tools.length}</div>
                  <div style={{ fontSize: 12 }}>
                    Enabled: {tools.filter((t) => t.is_enabled).length} • Revalidation Needed:{" "}
                    {tools.filter((t) => t.revalidation_required).length}
                  </div>
                </div>
                <div className="card">
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Pending Approvals</div>
                  <div style={{ fontSize: 28, fontWeight: 700 }}>{pendingApprovalsCount}</div>
                  <div style={{ fontSize: 12 }}>Recent failures/denials: {failedExecCount}</div>
                </div>
              </div>

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Server Health &amp; Diagnostics</h2>
                {servers.length === 0 ? (
                  <EmptyState
                    title="No MCP servers registered"
                    description="Register a controlled local test server or an explicitly allowlisted HTTPS server in the Servers tab."
                  />
                ) : (
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Server</th>
                        <th>Transport / Env</th>
                        <th>Status / Approval</th>
                        <th>Health</th>
                        <th>Last Connected / Error</th>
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
                              ? `Error: ${s.last_error_summary}`
                              : s.last_connected_at ?? "Not connected yet"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            </div>
          )}

          {tab === "servers" && (
            <div style={{ display: "grid", gap: 16 }}>
              {hasPermission("mcp:servers:register") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 17 }}>Register MCP Server</h2>
                  <form
                    onSubmit={(e) => void handleRegisterServer(e)}
                    style={{ display: "grid", gap: 10 }}
                  >
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      <input
                        className="input"
                        placeholder="Server name"
                        value={srvName}
                        onChange={(e) => setSrvName(e.target.value)}
                        required
                      />
                      <input
                        className="input"
                        placeholder="slug (e.g. local-governance-mcp)"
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
                          LOCAL_IN_MEMORY_TEST (Local Protocol Test Fixture)
                        </option>
                        <option value="STREAMABLE_HTTP">
                          STREAMABLE_HTTP (HTTPS + Host Allowlist)
                        </option>
                        <option value="STDIO">STDIO (Disabled by Default)</option>
                      </select>
                      <select
                        className="select"
                        value={srvEnv}
                        onChange={(e) => setSrvEnv(e.target.value as ExecutionMode)}
                      >
                        <option value="LOCAL">Environment: LOCAL</option>
                        <option value="SIMULATION">Environment: SIMULATION</option>
                        <option value="SANDBOX">Environment: SANDBOX</option>
                        <option value="LIVE">Environment: LIVE</option>
                      </select>
                    </div>
                    {srvTransport !== "LOCAL_IN_MEMORY_TEST" && (
                      <input
                        className="input"
                        placeholder={
                          srvTransport === "STREAMABLE_HTTP"
                            ? "https://allowlisted-mcp.example.com/mcp"
                            : "Absolute allowlisted executable path"
                        }
                        value={srvUrl}
                        onChange={(e) => setSrvUrl(e.target.value)}
                        required
                      />
                    )}
                    <input
                      className="input"
                      placeholder="Description & business boundary"
                      value={srvDesc}
                      onChange={(e) => setSrvDesc(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary">
                      Register Server (Starts Untrusted / DRAFT)
                    </button>
                  </form>
                </section>
              )}

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Server Lifecycle Controls</h2>
                {servers.length === 0 ? (
                  <EmptyState
                    title="No servers registered yet"
                    description="Create a server registration above; newly registered servers remain untrusted until approved."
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
                          <span className="badge badge-neutral">Trust: {s.trust_classification}</span>
                        </div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                          {s.transport_type} | {s.environment_mode} | Resources:{" "}
                          {s.discovered_resources.length} | Prompts: {s.discovered_prompts.length}
                        </div>
                        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
                          {hasPermission("mcp:servers:configure") && s.status === "DRAFT" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleServerAction(s.id, "submit-review")}
                            >
                              Submit for Review
                            </button>
                          )}
                          {hasPermission("mcp:servers:approve") && s.approval_status !== "APPROVED" && (
                            <>
                              <button
                                type="button"
                                className="btn btn-primary"
                                onClick={() => void handleServerAction(s.id, "approve")}
                              >
                                Approve Server
                              </button>
                              <button
                                type="button"
                                className="btn"
                                onClick={() => void handleServerAction(s.id, "reject")}
                              >
                                Reject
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
                                Discover Tools
                              </button>
                            )}
                          {hasPermission("mcp:servers:disable") && s.status !== "DISABLED" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleServerAction(s.id, "disable")}
                            >
                              Disable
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
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Discovered Tool Registry</h2>
                {tools.length === 0 ? (
                  <EmptyState
                    title="No discovered MCP tools"
                    description="Approve a server and run Discover Tools to inspect schemas and risk classifications."
                  />
                ) : (
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Namespaced Tool</th>
                        <th>Risk Class</th>
                        <th>Approval</th>
                        <th>Schema Fingerprint</th>
                        <th>State</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tools.map((t) => (
                        <tr key={t.id}>
                          <td>
                            <code>{t.namespaced_name}</code>
                            <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                              {t.description}
                            </div>
                            {t.description_has_injection_signal && (
                              <span className="badge badge-warning">
                                Untrusted Injection Pattern Flagged
                              </span>
                            )}
                          </td>
                          <td>
                            <span className="badge badge-neutral">{t.risk_class}</span>
                          </td>
                          <td>{t.requires_approval ? "Required" : "Policy"}</td>
                          <td style={{ fontSize: 11 }}>
                            <code>{t.schema_fingerprint.slice(0, 12)}</code>
                            {t.revalidation_required && (
                              <div style={{ color: "#b91c1c" }}>Revalidation Required</div>
                            )}
                          </td>
                          <td>{t.is_enabled ? "ENABLED" : "DISABLED"}</td>
                          <td>
                            {hasPermission("mcp:policies:manage") && (
                              <button
                                type="button"
                                className="btn"
                                onClick={() => void handleToggleTool(t)}
                              >
                                {t.is_enabled ? "Disable" : "Approve Schema & Enable"}
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>

              {hasPermission("mcp:tools:execute") && tools.length > 0 && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 17 }}>Controlled Tool Execution</h2>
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
                      <option value="">Select discovered tool...</option>
                      {tools.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.namespaced_name} ({t.risk_class} • {t.is_enabled ? "ENABLED" : "DISABLED"})
                        </option>
                      ))}
                    </select>
                    <textarea
                      className="input"
                      rows={3}
                      value={execArgsJson}
                      onChange={(e) => setExecArgsJson(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary" disabled={!execToolId}>
                      Execute Through Policy Engine
                    </button>
                  </form>
                </section>
              )}
            </div>
          )}

          {tab === "history" && (
            <div style={{ display: "grid", gap: 16 }}>
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Bound Approval Requests</h2>
                {approvals.length === 0 ? (
                  <EmptyState
                    title="No approval requests"
                    description="Sensitive-write and external-communication MCP tool calls create single-use bound approvals here."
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
                          Args Hash: <code>{a.arguments_sha256.slice(0, 12)}</code> • Schema:{" "}
                          <code>{a.schema_fingerprint.slice(0, 12)}</code>
                        </div>
                        {a.status === "PENDING" && hasPermission("mcp:approvals:decide") && (
                          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                            <button
                              type="button"
                              className="btn btn-primary"
                              onClick={() => void handleDecideApproval(a.id, "APPROVE")}
                            >
                              Approve (Single-Use)
                            </button>
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleDecideApproval(a.id, "REJECT")}
                            >
                              Reject
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>MCP Execution History</h2>
                {executions.length === 0 ? (
                  <EmptyState
                    title="No MCP executions recorded"
                    description="Authorized or policy-blocked MCP tool invocations will appear here with full audit traceability."
                  />
                ) : (
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Tool</th>
                        <th>Decision</th>
                        <th>Status</th>
                        <th>Duration</th>
                        <th>Details</th>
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
                          <td>{ex.duration_ms}ms</td>
                          <td style={{ fontSize: 12 }}>
                            {ex.error_message || JSON.stringify(ex.result_summary).slice(0, 140)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            </div>
          )}

          {tab === "exposure" && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>
                NEXORA Outbound MCP Server Exposure (Allowlisted Read-Only)
              </h2>
              <p style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 0 }}>
                Only explicitly allowlisted read-only NEXORA capabilities may be exposed through NEXORA&apos;s MCP server in <strong>LOCAL_ONLY</strong> mode. Secrets Vault, raw database access, unrestricted audit data, shell, and unapproved writes can never be exposed.
              </p>
              <table className="table">
                <thead>
                  <tr>
                    <th>Exposed Tool</th>
                    <th>Risk / Permission</th>
                    <th>Mode</th>
                    <th>State</th>
                    <th>Action</th>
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
                            {pol.is_enabled ? "Disable Exposure" : "Enable (LOCAL_ONLY)"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </>
      )}
    </>
  );
}
