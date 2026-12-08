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
  MarketplaceEntry,
  ProviderConnection,
} from "../../shared/types/api";

export function MarketplacePage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [catalog, setCatalog] = useState<MarketplaceEntry[]>([]);
  const [providers, setProviders] = useState<ProviderConnection[]>([]);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Register automation provider form
  const [provKey, setProvKey] = useState<"n8n" | "make" | "zapier">("n8n");
  const [provName, setProvName] = useState("");
  const [provSlug, setProvSlug] = useState("");
  const [provEnv, setProvEnv] = useState<ExecutionMode>("SIMULATION");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams();
      if (categoryFilter) qs.set("category", categoryFilter);
      if (search.trim()) qs.set("search", search.trim());
      const suffix = qs.toString() ? `?${qs.toString()}` : "";
      const [catRes, provRes] = await Promise.all([
        apiRequest<MarketplaceEntry[]>(`/marketplace/catalog${suffix}`),
        apiRequest<ProviderConnection[]>("/marketplace/providers"),
      ]);
      setCatalog(catRes.data);
      setProviders(provRes.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Integration Marketplace.");
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, search]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleRegisterProvider(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/marketplace/providers", {
        method: "POST",
        body: JSON.stringify({
          provider_key: provKey,
          name: provName,
          slug: provSlug,
          workspace_id: activeWorkspace?.id ?? null,
          environment_mode: provEnv,
          config: {},
        }),
      });
      setNotice(`Registered ${provKey} adapter "${provName}" in DRAFT state.`);
      setProvName("");
      setProvSlug("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Provider registration failed.");
    }
  }

  async function handleProviderAction(
    id: string,
    action: "approve" | "disable" | "health" | "trigger"
  ) {
    setError(null);
    setNotice(null);
    try {
      const body =
        action === "trigger"
          ? JSON.stringify({ workflow_ref: "demo-sync", payload: { source: "marketplace_ui" } })
          : undefined;
      const res = await apiRequest<Record<string, unknown>>(
        `/marketplace/providers/${id}/${action}`,
        { method: "POST", body }
      );
      setNotice(`Provider ${action} completed: ${JSON.stringify(res.data).slice(0, 140)}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Provider ${action} failed.`);
    }
  }

  const categories = Array.from(new Set(catalog.map((c) => c.category)));

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Integration Marketplace &amp; Automation Platforms</h1>
          <p className="page-subtitle">
            Honest catalog of implemented integrations, generic REST/Webhook adapters, and explicitly planned vendor connectors. Simulated adapters never report LIVE external execution.
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--accent)" }}>
          {notice}
        </div>
      )}

      <div className="card" style={{ marginBottom: 16, display: "flex", gap: 8, flexWrap: "wrap" }}>
        <input
          className="input"
          style={{ flex: 1, minWidth: 220 }}
          placeholder="Search integrations or business use cases..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className="select"
          style={{ width: "auto" }}
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
        >
          <option value="">All Categories</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading Integration Marketplace..." />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="grid-cards">
            {catalog.map((item) => (
              <section key={item.key} className="card">
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                  <span className="badge badge-neutral">{item.category}</span>
                  <span className="badge badge-neutral">{item.setup_status}</span>
                </div>
                <h2 style={{ fontSize: 16, margin: "10px 0 4px" }}>{item.name}</h2>
                <p style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 0 }}>
                  {item.business_problem}
                </p>
                <div style={{ fontSize: 12, marginBottom: 6 }}>
                  <strong>Status:</strong> {item.connection_status} •{" "}
                  <strong>Auth:</strong> {item.auth_method}
                </div>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 6 }}>
                  <strong>Limitations:</strong> {item.provider_limitations.join(" ")}
                </div>
                <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
                  Envs: {item.supported_environments.join(", ")} | Risk: {item.risk_class}
                </div>
              </section>
            ))}
          </div>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>
              Automation Platform Connections (n8n / Make / Zapier)
            </h2>
            {hasPermission("integrations:register") && (
              <form
                onSubmit={(e) => void handleRegisterProvider(e)}
                style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}
              >
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={provKey}
                  onChange={(e) => setProvKey(e.target.value as "n8n" | "make" | "zapier")}
                >
                  <option value="n8n">n8n (External SUL)</option>
                  <option value="make">Make (Webhook)</option>
                  <option value="zapier">Zapier (Catch Hook)</option>
                </select>
                <input
                  className="input"
                  style={{ width: 200 }}
                  placeholder="Connection name"
                  value={provName}
                  onChange={(e) => setProvName(e.target.value)}
                  required
                />
                <input
                  className="input"
                  style={{ width: 180 }}
                  placeholder="slug"
                  value={provSlug}
                  onChange={(e) => setProvSlug(e.target.value)}
                  required
                />
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={provEnv}
                  onChange={(e) => setProvEnv(e.target.value as ExecutionMode)}
                >
                  <option value="SIMULATION">SIMULATION</option>
                  <option value="LOCAL">LOCAL</option>
                </select>
                <button type="submit" className="btn btn-primary">
                  Register Provider
                </button>
              </form>
            )}

            {providers.length === 0 ? (
              <EmptyState
                title="No automation platform connections yet"
                description="Register an n8n, Make, or Zapier adapter in SIMULATION mode above to validate contracts without paid accounts."
              />
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>Provider</th>
                    <th>Env / Status</th>
                    <th>Health</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {providers.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <strong>{p.name}</strong> ({p.provider_key})
                      </td>
                      <td>
                        <ModeBadge mode={p.environment_mode} /> • {p.status} ({p.approval_status})
                      </td>
                      <td>{p.last_health_status}</td>
                      <td>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          {hasPermission("integrations:approve") && p.approval_status !== "APPROVED" && (
                            <button
                              type="button"
                              className="btn btn-primary"
                              onClick={() => void handleProviderAction(p.id, "approve")}
                            >
                              Approve
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn"
                            onClick={() => void handleProviderAction(p.id, "health")}
                          >
                            Health
                          </button>
                          {hasPermission("providers:manage") && p.approval_status === "APPROVED" && (
                            <button
                              type="button"
                              className="btn btn-primary"
                              onClick={() => void handleProviderAction(p.id, "trigger")}
                            >
                              Trigger
                            </button>
                          )}
                          {hasPermission("integrations:disable") && p.status !== "DISABLED" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleProviderAction(p.id, "disable")}
                            >
                              Disable
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>
      )}
    </>
  );
}
