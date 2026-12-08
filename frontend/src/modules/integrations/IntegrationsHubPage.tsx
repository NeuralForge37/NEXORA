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
  APIConnector,
  ExecutionMode,
  VaultSecretMeta,
  WebhookDelivery,
  WebhookEndpoint,
} from "../../shared/types/api";

export function IntegrationsHubPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [connectors, setConnectors] = useState<APIConnector[]>([]);
  const [webhooks, setWebhooks] = useState<WebhookEndpoint[]>([]);
  const [deliveries, setDeliveries] = useState<WebhookDelivery[]>([]);
  const [vaultSecrets, setVaultSecrets] = useState<VaultSecretMeta[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Connector form
  const [cName, setCName] = useState("");
  const [cSlug, setCSlug] = useState("");
  const [cUrl, setCUrl] = useState("");
  const [cAuthType, setCAuthType] = useState<"NONE" | "API_KEY_VAULT" | "BEARER_VAULT">("NONE");
  const [cSecretId, setCSecretId] = useState("");
  const [cEnv, setCEnv] = useState<ExecutionMode>("LOCAL");

  // Webhook form
  const [wDir, setWDir] = useState<"INBOUND" | "OUTBOUND">("INBOUND");
  const [wName, setWName] = useState("");
  const [wSlug, setWSlug] = useState("");
  const [wTargetUrl, setWTargetUrl] = useState("");
  const [wSecretId, setWSecretId] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const promises: Array<Promise<unknown>> = [];
      if (hasPermission("connectors:read")) {
        promises.push(
          apiRequest<APIConnector[]>("/integrations/connectors").then((r) => setConnectors(r.data))
        );
      }
      if (hasPermission("webhooks:history:read")) {
        promises.push(
          apiRequest<WebhookEndpoint[]>("/integrations/webhooks").then((r) => setWebhooks(r.data)),
          apiRequest<WebhookDelivery[]>("/integrations/webhooks/deliveries?limit=25").then((r) =>
            setDeliveries(r.data)
          )
        );
      }
      if (hasPermission("vault:read_meta")) {
        promises.push(
          apiRequest<VaultSecretMeta[]>("/vault/secrets").then((r) => setVaultSecrets(r.data))
        );
      }
      await Promise.all(promises);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load API & Webhook Hub.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateConnector(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/integrations/connectors", {
        method: "POST",
        body: JSON.stringify({
          name: cName,
          slug: cSlug,
          base_url: cUrl,
          auth_type: cAuthType,
          vault_secret_id: cAuthType === "NONE" ? null : cSecretId || null,
          environment_mode: cEnv,
          workspace_id: activeWorkspace?.id ?? null,
          allowed_methods: ["GET", "POST"],
        }),
      });
      setNotice(`Registered API connector "${cName}".`);
      setCName("");
      setCSlug("");
      setCUrl("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Connector registration failed.");
    }
  }

  async function handleDisableConnector(id: string) {
    setError(null);
    try {
      await apiRequest(`/integrations/connectors/${id}/disable`, { method: "POST" });
      setNotice("Connector disabled.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Disable failed.");
    }
  }

  async function handleCreateWebhook(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/integrations/webhooks", {
        method: "POST",
        body: JSON.stringify({
          direction: wDir,
          name: wName,
          slug: wSlug,
          target_url: wDir === "OUTBOUND" ? wTargetUrl : null,
          vault_secret_id: wSecretId,
          workspace_id: activeWorkspace?.id ?? null,
          environment_mode: "LOCAL",
        }),
      });
      setNotice(`Registered ${wDir} HMAC-SHA256 webhook "${wName}".`);
      setWName("");
      setWSlug("");
      setWTargetUrl("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Webhook registration failed.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>API &amp; Webhook Integration Hub</h1>
          <p className="page-subtitle">
            Vault-authenticated REST connectors with SSRF/TLS defenses and HMAC-SHA256 signed webhooks with replay and idempotency protection. Stored secret values are never exposed.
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

      {loading ? (
        <LoadingState label="Loading connectors and webhooks..." />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="grid-cards">
            {hasPermission("connectors:write") && (
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Register API Connector</h2>
                <form
                  onSubmit={(e) => void handleCreateConnector(e)}
                  style={{ display: "grid", gap: 8 }}
                >
                  <input
                    className="input"
                    placeholder="Connector name"
                    value={cName}
                    onChange={(e) => setCName(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder="slug (e.g. erp-orders-api)"
                    value={cSlug}
                    onChange={(e) => setCSlug(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder="https://allowlisted-api.example.com"
                    value={cUrl}
                    onChange={(e) => setCUrl(e.target.value)}
                    required
                  />
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <select
                      className="select"
                      value={cAuthType}
                      onChange={(e) =>
                        setCAuthType(e.target.value as "NONE" | "API_KEY_VAULT" | "BEARER_VAULT")
                      }
                    >
                      <option value="NONE">Auth: NONE</option>
                      <option value="API_KEY_VAULT">Auth: API_KEY_VAULT</option>
                      <option value="BEARER_VAULT">Auth: BEARER_VAULT</option>
                    </select>
                    <select
                      className="select"
                      value={cEnv}
                      onChange={(e) => setCEnv(e.target.value as ExecutionMode)}
                    >
                      <option value="LOCAL">Env: LOCAL</option>
                      <option value="SANDBOX">Env: SANDBOX</option>
                      <option value="LIVE">Env: LIVE</option>
                    </select>
                  </div>
                  {cAuthType !== "NONE" && (
                    <select
                      className="select"
                      value={cSecretId}
                      onChange={(e) => setCSecretId(e.target.value)}
                      required
                    >
                      <option value="">Select Vault Secret...</option>
                      {vaultSecrets.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.provider})
                        </option>
                      ))}
                    </select>
                  )}
                  <button type="submit" className="btn btn-primary">
                    Register Connector
                  </button>
                </form>
              </section>
            )}

            {hasPermission("webhooks:manage") && (
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Register Signed Webhook</h2>
                <form
                  onSubmit={(e) => void handleCreateWebhook(e)}
                  style={{ display: "grid", gap: 8 }}
                >
                  <select
                    className="select"
                    value={wDir}
                    onChange={(e) => setWDir(e.target.value as "INBOUND" | "OUTBOUND")}
                  >
                    <option value="INBOUND">Direction: INBOUND (Receive Signed Events)</option>
                    <option value="OUTBOUND">Direction: OUTBOUND (Dispatch Signed Events)</option>
                  </select>
                  <input
                    className="input"
                    placeholder="Webhook name"
                    value={wName}
                    onChange={(e) => setWName(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder="slug (e.g. billing-events-hook)"
                    value={wSlug}
                    onChange={(e) => setWSlug(e.target.value)}
                    required
                  />
                  {wDir === "OUTBOUND" && (
                    <input
                      className="input"
                      placeholder="https://allowlisted-receiver.example.com/hook"
                      value={wTargetUrl}
                      onChange={(e) => setWTargetUrl(e.target.value)}
                      required
                    />
                  )}
                  <select
                    className="select"
                    value={wSecretId}
                    onChange={(e) => setWSecretId(e.target.value)}
                    required
                  >
                    <option value="">Select Vault HMAC Signing Secret...</option>
                    {vaultSecrets.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.masked_preview})
                      </option>
                    ))}
                  </select>
                  <button type="submit" className="btn btn-primary">
                    Register Webhook
                  </button>
                </form>
              </section>
            )}
          </div>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>API Connectors ({connectors.length})</h2>
            {connectors.length === 0 ? (
              <EmptyState
                title="No API connectors registered"
                description="Register an authorized REST connector above to connect external company APIs."
              />
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>Connector</th>
                    <th>Base URL</th>
                    <th>Auth / Env</th>
                    <th>Status / Health</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {connectors.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <strong>{c.name}</strong> (<code>{c.slug}</code>)
                      </td>
                      <td style={{ fontSize: 12 }}>{c.base_url}</td>
                      <td>
                        {c.auth_type} • <ModeBadge mode={c.environment_mode} />
                      </td>
                      <td>
                        {c.status} / {c.health_status}
                      </td>
                      <td>
                        {hasPermission("connectors:disable") && c.status === "ENABLED" && (
                          <button
                            type="button"
                            className="btn"
                            onClick={() => void handleDisableConnector(c.id)}
                          >
                            Disable
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>
              Webhooks ({webhooks.length}) &amp; Recent Deliveries ({deliveries.length})
            </h2>
            {webhooks.length === 0 ? (
              <EmptyState
                title="No webhooks registered"
                description="Register a Vault-backed HMAC-SHA256 webhook above."
              />
            ) : (
              <table className="table" style={{ marginBottom: 14 }}>
                <thead>
                  <tr>
                    <th>Webhook</th>
                    <th>Direction</th>
                    <th>HMAC Signing</th>
                    <th>Endpoint / Target</th>
                  </tr>
                </thead>
                <tbody>
                  {webhooks.map((w) => (
                    <tr key={w.id}>
                      <td>
                        <strong>{w.name}</strong> (<code>{w.slug}</code>)
                      </td>
                      <td>{w.direction}</td>
                      <td>{w.signature_configured ? "HMAC-SHA256 (Vault)" : "Unconfigured"}</td>
                      <td style={{ fontSize: 12 }}>{w.inbound_path || w.target_url}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {deliveries.length > 0 && (
              <table className="table">
                <thead>
                  <tr>
                    <th>Event</th>
                    <th>Direction</th>
                    <th>Status</th>
                    <th>Idempotency Key</th>
                    <th>Sig / Attempts</th>
                  </tr>
                </thead>
                <tbody>
                  {deliveries.map((d) => (
                    <tr key={d.id}>
                      <td>{d.event_type}</td>
                      <td>{d.direction}</td>
                      <td>
                        <span className="badge badge-neutral">{d.status}</span>
                      </td>
                      <td style={{ fontSize: 12 }}>{d.idempotency_key ?? "-"}</td>
                      <td style={{ fontSize: 12 }}>
                        {d.signature_valid ? "Valid" : "Rejected"} • {d.attempt_count}x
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
