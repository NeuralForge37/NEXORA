import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  BetaLimitsConfig,
  OwnerAnalyticsData,
  SupportReportItem,
} from "../../shared/types/api";

export function OwnerConsolePage() {
  const { user } = useAuth();
  const { locale, t } = useLocale();
  const isTr = locale === "tr";

  const [analytics, setAnalytics] = useState<OwnerAnalyticsData | null>(null);
  const [reports, setReports] = useState<SupportReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [signupsEnabled, setSignupsEnabled] = useState(true);
  const [maxBetaUsers, setMaxBetaUsers] = useState(100);
  const [userDailyAgentRuns, setUserDailyAgentRuns] = useState(25);
  const [orgDailyAgentRuns, setOrgDailyAgentRuns] = useState(60);
  const [userDailyWfRuns, setUserDailyWfRuns] = useState(20);
  const [maxConcurrent, setMaxConcurrent] = useState(2);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [anRes, repRes] = await Promise.all([
        apiRequest<OwnerAnalyticsData>(`/owner/analytics?lang=${locale}`),
        apiRequest<SupportReportItem[]>("/owner/support/reports"),
      ]);
      setAnalytics(anRes.data);
      setReports(repRes.data);
      const lim = anRes.data.beta_capacity.limits;
      setSignupsEnabled(lim.beta_signups_enabled);
      setMaxBetaUsers(lim.max_beta_users);
      setUserDailyAgentRuns(lim.user_daily_agent_runs);
      setOrgDailyAgentRuns(lim.org_daily_agent_runs);
      setUserDailyWfRuns(lim.user_daily_workflow_runs);
      setMaxConcurrent(lim.max_concurrent_executions);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : isTr
          ? "Platform sahibi analitikleri yüklenemedi."
          : "Failed to load platform owner analytics."
      );
    } finally {
      setLoading(false);
    }
  }, [isTr, locale]);

  useEffect(() => {
    if (user?.is_platform_owner) {
      void loadData();
    } else {
      setLoading(false);
    }
  }, [loadData, user?.is_platform_owner]);

  async function handleSaveLimits(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<BetaLimitsConfig>("/owner/beta-limits", {
        method: "PUT",
        body: JSON.stringify({
          beta_signups_enabled: signupsEnabled,
          max_beta_users: Number(maxBetaUsers),
          user_daily_agent_runs: Number(userDailyAgentRuns),
          org_daily_agent_runs: Number(orgDailyAgentRuns),
          user_daily_workflow_runs: Number(userDailyWfRuns),
          max_concurrent_executions: Number(maxConcurrent),
        }),
      });
      setSuccess(
        isTr
          ? "Ücretsiz Beta kapasite ve kota ayarları güncellendi (denetim kaydı oluşturuldu)."
          : "Free Beta capacity and quota settings saved (audited)."
      );
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : isTr
          ? "Beta limitleri güncellenemedi."
          : "Failed to update beta limits."
      );
    }
  }

  async function handleUpdateReportStatus(
    reportId: string,
    status: "INVESTIGATING" | "RESOLVED" | "CLOSED"
  ) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<SupportReportItem>(`/owner/support/reports/${reportId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setSuccess(
        isTr
          ? `Destek kaydı durumu güncellendi: ${status}`
          : `Support report status updated: ${status}`
      );
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : isTr
          ? "Destek raporu güncellenemedi."
          : "Failed to update support report."
      );
    }
  }

  if (!user?.is_platform_owner) {
    return (
      <section className="card">
        <h1 style={{ marginTop: 0 }}>{t("page.ownerConsole.title")}</h1>
        <ErrorBanner
          error={
            isTr
              ? "Bu konsol yalnızca sunucu tarafından doğrulanan Platform Sahibi hesaplarına açıktır."
              : "This console is strictly restricted to server-authorized Platform Owner accounts."
          }
        />
      </section>
    );
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.ownerConsole.title")}</h1>
          <p className="page-subtitle">{t("page.ownerConsole.subtitle")}</p>
        </div>
        <button type="button" className="btn" onClick={() => void loadData()}>
          {t("common.refresh")}
        </button>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading || !analytics ? (
        <LoadingState label={t("common.loading")} />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="card" style={{ borderLeft: "4px solid var(--accent)", fontSize: 13 }}>
            <strong>{isTr ? "Gizlilik Garantisi:" : "Privacy Guarantee:"}</strong>{" "}
            {analytics.privacy_guarantee}
          </div>

          <div className="grid-cards">
            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {isTr ? "Toplam Kullanıcı / Organizasyon" : "Total Users / Organizations"}
              </div>
              <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>
                {analytics.users_and_orgs.total_users} / {analytics.users_and_orgs.total_organizations}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                Beta: {analytics.users_and_orgs.beta_users} | {isTr ? "Sahip:" : "Owner:"}{" "}
                {analytics.users_and_orgs.owner_users}
              </div>
            </section>

            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {isTr ? "Günlük / Aylık Aktif Kullanıcı (DAU / MAU)" : "DAU / MAU"}
              </div>
              <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>
                {analytics.users_and_orgs.daily_active_users} /{" "}
                {analytics.users_and_orgs.monthly_active_users}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                {isTr ? "Beta Doluluk:" : "Beta Utilization:"}{" "}
                {analytics.beta_capacity.utilization_pct}% ({analytics.beta_capacity.beta_users_current}/
                {analytics.beta_capacity.max_beta_users})
              </div>
            </section>

            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {isTr ? "Ajan & İş Akışı Çalıştırmaları" : "Agent & Workflow Executions"}
              </div>
              <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>
                {analytics.executions.agent_total} / {analytics.executions.workflow_total}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                {isTr ? "Hata Oranı:" : "Error Rate:"} {analytics.executions.overall_error_rate_pct}%
              </div>
            </section>

            <section className="card">
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {isTr ? "AI Token & Tahmini Canlı Maliyet" : "AI Tokens & Est. Live Cost"}
              </div>
              <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>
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
                {isTr ? "Sunucu & Çalışma Zamanı Sağlığı" : "Host & Worker Health"}
              </h2>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                <div>
                  <strong>{isTr ? "İşletim Sistemi / Python:" : "OS / Python:"}</strong>{" "}
                  {analytics.system_health.os} / {analytics.system_health.python_version} (CPU:{" "}
                  {analytics.system_health.cpu_count ?? "N/A"})
                </div>
                <div>
                  <strong>RAM:</strong>{" "}
                  {analytics.system_health.ram_total_mb !== null
                    ? isTr
                      ? `${analytics.system_health.ram_available_mb} MB boş / ${analytics.system_health.ram_total_mb} MB (%${analytics.system_health.ram_used_percent} kullanımda)`
                      : `${analytics.system_health.ram_available_mb} MB free / ${analytics.system_health.ram_total_mb} MB (${analytics.system_health.ram_used_percent}% used)`
                    : isTr
                      ? "Kullanılamıyor"
                      : "Unavailable"}
                </div>
                <div>
                  <strong>Disk:</strong> {analytics.system_health.disk_free_gb}{" "}
                  {isTr ? "GB boş" : "GB free"} / {analytics.system_health.disk_total_gb} GB (
                  {isTr ? `%${analytics.system_health.disk_used_percent}` : `${analytics.system_health.disk_used_percent}%`})
                </div>
                <div>
                  <strong>{isTr ? "Veritabanı:" : "Database:"}</strong>{" "}
                  <code>{analytics.system_health.database_backend}</code> (
                  {analytics.system_health.database_healthy
                    ? isTr
                      ? "SAĞLIKLI"
                      : "HEALTHY"
                    : isTr
                      ? "BOZULMUŞ"
                      : "DEGRADED"}
                  )
                </div>
                <div>
                  <strong>{isTr ? "Hız Sınırlayıcı:" : "Rate Limiter:"}</strong>{" "}
                  <code>{analytics.system_health.rate_limiter_backend}</code> (
                  {analytics.system_health.rate_limiter_healthy
                    ? isTr
                      ? "SAĞLIKLI"
                      : "HEALTHY"
                    : isTr
                      ? "BOZULMUŞ"
                      : "DEGRADED"}
                  )
                </div>
              </div>
            </section>

            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {isTr ? "Sağlayıcıya Göre Entegrasyon Sayıları" : "Integrations by Provider"}
              </h2>
              {Object.keys(analytics.integrations_by_provider).length === 0 ? (
                <p style={{ fontSize: 13, color: "var(--text-muted)" }}>
                  {isTr ? "Henüz bağlı entegrasyon kaydı yok." : "No connected integrations recorded yet."}
                </p>
              ) : (
                <table className="table">
                  <thead>
                    <tr>
                      <th>{isTr ? "Sağlayıcı" : "Provider"}</th>
                      <th>{isTr ? "Adet" : "Count"}</th>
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
              {isTr ? "Ücretsiz Beta Kapasite & Kota Ayarları" : "Free Beta Capacity & Quota Controls"}
            </h2>
            <p style={{ marginTop: 0, fontSize: 13, color: "var(--text-secondary)" }}>
              {isTr
                ? "Bu limitler yalnızca Ücretsiz Beta kullanıcılarına uygulanır; Platform Sahibi tam erişimi korunur."
                : "These limits apply strictly to Free Beta users; Platform Owner full access remains exempt."}
            </p>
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
                {isTr ? "Beta Kayıtları Açık" : "Beta Signups Enabled"}
              </label>
              <div className="field">
                <label>{isTr ? "Maks. Beta Kullanıcısı" : "Max Beta Users"}</label>
                <input
                  type="number"
                  min={1}
                  className="input"
                  value={maxBetaUsers}
                  onChange={(e) => setMaxBetaUsers(Number(e.target.value))}
                />
              </div>
              <div className="field">
                <label>{isTr ? "Kullanıcı Günlük Ajan" : "User Daily Agent Runs"}</label>
                <input
                  type="number"
                  min={1}
                  className="input"
                  value={userDailyAgentRuns}
                  onChange={(e) => setUserDailyAgentRuns(Number(e.target.value))}
                />
              </div>
              <div className="field">
                <label>{isTr ? "Org. Günlük Ajan" : "Org Daily Agent Runs"}</label>
                <input
                  type="number"
                  min={1}
                  className="input"
                  value={orgDailyAgentRuns}
                  onChange={(e) => setOrgDailyAgentRuns(Number(e.target.value))}
                />
              </div>
              <div className="field">
                <label>{isTr ? "Kullanıcı Günlük İş Akışı" : "User Daily Workflows"}</label>
                <input
                  type="number"
                  min={1}
                  className="input"
                  value={userDailyWfRuns}
                  onChange={(e) => setUserDailyWfRuns(Number(e.target.value))}
                />
              </div>
              <div className="field">
                <label>{isTr ? "Maks. Eşzamanlı Çalışma" : "Max Concurrent Runs"}</label>
                <input
                  type="number"
                  min={1}
                  className="input"
                  value={maxConcurrent}
                  onChange={(e) => setMaxConcurrent(Number(e.target.value))}
                />
              </div>
              <div style={{ display: "flex", alignItems: "flex-end" }}>
                <button type="submit" className="btn btn-primary">
                  {t("common.save")}
                </button>
              </div>
            </form>
          </section>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {isTr ? "Destek ve Hata Raporları (Yönetici Takibi)" : "Support & Error Reports (Owner Triage)"}
            </h2>
            {reports.length === 0 ? (
              <EmptyState
                title={isTr ? "Açık destek raporu yok" : "No support reports submitted"}
                description={
                  isTr
                    ? "Kullanıcılar Destek & Tanılama sayfasından rapor gönderdiğinde burada listelenir."
                    : "User-submitted diagnostic reports appear here for triage."
                }
              />
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>{isTr ? "Başlık" : "Title"}</th>
                    <th>{isTr ? "Kategori / Önem" : "Category / Severity"}</th>
                    <th>{t("common.status")}</th>
                    <th>{t("common.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {reports.map((rep) => (
                    <tr key={rep.id}>
                      <td>
                        <strong>{rep.title}</strong>
                        <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                          {rep.description.slice(0, 140)}
                        </div>
                      </td>
                      <td>
                        <code>{rep.category}</code> / <strong>{rep.severity}</strong>
                      </td>
                      <td>
                        <span className="badge badge-neutral">{rep.status}</span>
                      </td>
                      <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="btn"
                          onClick={() => void handleUpdateReportStatus(rep.id, "INVESTIGATING")}
                        >
                          {isTr ? "İncele" : "Investigate"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-primary"
                          onClick={() => void handleUpdateReportStatus(rep.id, "RESOLVED")}
                        >
                          {isTr ? "Çözüldü" : "Resolve"}
                        </button>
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
