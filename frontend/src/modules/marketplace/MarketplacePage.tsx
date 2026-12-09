import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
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
  MarketplaceEntry,
  ProviderConnection,
} from "../../shared/types/api";

export function MarketplacePage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { locale, t, tx } = useLocale();
  const isTr = locale === "tr";
  const [catalog, setCatalog] = useState<MarketplaceEntry[]>([]);
  const [providers, setProviders] = useState<ProviderConnection[]>([]);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reauthSecretById, setReauthSecretById] = useState<Record<string, string>>({});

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

  async function handleReauthorizeProvider(id: string) {
    const rawKey = (reauthSecretById[id] || "").trim();
    if (rawKey.length < 6) {
      setError(
        isTr
          ? "Yeniden yetkilendirme için en az 6 karakterli yeni bir API anahtarı/token girin."
          : "Enter a replacement API key/token (at least 6 characters) to reauthorize."
      );
      return;
    }
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/marketplace/providers/${id}/reauthorize`, {
        method: "POST",
        body: JSON.stringify({ api_credential: rawKey, reactivate: true }),
      });
      setReauthSecretById((prev) => ({ ...prev, [id]: "" }));
      setNotice(
        isTr
          ? "Sağlayıcı kimlik bilgisi AES-256-GCM Kasasında yenilendi."
          : "Provider credential rotated in AES-256-GCM Vault and marked pending health check."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Reauthorization failed.");
    }
  }

  async function handleDisconnectProvider(id: string) {
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/marketplace/providers/${id}?revoke_secret=true`, {
        method: "DELETE",
      });
      setNotice(
        isTr
          ? "Entegrasyon bağlantısı kesildi ve bağlı Kasa anahtarı iptal edildi."
          : "Integration disconnected and associated Vault secret revoked."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Disconnect failed.");
    }
  }

  const categories = Array.from(new Set(catalog.map((c) => c.category)));

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.marketplace.title")}</h1>
          <p className="page-subtitle">
            {t("page.marketplace.subtitle")}
          </p>
        </div>
        <ModeBadge mode="TESTED" />
      </div>

      {/* Honest SMB Channel Connection Directory */}
      <section className="card" style={{ marginBottom: 16 }}>
        <h2 style={{ marginTop: 0, fontSize: 16 }}>
          {tx("Business Channels & AI Connections — Honest Status", "İşletme Kanalları ve AI Bağlantıları — Gerçek Durum")}
        </h2>
        <div className="kpi-strip">
          <div className="kpi-card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong>WhatsApp Business</strong>
              <ModeBadge mode="SIMULATION" />
            </div>
            <p className="kpi-meta" style={{ margin: "6px 0 8px" }}>
              {tx("Local simulation tested. Connect Meta Cloud API tokens in Vault for live.", "Yerel simülasyon test edildi. Canlı için Kasa'ya Meta Cloud API ekleyin.")}
            </p>
            <Link to="/whatsapp" className="btn" style={{ fontSize: 12 }}>
              {tx("Open WhatsApp Hub", "WhatsApp Merkezini Aç")}
            </Link>
          </div>
          <div className="kpi-card accent-amber">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong>Telegram Bot</strong>
              <ModeBadge mode="NOT CONNECTED" />
            </div>
            <p className="kpi-meta" style={{ margin: "6px 0 8px" }}>
              {tx("Connect via an allowlisted HTTP Connector / Webhook in API & Webhooks.", "API ve Webhook ekranından izin listeli HTTP Bağlayıcısı ile bağlayın.")}
            </p>
            <Link to="/integrations" className="btn" style={{ fontSize: 12 }}>
              {tx("Configure API & Webhooks", "API ve Webhook Ayarla")}
            </Link>
          </div>
          <div className="kpi-card accent-magenta">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong>Gmail / Google Workspace</strong>
              <ModeBadge mode="NOT CONNECTED" />
            </div>
            <p className="kpi-meta" style={{ margin: "6px 0 8px" }}>
              {tx("Requires Google Cloud OAuth credentials for inbox triage & draft replies.", "Gelen kutusu sınıflandırma ve taslak yanıt için Google Cloud OAuth gerekir.")}
            </p>
            <Link to="/settings" className="btn" style={{ fontSize: 12 }}>
              {tx("Check System Settings", "Sistem Ayarlarını Kontrol Et")}
            </Link>
          </div>
          <div className="kpi-card accent-lime">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong>Gemini / OpenAI / Anthropic</strong>
              <ModeBadge mode="TESTED" />
            </div>
            <p className="kpi-meta" style={{ margin: "6px 0 8px" }}>
              {tx("Bring Your Own Key (BYOK) encrypted in AES-256-GCM Vault.", "Kendi API Anahtarınızı (BYOK) AES-256-GCM Kasasında güvenle bağlayın.")}
            </p>
            <Link to="/settings" className="btn" style={{ fontSize: 12 }}>
              {tx("Manage AI Keys", "AI Anahtarlarını Yönet")}
            </Link>
          </div>
        </div>
      </section>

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
          placeholder={
            isTr
              ? "Entegrasyon veya iş kullanım senaryosu ara..."
              : "Search integrations or business use cases..."
          }
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className="select"
          style={{ width: "auto" }}
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
        >
          <option value="">{isTr ? "Tüm Kategoriler" : "All Categories"}</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingState label={t("common.loading")} />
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
                  <strong>{t("common.status")}:</strong> {item.connection_status} •{" "}
                  <strong>{tx("Auth:", "Kimlik:")}</strong> {item.auth_method}
                </div>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 6 }}>
                  <strong>{tx("Limitations:", "Kısıtlamalar:")}</strong> {item.provider_limitations.join(" ")}
                </div>
                <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
                  {tx("Envs", "Ortamlar")}: {item.supported_environments.join(", ")} | {tx("Risk", "Risk")}: {item.risk_class}
                </div>
              </section>
            ))}
          </div>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>
              {tx(
                "Automation Platform Connections (n8n / Make / Zapier)",
                "Otomasyon Platformu Bağlantıları (n8n / Make / Zapier)"
              )}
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
                  placeholder={tx("Connection name", "Bağlantı adı")}
                  value={provName}
                  onChange={(e) => setProvName(e.target.value)}
                  required
                />
                <input
                  className="input"
                  style={{ width: 180 }}
                  placeholder={tx("slug", "kısa ad")}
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
                  {tx("Register Provider", "Sağlayıcı Kaydet")}
                </button>
              </form>
            )}

            {providers.length === 0 ? (
              <EmptyState
                title={tx("No automation platform connections yet", "Henüz otomasyon platformu bağlantısı yok")}
                description={tx(
                  "Register an n8n, Make, or Zapier adapter in SIMULATION mode above to validate contracts without paid accounts.",
                  "Ücretli hesap olmadan sözleşmeleri doğrulamak için yukarıdan SIMULATION modunda n8n, Make veya Zapier bağdaştırıcısı kaydedin."
                )}
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{tx("Provider", "Sağlayıcı")}</th>
                      <th>{tx("Env / Status", "Ortam / Durum")}</th>
                      <th>{tx("Health", "Sağlık")}</th>
                      <th>{t("common.actions")}</th>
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
                                {tx("Approve", "Onayla")}
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleProviderAction(p.id, "health")}
                            >
                              {tx("Health", "Sağlık")}
                            </button>
                            {hasPermission("providers:manage") && p.approval_status === "APPROVED" && (
                              <button
                                type="button"
                                className="btn btn-primary"
                                onClick={() => void handleProviderAction(p.id, "trigger")}
                              >
                                {tx("Trigger", "Tetikle")}
                              </button>
                            )}
                          {hasPermission("integrations:disable") && p.status !== "DISABLED" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleProviderAction(p.id, "disable")}
                            >
                              {isTr ? "Devre Dışı Bırak" : "Disable"}
                            </button>
                          )}
                          {hasPermission("integrations:register") && (
                            <div style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
                              <input
                                type="password"
                                className="input"
                                style={{ width: 130, padding: "4px 8px", fontSize: 12 }}
                                placeholder={isTr ? "Yeni anahtar" : "New key"}
                                value={reauthSecretById[p.id] ?? ""}
                                onChange={(e) =>
                                  setReauthSecretById((prev) => ({
                                    ...prev,
                                    [p.id]: e.target.value,
                                  }))
                                }
                              />
                              <button
                                type="button"
                                className="btn"
                                onClick={() => void handleReauthorizeProvider(p.id)}
                              >
                                {t("marketplace.reauthorize")}
                              </button>
                            </div>
                          )}
                          {hasPermission("integrations:disable") && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleDisconnectProvider(p.id)}
                            >
                              {t("marketplace.disconnect")}
                            </button>
                          )}
                        </div>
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
    </>
  );
}
