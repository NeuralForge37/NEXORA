import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  ErrorBanner,
  LoadingState,
  ModeBadge,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { Locale } from "../../shared/i18n/translations";
import { useTheme, type ThemeId } from "../../shared/theme/ThemeContext";
import type {
  BYOKCredentialItem,
  BYOKProviderDescriptor,
  EnvironmentInfo,
  FeatureFlagItem,
  OrgMember,
  UserUsageSummary,
} from "../../shared/types/api";

const ROLES = [
  "TENANT_ADMIN",
  "OPS_MANAGER",
  "AI_ENGINEER",
  "AGENT_OPERATOR",
  "AUDITOR",
  "VIEWER",
];

interface HealthCheckSnapshot {
  liveOk: boolean;
  readyOk: boolean;
  version?: string;
  databaseBackend?: string;
}

export function SettingsPage() {
  const { user, hasPermission } = useAuth();
  const { locale, setLocale, t, tx } = useLocale();
  const { theme, themes, setTheme } = useTheme();
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [envInfo, setEnvInfo] = useState<EnvironmentInfo | null>(null);
  const [featureFlags, setFeatureFlags] = useState<FeatureFlagItem[]>([]);
  const [byokProviders, setByokProviders] = useState<BYOKProviderDescriptor[]>([]);
  const [byokCreds, setByokCreds] = useState<BYOKCredentialItem[]>([]);
  const [usageSummary, setUsageSummary] = useState<UserUsageSummary | null>(null);
  const [health, setHealth] = useState<HealthCheckSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [byokProvider, setByokProvider] = useState<
    "gemini" | "openai" | "anthropic" | "nvidia_nim" | "openai_compatible"
  >("gemini");
  const [byokLabel, setByokLabel] = useState("My Primary Key");
  const [byokModel, setByokModel] = useState("gemini-2.5-flash");
  const [byokBaseUrl, setByokBaseUrl] = useState("");
  const [byokApiKey, setByokApiKey] = useState("");

  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("VIEWER");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [liveResult, readyResult] = await Promise.allSettled([
        apiRequest<{ status: string; version?: string }>("/health/live", { skipAuth: true }),
        apiRequest<{ status: string; database_backend?: string }>("/health/ready", { skipAuth: true }),
      ]);
      setHealth({
        liveOk: liveResult.status === "fulfilled" && liveResult.value.data.status === "alive",
        readyOk: readyResult.status === "fulfilled" && readyResult.value.data.status === "ready",
        version: liveResult.status === "fulfilled" ? liveResult.value.data.version : undefined,
        databaseBackend:
          readyResult.status === "fulfilled" ? readyResult.value.data.database_backend : undefined,
      });

      if (hasPermission("users:read")) {
        const mRes = await apiRequest<OrgMember[]>("/organizations/members");
        setMembers(mRes.data);
      }
      if (hasPermission("system:read")) {
        const [eRes, fRes] = await Promise.all([
          apiRequest<EnvironmentInfo>("/system/environment"),
          apiRequest<{ items: FeatureFlagItem[] }>("/system/feature-flags").catch(() => null),
        ]);
        setEnvInfo(eRes.data);
        if (fRes?.data?.items) {
          setFeatureFlags(fRes.data.items);
        }
      }
      if (hasPermission("byok:read")) {
        const [bpRes, bcRes] = await Promise.all([
          apiRequest<BYOKProviderDescriptor[]>("/byok/providers").catch(() => null),
          apiRequest<BYOKCredentialItem[]>("/byok/credentials").catch(() => null),
        ]);
        if (Array.isArray(bpRes?.data)) setByokProviders(bpRes.data);
        if (Array.isArray(bcRes?.data)) setByokCreds(bcRes.data);
      }
      const usageRes = await apiRequest<UserUsageSummary>("/usage/me").catch(() => null);
      if (usageRes?.data && Array.isArray(usageRes.data.metrics)) {
        setUsageSummary(usageRes.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load settings.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  function handleLanguageChange(nextLocale: Locale) {
    setLocale(nextLocale);
    setSuccess(
      nextLocale === "tr"
        ? "Dil tercihi Türkçe olarak güncellendi ve kalıcı olarak kaydedildi."
        : "Language preference updated to English and saved."
    );
  }

  async function handleToggleFlag(flagKey: string, nextEnabled: boolean) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<FeatureFlagItem>(`/system/feature-flags/${flagKey}`, {
        method: "PUT",
        body: JSON.stringify({ is_enabled: nextEnabled }),
      });
      setSuccess(
        locale === "tr"
          ? `Özellik bayrağı güncellendi (${flagKey} = ${nextEnabled ? "AÇIK" : "KAPALI"}).`
          : `Feature flag updated (${flagKey} = ${nextEnabled ? "ENABLED" : "DISABLED"}).`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update feature flag.");
    }
  }

  async function handleSaveByokKey(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<BYOKCredentialItem>("/byok/credentials", {
        method: "POST",
        body: JSON.stringify({
          provider: byokProvider,
          label: byokLabel,
          model_name: byokModel,
          base_url: byokBaseUrl.trim() || null,
          api_key: byokApiKey,
          is_default: true,
        }),
      });
      setByokApiKey("");
      setSuccess(
        locale === "tr"
          ? `BYOK ${byokProvider.toUpperCase()} anahtarı AES-256-GCM Kasasında şifrelenerek kaydedildi.`
          : `BYOK ${byokProvider.toUpperCase()} API key encrypted and saved in AES-256-GCM Vault.`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save BYOK API key.");
    }
  }

  async function handleByokAction(credId: string, action: "test" | "revoke" | "delete") {
    setError(null);
    setSuccess(null);
    try {
      if (action === "delete") {
        await apiRequest(`/byok/credentials/${credId}`, { method: "DELETE" });
        setSuccess(locale === "tr" ? "BYOK anahtarı silindi." : "BYOK credential deleted.");
      } else if (action === "revoke") {
        await apiRequest(`/byok/credentials/${credId}/revoke`, { method: "POST" });
        setSuccess(
          locale === "tr"
            ? "BYOK anahtarı iptal edildi ve şifreli veri imha edildi."
            : "BYOK credential revoked and encrypted secret destroyed."
        );
      } else {
        const res = await apiRequest<{ ok: boolean; test_status: string; message: string }>(
          `/byok/credentials/${credId}/test`,
          { method: "POST" }
        );
        setSuccess(`${res.data.test_status}: ${res.data.message}`);
      }
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `BYOK ${action} failed.`);
    }
  }

  async function handleAddMember(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<OrgMember>("/organizations/members", {
        method: "POST",
        body: JSON.stringify({
          email: newEmail,
          full_name: newName,
          password: newPassword,
          role: newRole,
        }),
      });
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      setSuccess(t("settings.memberAdded"));
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add team member.");
    }
  }

  const browserOrigin =
    typeof window !== "undefined" && window.location?.origin ? window.location.origin : "http://localhost:5173";
  const resolvedApiAddress = envInfo?.api_base_url ?? `${browserOrigin}/api/v1`;
  const resolvedLocalDev =
    envInfo?.backend_host && envInfo?.backend_port
      ? `Frontend: ${envInfo.local_frontend_url ?? browserOrigin} | Backend: http://${envInfo.backend_host}:${envInfo.backend_port}`
      : `Frontend: ${browserOrigin} | Backend: http://127.0.0.1:8000`;
  const backendHealthStatus =
    envInfo?.backend_health ??
    (health ? (health.liveOk && health.readyOk ? "HEALTHY" : health.liveOk ? "DEGRADED" : "UNREACHABLE") : "HEALTHY");
  const dbConnected =
    envInfo?.database_connected !== undefined ? envInfo.database_connected : Boolean(health?.readyOk);
  const activeAiProvider =
    envInfo?.active_ai_provider ?? (envInfo?.gemini_configured && envInfo?.llm_provider === "gemini" ? "gemini" : "simulation");
  const activeAiModel =
    envInfo?.active_ai_model ?? (activeAiProvider === "gemini" ? "gemini-3.5-flash-lite" : "nexora-sim-deterministic-v1");

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.settings.title")}</h1>
          <p className="page-subtitle">{t("page.settings.subtitle")}</p>
        </div>
        <button type="button" className="btn" onClick={() => void loadData()}>
          {t("common.refresh")}
        </button>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      <section className="card" aria-label={tx("Appearance and Themes", "Görünüm ve Temalar")}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
          <div>
            <h2 style={{ marginTop: 0, marginBottom: 4, fontSize: 16 }}>
              {tx("Appearance & Workspace Theme (5 Themes)", "Görünüm ve Çalışma Alanı Teması (5 Tema)")}
            </h2>
            <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: 13 }}>
              {tx(
                "Choose a full color system tailored to your workspace. Applies instantly across all pages and saves automatically.",
                "Çalışma ortamınıza uygun tam renk sistemini seçin. Tüm sayfalarda anında uygulanır ve otomatik olarak kaydedilir."
              )}
            </p>
          </div>
          <span className="badge badge-tested">
            {tx("Active:", "Aktif:")}{" "}
            {locale === "tr"
              ? themes.find((th) => th.id === theme)?.nameTr
              : themes.find((th) => th.id === theme)?.nameEn}
          </span>
        </div>

        <div className="theme-grid">
          {themes.map((th) => {
            const active = theme === th.id;
            return (
              <button
                key={th.id}
                type="button"
                className={`theme-card ${active ? "active" : ""}`}
                aria-pressed={active}
                onClick={() => {
                  setTheme(th.id as ThemeId);
                  setSuccess(
                    tx(
                      `Theme switched to ${th.nameEn}.`,
                      `Tema "${th.nameTr}" olarak güncellendi.`
                    )
                  );
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", width: "100%" }}>
                  <strong style={{ fontSize: 13.5 }}>
                    {locale === "tr" ? th.nameTr : th.nameEn}
                  </strong>
                  {active && (
                    <span className="badge badge-live" style={{ fontSize: 10, padding: "1px 7px" }}>
                      {tx("ACTIVE", "AKTİF")}
                    </span>
                  )}
                </div>
                <div className="theme-swatches" aria-hidden="true">
                  {th.swatches.map((hex, idx) => (
                    <span key={idx} className="theme-swatch" style={{ background: hex }} />
                  ))}
                </div>
                <span style={{ fontSize: 12, color: "var(--nx-on-surface-muted)", lineHeight: 1.4 }}>
                  {locale === "tr" ? th.descTr : th.descEn}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      <div className="grid-cards">
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("settings.languageSection")}</h2>
          <p style={{ marginTop: 0, color: "var(--text-secondary)", fontSize: 13 }}>
            {t("settings.languageDescription")}
          </p>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <button
              type="button"
              className={`btn ${locale === "tr" ? "btn-primary" : ""}`}
              aria-pressed={locale === "tr"}
              onClick={() => handleLanguageChange("tr")}
            >
              Türkçe (TR)
            </button>
            <button
              type="button"
              className={`btn ${locale === "en" ? "btn-primary" : ""}`}
              aria-pressed={locale === "en"}
              onClick={() => handleLanguageChange("en")}
            >
              English (EN)
            </button>
          </div>
        </section>

        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("settings.profileSection")}</h2>
          <p style={{ margin: "4px 0" }}>
            <strong>{t("common.name")}:</strong> {user?.full_name}
          </p>
          <p style={{ margin: "4px 0" }}>
            <strong>{t("common.email")}:</strong> {user?.email}
          </p>
          <p style={{ margin: "4px 0" }}>
            <strong>{t("settings.activeOrg")}:</strong> {user?.active_organization.name} ({user?.active_organization.role})
          </p>
        </section>
      </div>

      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
          <div>
            <h2 style={{ marginTop: 0, marginBottom: 4, fontSize: 16 }}>
              {t("settings.systemInfoSection")}
            </h2>
            <p style={{ marginTop: 0, color: "var(--text-secondary)", fontSize: 13 }}>
              {t("settings.systemInfoSubtitle")}
            </p>
          </div>
          {envInfo && <ModeBadge mode={envInfo.execution_mode} />}
        </div>

        <div className="table-wrap">
          <table>
            <tbody>
              <tr>
                <th>{t("settings.nexoraVersion")}</th>
                <td className="mono">
                  {envInfo?.app_version ?? health?.version ?? "0.12.0-stage12"} ({envInfo?.app_env ?? "development"})
                </td>
                <th>{t("settings.buildNumber")}</th>
                <td className="mono">{envInfo?.build_id ?? "0.12.0-local"}</td>
              </tr>
              <tr>
                <th>{t("settings.executionMode")}</th>
                <td>
                  <ModeBadge mode={envInfo?.execution_mode ?? "SIMULATION"} />
                </td>
                <th>{t("settings.backendHealth")}</th>
                <td>
                  <span
                    className={`badge ${
                      backendHealthStatus === "HEALTHY" ? "badge-live" : "badge-sim"
                    }`}
                  >
                    {backendHealthStatus === "HEALTHY"
                      ? t("settings.healthy")
                      : backendHealthStatus === "DEGRADED"
                      ? t("settings.degraded")
                      : t("settings.unreachable")}
                  </span>
                </td>
              </tr>
              <tr>
                <th>{t("settings.apiAddress")}</th>
                <td className="mono">{resolvedApiAddress}</td>
                <th>{t("settings.localDevAddress")}</th>
                <td className="mono">{resolvedLocalDev}</td>
              </tr>
              <tr>
                <th>{t("settings.databaseConnection")}</th>
                <td>
                  <span className={`badge ${dbConnected ? "badge-live" : "badge-sim"}`}>
                    {dbConnected ? t("settings.connected") : t("settings.disconnected")}
                  </span>{" "}
                  <span className="mono">
                    {envInfo?.database_backend ?? health?.databaseBackend ?? "sqlite_dev_fallback"}
                  </span>
                </td>
                <th>{t("settings.activeAiProvider")}</th>
                <td className="mono">
                  {activeAiProvider} / {activeAiModel} (
                  {envInfo?.gemini_configured ? `Gemini: ${t("settings.configured")}` : `Gemini: ${t("settings.notConfigured")}`})
                </td>
              </tr>
              {envInfo && (
                <tr>
                  <th>{t("settings.vaultCipher")}</th>
                  <td className="mono">
                    {envInfo.vault_algorithm} ({envInfo.vault_key_version})
                  </td>
                  <th>{t("settings.rateLimiter")} / {t("settings.vectorStore")}</th>
                  <td className="mono">
                    {envInfo.rate_limiter_mode} · {envInfo.vector_store_backend ?? "sqlite_vector_store"}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {featureFlags.length > 0 && (
        <section className="card">
          <h2 style={{ marginTop: 0, marginBottom: 4, fontSize: 16 }}>
            {t("settings.featureFlagsSection")}
          </h2>
          <p style={{ marginTop: 0, color: "var(--text-secondary)", fontSize: 13 }}>
            {t("settings.featureFlagsSubtitle")}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Flag</th>
                  <th>{t("common.status")}</th>
                  <th>Scope</th>
                  {hasPermission("system:admin") && <th>{t("common.actions")}</th>}
                </tr>
              </thead>
              <tbody>
                {featureFlags.map((flag) => (
                  <tr key={flag.id}>
                    <td>
                      <strong>{flag.label}</strong>
                      <div className="mono" style={{ color: "var(--text-secondary)", fontSize: 11 }}>
                        {flag.flag_key} — {flag.description}
                      </div>
                    </td>
                    <td>
                      <span className={`badge ${flag.is_enabled ? "badge-live" : "badge-neutral"}`}>
                        {flag.is_enabled ? "ENABLED" : "DISABLED"}
                      </span>
                    </td>
                    <td className="mono">{flag.environment_scope}</td>
                    {hasPermission("system:admin") && (
                      <td>
                        <button
                          type="button"
                          className={`btn ${flag.is_enabled ? "" : "btn-primary"}`}
                          onClick={() => void handleToggleFlag(flag.flag_key, !flag.is_enabled)}
                        >
                          {flag.is_enabled
                            ? locale === "tr"
                              ? "Kapat"
                              : "Disable"
                            : locale === "tr"
                            ? "Etkinleştir"
                            : "Enable"}
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {usageSummary && (
        <section className="card" style={{ marginBottom: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <h2 style={{ margin: 0, fontSize: 16 }}>{t("usage.sectionTitle")}</h2>
            <span className="badge badge-neutral">
              {usageSummary.is_platform_owner
                ? t("usage.ownerExemptBadge")
                : t("usage.betaEnforcedBadge")}
            </span>
          </div>
          <p style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 6 }}>
            {usageSummary.byok_notice}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{locale === "tr" ? "Metrik" : "Metric"}</th>
                  <th>{locale === "tr" ? "Bugün (Kullanıcı)" : "Used Today (User)"}</th>
                  <th>{locale === "tr" ? "Bugün (Organizasyon)" : "Used Today (Org)"}</th>
                  <th>{locale === "tr" ? "Durum" : "Policy"}</th>
                </tr>
              </thead>
              <tbody>
                {usageSummary.metrics.map((m) => (
                  <tr key={m.metric_key}>
                    <td className="mono">{m.metric_key}</td>
                    <td>
                      {m.user_used_today} / {m.user_daily_limit ?? "∞"}
                    </td>
                    <td>
                      {m.org_used_today} / {m.org_daily_limit ?? "∞"}
                    </td>
                    <td>
                      {m.exempt
                        ? locale === "tr"
                          ? "Muaf (Owner / Yerel)"
                          : "Exempt (Owner / Local)"
                        : locale === "tr"
                        ? "Beta Kotası Aktif"
                        : "Beta Quota Enforced"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {hasPermission("byok:read") && (
        <section className="card" style={{ marginBottom: 16 }}>
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("byok.sectionTitle")}</h2>
          <p style={{ marginTop: 0, color: "var(--text-secondary)", fontSize: 13 }}>
            {t("byok.sectionSubtitle")}
          </p>

          {byokProviders.length > 0 && (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                gap: 8,
                marginBottom: 14,
              }}
            >
              {byokProviders.map((p) => (
                <div
                  key={p.provider}
                  style={{
                    padding: 10,
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    background: "var(--bg-subtle)",
                    fontSize: 12,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
                    <strong>{p.display_name}: {p.support_status}</strong>
                  </div>
                  <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginTop: 6 }}>
                    <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                      {p.supports_tool_calling
                        ? tx("Tools: Yes", "Araçlar: Var")
                        : tx("Tools: No", "Araçlar: Yok")}
                    </span>
                    <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                      {p.supports_structured_output
                        ? tx("JSON Schema: Yes", "JSON Şema: Var")
                        : tx("JSON Schema: No", "JSON Şema: Yok")}
                    </span>
                    <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                      {p.supports_streaming
                        ? tx("Streaming: Yes", "Akış: Var")
                        : tx("Streaming: No", "Akış: Yok")}
                    </span>
                    {p.context_window_hint && (
                      <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                        {p.context_window_hint}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {hasPermission("byok:manage") && (
            <form
              onSubmit={(e) => void handleSaveByokKey(e)}
              style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}
            >
              <select
                aria-label="BYOK Provider"
                className="select"
                style={{ width: "auto" }}
                value={byokProvider}
                onChange={(e) => {
                  const nextProv = e.target.value as
                    | "gemini"
                    | "openai"
                    | "anthropic"
                    | "nvidia_nim"
                    | "openai_compatible";
                  setByokProvider(nextProv);
                  setByokModel(
                    nextProv === "openai"
                      ? "gpt-4o-mini"
                      : nextProv === "anthropic"
                      ? "claude-3-5-haiku-latest"
                      : nextProv === "nvidia_nim"
                      ? "meta/llama-3.3-70b-instruct"
                      : nextProv === "openai_compatible"
                      ? "custom-model"
                      : "gemini-2.5-flash"
                  );
                  setByokBaseUrl(
                    nextProv === "nvidia_nim" ? "https://integrate.api.nvidia.com/v1" : ""
                  );
                }}
              >
                <option value="gemini">Google Gemini</option>
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic Claude</option>
                <option value="nvidia_nim">NVIDIA NIM (OpenAI-Compatible)</option>
                <option value="openai_compatible">Custom OpenAI-Compatible Endpoint</option>
              </select>
              <input
                className="input"
                style={{ width: 150 }}
                required
                placeholder={locale === "tr" ? "Anahtar etiketi" : "Key label"}
                value={byokLabel}
                onChange={(e) => setByokLabel(e.target.value)}
              />
              {byokProvider === "nvidia_nim" || byokProvider === "openai_compatible" ? (
                <>
                  <input
                    aria-label="BYOK Base URL"
                    className="input mono"
                    style={{ minWidth: 240 }}
                    required={byokProvider === "openai_compatible"}
                    placeholder="https://integrate.api.nvidia.com/v1"
                    value={byokBaseUrl}
                    onChange={(e) => setByokBaseUrl(e.target.value)}
                  />
                  <input
                    aria-label="BYOK Model"
                    className="input mono"
                    style={{ minWidth: 200 }}
                    required
                    placeholder="meta/llama-3.3-70b-instruct"
                    value={byokModel}
                    onChange={(e) => setByokModel(e.target.value)}
                  />
                </>
              ) : (
                <select
                  aria-label="BYOK Model"
                  className="select"
                  style={{ width: "auto" }}
                  value={byokModel}
                  onChange={(e) => setByokModel(e.target.value)}
                >
                  {byokProvider === "gemini" && (
                    <>
                      <option value="gemini-2.5-flash">gemini-2.5-flash</option>
                      <option value="gemini-2.5-flash-lite">gemini-2.5-flash-lite</option>
                      <option value="gemini-2.5-pro">gemini-2.5-pro</option>
                    </>
                  )}
                  {byokProvider === "openai" && (
                    <>
                      <option value="gpt-4o-mini">gpt-4o-mini</option>
                      <option value="gpt-4o">gpt-4o</option>
                      <option value="gpt-4.1-mini">gpt-4.1-mini</option>
                      <option value="gpt-4.1">gpt-4.1</option>
                    </>
                  )}
                  {byokProvider === "anthropic" && (
                    <>
                      <option value="claude-3-5-haiku-latest">claude-3-5-haiku-latest</option>
                      <option value="claude-3-7-sonnet-latest">claude-3-7-sonnet-latest</option>
                      <option value="claude-sonnet-4-20250514">claude-sonnet-4-20250514</option>
                    </>
                  )}
                </select>
              )}
              <input
                type="password"
                className="input"
                style={{ flex: 1, minWidth: 200 }}
                required
                minLength={8}
                autoComplete="off"
                placeholder={locale === "tr" ? "AI Sağlayıcı API anahtarınız (düz metin saklanmaz)" : "Your AI Provider API key (encrypted server-side)"}
                value={byokApiKey}
                onChange={(e) => setByokApiKey(e.target.value)}
              />
              <button type="submit" className="btn btn-primary">
                {t("byok.addButton")}
              </button>
            </form>
          )}

          {byokCreds.length === 0 ? (
            <p style={{ fontSize: 13, color: "var(--text-muted)", marginBottom: 0 }}>
              <strong>{t("byok.noKeysTitle")}:</strong> {t("byok.noKeysDesc")}
            </p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t("common.name")}</th>
                    <th>{locale === "tr" ? "Model" : "Model"}</th>
                    <th>{locale === "tr" ? "Maskeli Anahtar" : "Masked Key"}</th>
                    <th>{t("common.status")}</th>
                    <th>{t("common.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {byokCreds.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <strong>{c.label}</strong> ({c.provider})
                      </td>
                      <td className="mono">{c.model_name}</td>
                      <td className="mono">{c.masked_preview}</td>
                      <td>
                        {c.status} / {c.last_test_status ?? "NOT_TESTED"}
                      </td>
                      <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        {hasPermission("byok:manage") && (
                          <>
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleByokAction(c.id, "test")}
                            >
                              {t("byok.testButton")}
                            </button>
                            {c.status !== "REVOKED" && (
                              <button
                                type="button"
                                className="btn"
                                onClick={() => void handleByokAction(c.id, "revoke")}
                              >
                                {t("byok.revokeButton")}
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleByokAction(c.id, "delete")}
                            >
                              {t("byok.deleteButton")}
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {hasPermission("users:manage") && (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("settings.addMemberSection")}</h2>
          <form className="form-grid" onSubmit={(e) => void handleAddMember(e)}>
            <div className="field">
              <label htmlFor="mem-name">{t("auth.fullName")}</label>
              <input
                id="mem-name"
                className="input"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="mem-email">{t("common.email")}</label>
              <input
                id="mem-email"
                type="email"
                className="input"
                required
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="mem-pass">{t("settings.initialPassword")}</label>
              <input
                id="mem-pass"
                type="password"
                className="input"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="mem-role">{t("common.role")}</label>
              <select
                id="mem-role"
                className="select"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <button type="submit" className="btn btn-primary">
                {t("settings.addMemberButton")}
              </button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        hasPermission("users:read") && (
          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("settings.teamSection")}</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t("common.name")}</th>
                    <th>{t("common.email")}</th>
                    <th>{t("common.role")}</th>
                    <th>{t("common.status")}</th>
                  </tr>
                </thead>
                <tbody>
                  {members.map((m) => (
                    <tr key={m.user_id}>
                      <td>{m.full_name}</td>
                      <td>{m.email}</td>
                      <td className="mono">{m.role}</td>
                      <td>{m.membership_status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )
      )}
    </>
  );
}
