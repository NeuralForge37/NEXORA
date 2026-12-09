import React, { useCallback, useEffect, useState } from "react";
import { Eye, EyeOff, LogOut, RefreshCw, ShieldCheck } from "lucide-react";
import {
  clearOwnerMemorySession,
  hasOwnerSessionHint,
  ownerApiRequest,
  OwnerApiError,
  refreshOwnerAccessToken,
  setOwnerAccessToken,
  setOwnerSessionHint,
  type Locale,
  type OwnerAnalytics,
  type OwnerSessionInfo,
  type SupportReport,
} from "./api";

const LOCALE_STORAGE_KEY = "nexora_owner_console_locale";

function loadInitialLocale(): Locale {
  try {
    const saved = localStorage.getItem(LOCALE_STORAGE_KEY);
    if (saved === "tr" || saved === "en") return saved;
  } catch {
    // Ignore storage unavailability
  }
  return "tr";
}

export function App() {
  const [locale, setLocaleState] = useState<Locale>(loadInitialLocale);
  const isTr = locale === "tr";
  const tx = useCallback((en: string, tr: string) => (isTr ? tr : en), [isTr]);

  const [bootstrapping, setBootstrapping] = useState<boolean>(hasOwnerSessionHint);
  const [ownerSession, setOwnerSession] = useState<OwnerSessionInfo | null>(null);

  // Login form state (zero hardcoded credentials)
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [signingIn, setSigningIn] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authCorrId, setAuthCorrId] = useState<string | null>(null);

  // Console data state
  const [analytics, setAnalytics] = useState<OwnerAnalytics | null>(null);
  const [reports, setReports] = useState<SupportReport[]>([]);
  const [loadingData, setLoadingData] = useState(false);
  const [savingLimits, setSavingLimits] = useState(false);
  const [consoleError, setConsoleError] = useState<string | null>(null);
  const [consoleSuccess, setConsoleSuccess] = useState<string | null>(null);

  // Quota editor state
  const [signupsEnabled, setSignupsEnabled] = useState(true);
  const [maxBetaUsers, setMaxBetaUsers] = useState("100");
  const [userDailyAgents, setUserDailyAgents] = useState("25");
  const [userDailyWorkflows, setUserDailyWorkflows] = useState("20");
  const [maxConcurrent, setMaxConcurrent] = useState("2");

  const setLocale = (next: Locale) => {
    setLocaleState(next);
    try {
      localStorage.setItem(LOCALE_STORAGE_KEY, next);
    } catch {
      // Ignore storage unavailability
    }
  };

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = locale;
    }
  }, [locale]);

  const loadConsoleData = useCallback(async () => {
    setLoadingData(true);
    setConsoleError(null);
    try {
      const [anData, repData] = await Promise.all([
        ownerApiRequest<OwnerAnalytics>(`/owner/analytics?lang=${locale}`),
        ownerApiRequest<SupportReport[]>("/owner/support/reports"),
      ]);
      setAnalytics(anData);
      setReports(repData);
      const lim = anData.beta_capacity.limits;
      setSignupsEnabled(lim.beta_signups_enabled);
      setMaxBetaUsers(String(lim.max_beta_users));
      setUserDailyAgents(String(lim.user_daily_agent_runs));
      setUserDailyWorkflows(String(lim.user_daily_workflow_runs));
      setMaxConcurrent(String(lim.max_concurrent_executions));
    } catch (err) {
      if (err instanceof OwnerApiError && (err.status === 401 || err.status === 403)) {
        clearOwnerMemorySession();
        setOwnerSession(null);
        setAuthError(
          tx(
            "Access denied: Platform Owner authorization is required.",
            "Erişim reddedildi: Platform Sahibi yetkisi gereklidir."
          )
        );
      } else {
        setConsoleError(
          err instanceof OwnerApiError
            ? err.message
            : tx("Failed to load platform analytics.", "Platform analitikleri yüklenemedi.")
        );
      }
    } finally {
      setLoadingData(false);
    }
  }, [locale, tx]);

  // Hydrate existing HttpOnly cookie session on reload and strictly verify owner role server-side
  useEffect(() => {
    if (!hasOwnerSessionHint()) {
      setBootstrapping(false);
      return;
    }
    let active = true;
    async function hydrate() {
      try {
        const refreshed = await refreshOwnerAccessToken();
        if (!refreshed) return;
        const verified = await ownerApiRequest<OwnerSessionInfo>("/owner/session");
        if (active && verified.is_platform_owner) {
          setOwnerSession(verified);
        } else if (active) {
          clearOwnerMemorySession();
        }
      } catch {
        if (active) clearOwnerMemorySession();
      } finally {
        if (active) setBootstrapping(false);
      }
    }
    void hydrate();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (ownerSession) {
      void loadConsoleData();
    }
  }, [ownerSession, loadConsoleData]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setAuthError(null);
    setAuthCorrId(null);
    setSigningIn(true);
    try {
      const loginData = await ownerApiRequest<{
        tokens: { access_token: string };
        user: { active_organization: { id: string }; is_platform_owner: boolean };
      }>("/auth/login", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ email: email.trim(), password }),
      });
      setOwnerAccessToken(loginData.tokens.access_token, loginData.user.active_organization.id);

      // Strictly verify Platform Owner authorization on the backend (/owner/session -> 403 for non-owners)
      try {
        const verified = await ownerApiRequest<OwnerSessionInfo>("/owner/session", {
          retryOn401: false,
        });
        if (!verified.is_platform_owner) {
          throw new OwnerApiError("Platform Owner authorization is required.", 403);
        }
        setOwnerSessionHint(true);
        setOwnerSession(verified);
        setPassword("");
      } catch (verifyErr) {
        // Immediately revoke non-owner session cookie on the server so it cannot linger
        try {
          await ownerApiRequest("/auth/logout", {
            method: "POST",
            retryOn401: false,
            body: JSON.stringify({}),
          });
        } catch {
          // Ignore secondary logout error
        }
        clearOwnerMemorySession();
        if (verifyErr instanceof OwnerApiError && verifyErr.status === 403) {
          setAuthError(
            tx(
              "Access denied (403): This console is strictly restricted to bootstrapped Platform Owner accounts. Organization admins and standard users must use the main NEXORA app.",
              "Erişim reddedildi (403): Bu konsol yalnızca güvenli bootstrap ile yetkilendirilmiş Platform Sahibi hesaplarına açıktır. Organizasyon yöneticileri ve normal kullanıcılar ana NEXORA uygulamasını kullanmalıdır."
            )
          );
          setAuthCorrId(verifyErr.correlationId ?? null);
        } else {
          throw verifyErr;
        }
      }
    } catch (err) {
      clearOwnerMemorySession();
      if (err instanceof OwnerApiError) {
        if (err.status === 401) {
          setAuthError(
            tx("Invalid email or password.", "E-posta adresi veya parola hatalı.")
          );
        } else {
          setAuthError(err.message);
        }
        setAuthCorrId(err.correlationId ?? null);
      } else {
        setAuthError(
          tx(
            "Unable to sign in. Confirm the NEXORA backend is running on port 8000.",
            "Giriş yapılamadı. NEXORA backend sunucusunun 8000 portunda çalıştığını doğrulayın."
          )
        );
      }
    } finally {
      setSigningIn(false);
    }
  }

  async function handleLogout() {
    try {
      await ownerApiRequest("/auth/logout", {
        method: "POST",
        retryOn401: false,
        body: JSON.stringify({}),
      });
    } catch {
      // Clear local session regardless
    } finally {
      clearOwnerMemorySession();
      setOwnerSession(null);
      setAnalytics(null);
      setReports([]);
      setConsoleSuccess(null);
      setConsoleError(null);
    }
  }

  async function handleSaveLimits(e: React.FormEvent) {
    e.preventDefault();
    setSavingLimits(true);
    setConsoleError(null);
    setConsoleSuccess(null);
    try {
      await ownerApiRequest("/owner/beta-limits", {
        method: "PUT",
        body: JSON.stringify({
          beta_signups_enabled: signupsEnabled,
          max_beta_users: Number(maxBetaUsers) || 100,
          user_daily_agent_runs: Number(userDailyAgents) || 25,
          user_daily_workflow_runs: Number(userDailyWorkflows) || 20,
          max_concurrent_executions: Number(maxConcurrent) || 2,
        }),
      });
      setConsoleSuccess(
        tx("Beta capacity and quota limits saved.", "Beta kapasite ve kota ayarları kaydedildi.")
      );
      await loadConsoleData();
    } catch (err) {
      setConsoleError(
        err instanceof OwnerApiError
          ? err.message
          : tx("Failed to save beta limits.", "Beta limitleri kaydedilemedi.")
      );
    } finally {
      setSavingLimits(false);
    }
  }

  async function handleUpdateReportStatus(reportId: string, nextStatus: string) {
    setConsoleError(null);
    try {
      await ownerApiRequest(`/owner/support/reports/${reportId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await loadConsoleData();
    } catch (err) {
      setConsoleError(
        err instanceof OwnerApiError
          ? err.message
          : tx("Failed to update support report.", "Destek raporu güncellenemedi.")
      );
    }
  }

  if (bootstrapping) {
    return (
      <div className="auth-shell">
        <div className="auth-card" style={{ textAlign: "center" }}>
          <p style={{ margin: 0, color: "var(--text-secondary)" }}>
            {tx("Verifying Platform Owner session...", "Platform Sahibi oturumu doğrulanıyor...")}
          </p>
        </div>
      </div>
    );
  }

  if (!ownerSession) {
    return (
      <div className="auth-shell">
        <div className="auth-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
            <div>
              <span className="badge">
                <ShieldCheck size={13} />
                {tx("ISOLATED OWNER CONSOLE", "İZOLASYONLU SAHİP KONSOLU")}
              </span>
              <h1 style={{ margin: "12px 0 6px", fontSize: 22 }}>
                {tx("NEXORA Platform Owner Sign In", "NEXORA Platform Sahibi Girişi")}
              </h1>
              <p style={{ margin: "0 0 18px", fontSize: 13, color: "var(--text-secondary)" }}>
                {tx(
                  "Restricted administrative console. Owner accounts can only be provisioned via server-side bootstrap CLI.",
                  "Kısıtlı yönetim konsolu. Platform Sahibi hesapları yalnızca sunucu tarafı bootstrap CLI ile oluşturulabilir."
                )}
              </p>
            </div>
            <select
              aria-label={tx("Language", "Dil")}
              className="select"
              style={{ width: "auto", padding: "5px 8px", fontSize: 12 }}
              value={locale}
              onChange={(e) => setLocale(e.target.value as Locale)}
            >
              <option value="tr">TR</option>
              <option value="en">EN</option>
            </select>
          </div>

          {authError && (
            <div className="alert alert-error" role="alert" style={{ marginBottom: 14 }}>
              <strong>{authError}</strong>
              {authCorrId && (
                <div style={{ fontSize: 11, marginTop: 6, opacity: 0.85 }}>
                  {tx("Reference ID:", "Referans Kimliği:")} <code>{authCorrId}</code>
                </div>
              )}
            </div>
          )}

          <form onSubmit={(e) => void handleLogin(e)} style={{ display: "grid", gap: 14 }}>
            <div className="field">
              <label htmlFor="owner-email">{tx("Owner Email", "Sahip E-postası")}</label>
              <input
                id="owner-email"
                type="email"
                required
                autoComplete="email"
                className="input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@domain.com"
              />
            </div>

            <div className="field">
              <label htmlFor="owner-password">{tx("Password", "Parola")}</label>
              <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
                <input
                  id="owner-password"
                  type={showPassword ? "text" : "password"}
                  required
                  autoComplete="current-password"
                  className="input"
                  style={{ paddingRight: 42 }}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  type="button"
                  aria-label={
                    showPassword
                      ? tx("Hide password", "Parolayı gizle")
                      : tx("Show password", "Parolayı göster")
                  }
                  onClick={() => setShowPassword((prev) => !prev)}
                  style={{
                    position: "absolute",
                    right: 8,
                    background: "transparent",
                    border: "none",
                    cursor: "pointer",
                    color: "var(--text-secondary)",
                    display: "inline-flex",
                    padding: 4,
                  }}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <button type="submit" className="btn btn-primary" disabled={signingIn}>
              {signingIn
                ? tx("Verifying Owner Authority...", "Sahip Yetkisi Doğrulanıyor...")
                : tx("Sign In to Owner Console", "Sahip Konsoluna Giriş Yap")}
            </button>
          </form>

          <p style={{ marginTop: 18, marginBottom: 0, fontSize: 12, color: "var(--text-muted)" }}>
            {tx(
              "No public registration exists here. Customer accounts and organizations must sign in on the main NEXORA application.",
              "Burada herkese açık kayıt yoktur. Müşteri hesapları ve organizasyonlar ana NEXORA uygulaması üzerinden giriş yapmalıdır."
            )}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="console-shell">
      <header className="topbar">
        <div>
          <span className="badge">
            <ShieldCheck size={13} />
            {tx("PLATFORM OWNER CONSOLE", "PLATFORM SAHİBİ KONSOLU")}
          </span>
          <h1 style={{ margin: "8px 0 2px", fontSize: 24 }}>
            {tx("NEXORA Platform Operations", "NEXORA Platform Operasyonları")}
          </h1>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            {ownerSession.full_name} ({ownerSession.role}) · {ownerSession.organization_name}
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <select
            aria-label={tx("Language", "Dil")}
            className="select"
            style={{ width: "auto", padding: "6px 10px", fontSize: 12 }}
            value={locale}
            onChange={(e) => setLocale(e.target.value as Locale)}
          >
            <option value="tr">TR</option>
            <option value="en">EN</option>
          </select>
          <button
            type="button"
            className="btn"
            disabled={loadingData}
            onClick={() => void loadConsoleData()}
          >
            <RefreshCw size={14} />
            {tx("Refresh", "Yenile")}
          </button>
          <button type="button" className="btn" onClick={() => void handleLogout()}>
            <LogOut size={14} />
            {tx("Sign Out", "Çıkış Yap")}
          </button>
        </div>
      </header>

      {consoleError && (
        <div className="alert alert-error" role="alert" style={{ marginBottom: 14 }}>
          {consoleError}
        </div>
      )}
      {consoleSuccess && (
        <div className="alert alert-success" role="status" style={{ marginBottom: 14 }}>
          {consoleSuccess}
        </div>
      )}

      {loadingData && !analytics ? (
        <div className="card" style={{ textAlign: "center", color: "var(--text-secondary)" }}>
          {tx("Loading platform metrics...", "Platform metrikleri yükleniyor...")}
        </div>
      ) : analytics ? (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="card" style={{ borderLeft: "4px solid var(--accent)", fontSize: 13 }}>
            <strong>{tx("Privacy Guarantee:", "Gizlilik Garantisi:")}</strong>{" "}
            {analytics.privacy_guarantee}
          </div>

          <div className="grid-cards">
            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {tx("Total Users / Organizations", "Toplam Kullanıcı / Organizasyon")}
              </div>
              <div style={{ fontSize: 26, fontWeight: 700, marginTop: 4 }}>
                {analytics.users_and_orgs.total_users} / {analytics.users_and_orgs.total_organizations}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                Beta: {analytics.users_and_orgs.beta_users} | {tx("Owner:", "Sahip:")}{" "}
                {analytics.users_and_orgs.owner_users}
              </div>
            </section>

            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {tx("DAU / MAU", "Günlük / Aylık Aktif (DAU / MAU)")}
              </div>
              <div style={{ fontSize: 26, fontWeight: 700, marginTop: 4 }}>
                {analytics.users_and_orgs.daily_active_users} /{" "}
                {analytics.users_and_orgs.monthly_active_users}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                {tx("Beta Utilization:", "Beta Doluluk:")} {analytics.beta_capacity.utilization_pct}%
              </div>
            </section>

            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {tx("Agent / Workflow Executions", "Ajan / İş Akışı Çalıştırmaları")}
              </div>
              <div style={{ fontSize: 26, fontWeight: 700, marginTop: 4 }}>
                {analytics.executions.agent_total} / {analytics.executions.workflow_total}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                {tx("Error Rate:", "Hata Oranı:")} {analytics.executions.overall_error_rate_pct}%
              </div>
            </section>

            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {tx("AI Tokens & Est. Live Cost", "AI Token & Tahmini Canlı Maliyet")}
              </div>
              <div style={{ fontSize: 26, fontWeight: 700, marginTop: 4 }}>
                {analytics.ai_usage.total_tokens.toLocaleString()}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                ${analytics.ai_usage.estimated_live_api_cost_usd.toFixed(4)} USD (LIVE)
              </div>
            </section>
          </div>

          <div className="grid-cards">
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {tx("Host & Runtime Health", "Sunucu & Çalışma Zamanı Sağlığı")}
              </h2>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                <div>
                  <strong>{tx("OS / Python:", "İşletim Sistemi / Python:")}</strong>{" "}
                  {analytics.system_health.os} / {analytics.system_health.python_version} (CPU:{" "}
                  {analytics.system_health.cpu_count ?? "N/A"})
                </div>
                <div>
                  <strong>RAM:</strong>{" "}
                  {analytics.system_health.ram_total_mb !== null
                    ? isTr
                      ? `${analytics.system_health.ram_available_mb} MB boş / ${analytics.system_health.ram_total_mb} MB (%${analytics.system_health.ram_used_percent} kullanımda)`
                      : `${analytics.system_health.ram_available_mb} MB free / ${analytics.system_health.ram_total_mb} MB (${analytics.system_health.ram_used_percent}% used)`
                    : tx("Unavailable", "Kullanılamıyor")}
                </div>
                <div>
                  <strong>Disk:</strong> {analytics.system_health.disk_free_gb}{" "}
                  {tx("GB free", "GB boş")} / {analytics.system_health.disk_total_gb} GB (
                  {analytics.system_health.disk_used_percent}%)
                </div>
                <div>
                  <strong>{tx("Database:", "Veritabanı:")}</strong>{" "}
                  <code>{analytics.system_health.database_backend}</code> (
                  {analytics.system_health.database_healthy
                    ? tx("HEALTHY", "SAĞLIKLI")
                    : tx("DEGRADED", "BOZULMUŞ")}
                  )
                </div>
                <div>
                  <strong>{tx("Rate Limiter:", "Hız Sınırlayıcı:")}</strong>{" "}
                  <code>{analytics.system_health.rate_limiter_backend}</code> (
                  {analytics.system_health.rate_limiter_healthy
                    ? tx("HEALTHY", "SAĞLIKLI")
                    : tx("DEGRADED", "BOZULMUŞ")}
                  )
                </div>
              </div>
            </section>

            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {tx("Integrations by Provider", "Sağlayıcıya Göre Entegrasyonlar")}
              </h2>
              {Object.keys(analytics.integrations_by_provider).length === 0 ? (
                <p style={{ fontSize: 13, color: "var(--text-muted)" }}>
                  {tx("No connected integrations recorded yet.", "Henüz bağlı entegrasyon kaydı yok.")}
                </p>
              ) : (
                <table className="table">
                  <thead>
                    <tr>
                      <th>{tx("Provider", "Sağlayıcı")}</th>
                      <th>{tx("Count", "Adet")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(analytics.integrations_by_provider).map(([prov, cnt]) => (
                      <tr key={prov}>
                        <td><code>{prov}</code></td>
                        <td>{cnt}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          </div>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {tx("Free Beta Capacity & Quota Controls", "Ücretsiz Beta Kapasite & Kota Ayarları")}
            </h2>
            <form
              onSubmit={(e) => void handleSaveLimits(e)}
              style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 12 }}
            >
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={signupsEnabled}
                  onChange={(e) => setSignupsEnabled(e.target.checked)}
                />
                {tx("Allow Beta Signups", "Beta Kayıtlarına İzin Ver")}
              </label>
              <div className="field">
                <label>{tx("Max Beta Users", "Maks. Beta Kullanıcısı")}</label>
                <input
                  className="input"
                  type="number"
                  min={1}
                  value={maxBetaUsers}
                  onChange={(e) => setMaxBetaUsers(e.target.value)}
                />
              </div>
              <div className="field">
                <label>{tx("Daily Agent Runs / User", "Günlük Ajan / Kullanıcı")}</label>
                <input
                  className="input"
                  type="number"
                  min={1}
                  value={userDailyAgents}
                  onChange={(e) => setUserDailyAgents(e.target.value)}
                />
              </div>
              <div className="field">
                <label>{tx("Daily Workflow Runs / User", "Günlük İş Akışı / Kullanıcı")}</label>
                <input
                  className="input"
                  type="number"
                  min={1}
                  value={userDailyWorkflows}
                  onChange={(e) => setUserDailyWorkflows(e.target.value)}
                />
              </div>
              <div className="field">
                <label>{tx("Max Concurrent Runs", "Maks. Eşzamanlı Çalıştırma")}</label>
                <input
                  className="input"
                  type="number"
                  min={1}
                  value={maxConcurrent}
                  onChange={(e) => setMaxConcurrent(e.target.value)}
                />
              </div>
              <div style={{ alignSelf: "end" }}>
                <button type="submit" className="btn btn-primary" disabled={savingLimits}>
                  {savingLimits ? tx("Saving...", "Kaydediliyor...") : tx("Save Limits", "Limitleri Kaydet")}
                </button>
              </div>
            </form>
          </section>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {tx("Support Reports Triage", "Destek Raporları Yönetimi")} ({reports.length})
            </h2>
            {reports.length === 0 ? (
              <p style={{ fontSize: 13, color: "var(--text-muted)" }}>
                {tx("No support reports submitted yet.", "Henüz destek raporu gönderilmedi.")}
              </p>
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>{tx("Title", "Başlık")}</th>
                    <th>{tx("Category", "Kategori")}</th>
                    <th>{tx("Severity", "Önem")}</th>
                    <th>{tx("Status", "Durum")}</th>
                    <th>{tx("Action", "İşlem")}</th>
                  </tr>
                </thead>
                <tbody>
                  {reports.map((r) => (
                    <tr key={r.id}>
                      <td><strong>{r.title}</strong></td>
                      <td>{r.category}</td>
                      <td>{r.severity}</td>
                      <td>{r.status}</td>
                      <td>
                        <select
                          className="select"
                          style={{ width: "auto", padding: "4px 8px", fontSize: 12 }}
                          value={r.status}
                          onChange={(e) => void handleUpdateReportStatus(r.id, e.target.value)}
                        >
                          <option value="OPEN">OPEN</option>
                          <option value="TRIAGED">TRIAGED</option>
                          <option value="RESOLVED">RESOLVED</option>
                          <option value="CLOSED">CLOSED</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}
