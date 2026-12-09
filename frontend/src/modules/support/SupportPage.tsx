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
import type { SupportReportItem, SupportSystemStatus } from "../../shared/types/api";

export function SupportPage() {
  const { activeWorkspace } = useAuth();
  const { locale, t } = useLocale();
  const isTr = locale === "tr";

  const [statusData, setStatusData] = useState<SupportSystemStatus | null>(null);
  const [reports, setReports] = useState<SupportReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [category, setCategory] = useState("GENERAL");
  const [severity, setSeverity] = useState("MEDIUM");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [execRef, setExecRef] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [stRes, repRes] = await Promise.all([
        apiRequest<SupportSystemStatus>(`/support/status?lang=${locale}`),
        apiRequest<SupportReportItem[]>("/support/reports"),
      ]);
      setStatusData(stRes.data);
      setReports(repRes.data);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : isTr
          ? "Destek ve tanılama verileri yüklenemedi."
          : "Failed to load support diagnostics."
      );
    } finally {
      setLoading(false);
    }
  }, [isTr, locale]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleSubmitReport(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<SupportReportItem>("/support/reports", {
        method: "POST",
        body: JSON.stringify({
          category,
          severity,
          title,
          description,
          workspace_id: activeWorkspace?.id ?? null,
          execution_reference_id: execRef.trim() || null,
          route_path: window.location.pathname,
        }),
      });
      setTitle("");
      setDescription("");
      setExecRef("");
      setSuccess(
        isTr
          ? "Destek raporunuz güvenli tanılama üst verileriyle gönderildi (olası API anahtarları otomatik maskelendi)."
          : "Support report submitted with sanitized diagnostic metadata (any sensitive tokens automatically redacted)."
      );
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : isTr
          ? "Destek raporu gönderilemedi."
          : "Failed to submit support report."
      );
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.support.title")}</h1>
          <p className="page-subtitle">{t("page.support.subtitle")}</p>
        </div>
        <button type="button" className="btn" onClick={() => void loadData()}>
          {t("common.refresh")}
        </button>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading ? (
        <LoadingState label={t("common.loading")} />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          {statusData && (
            <div className="grid-cards">
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 16 }}>
                  {isTr ? "Sistem Durumu" : "System Status"} —{" "}
                  <span className="badge badge-neutral">{statusData.overall_status}</span>
                </h2>
                <div style={{ display: "grid", gap: 8 }}>
                  {statusData.components.map((comp) => (
                    <div
                      key={comp.name}
                      style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}
                    >
                      <span>{comp.name}</span>
                      <strong>{comp.status}</strong>
                    </div>
                  ))}
                </div>
              </section>

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 16 }}>
                  {isTr ? "Sorun Giderme Rehberi" : "Troubleshooting Guidance"}
                </h2>
                <div style={{ display: "grid", gap: 10 }}>
                  {statusData.troubleshooting.map((item) => (
                    <div key={item.code} style={{ fontSize: 13 }}>
                      <strong>{item.title}</strong>
                      <p style={{ margin: "2px 0 0", color: "var(--text-secondary)" }}>
                        {item.guidance}
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {isTr ? "Hata veya Destek Raporu Gönder" : "Submit Support or Error Report"}
            </h2>
            <p style={{ marginTop: 0, fontSize: 12, color: "var(--text-muted)" }}>
              {isTr
                ? "Güvenlik notu: API anahtarları, parolalar veya özel belgeler paylaşmayın. Sunucu olası sırları otomatik olarak maskeler."
                : "Security notice: Never paste API keys, passwords, or private documents. The server automatically redacts detected secrets."}
            </p>
            <form className="form-grid" onSubmit={(e) => void handleSubmitReport(e)}>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  <option value="GENERAL">{isTr ? "Genel" : "General"}</option>
                  <option value="AGENT_FAILURE">{isTr ? "AI Ajan Hatası" : "Agent Failure"}</option>
                  <option value="WORKFLOW_FAILURE">{isTr ? "İş Akışı Hatası" : "Workflow Failure"}</option>
                  <option value="BYOK_CREDENTIAL">{isTr ? "BYOK Anahtarı" : "BYOK Credential"}</option>
                  <option value="INTEGRATION">{isTr ? "Entegrasyon" : "Integration"}</option>
                  <option value="QUOTA_LIMIT">{isTr ? "Kota / Limit" : "Quota Limit"}</option>
                  <option value="SECURITY">{isTr ? "Güvenlik" : "Security"}</option>
                </select>
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                >
                  <option value="LOW">{isTr ? "Düşük" : "Low"}</option>
                  <option value="MEDIUM">{isTr ? "Orta" : "Medium"}</option>
                  <option value="HIGH">{isTr ? "Yüksek" : "High"}</option>
                  <option value="CRITICAL">{isTr ? "Kritik" : "Critical"}</option>
                </select>
                <input
                  className="input"
                  style={{ flex: 1, minWidth: 200 }}
                  placeholder={isTr ? "İsteğe bağlı Çalıştırma / Hata ID" : "Optional Execution / Run Reference ID"}
                  value={execRef}
                  onChange={(e) => setExecRef(e.target.value)}
                />
              </div>
              <input
                className="input"
                required
                minLength={4}
                placeholder={isTr ? "Kısa başlık" : "Short issue summary"}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
              <textarea
                className="input"
                required
                minLength={8}
                rows={3}
                placeholder={isTr ? "Karşılaştığınız adımları ve hata mesajını açıklayın..." : "Describe the steps and safe error details..."}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
              <div>
                <button type="submit" className="btn btn-primary">
                  {isTr ? "Raporu Gönder" : "Submit Report"}
                </button>
              </div>
            </form>
          </section>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {isTr ? "Organizasyon Destek Geçmişi" : "Organization Support Reports"}
            </h2>
            {reports.length === 0 ? (
              <EmptyState
                title={isTr ? "Henüz destek raporu yok" : "No reports submitted yet"}
                description={
                  isTr
                    ? "Gönderdiğiniz tüm hata ve destek kayıtları burada takip edilir."
                    : "Submitted diagnostic reports for your organization appear here."
                }
              />
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>{isTr ? "Başlık" : "Title"}</th>
                    <th>{isTr ? "Kategori" : "Category"}</th>
                    <th>{isTr ? "Referans" : "Reference"}</th>
                    <th>{t("common.status")}</th>
                  </tr>
                </thead>
                <tbody>
                  {reports.map((rep) => (
                    <tr key={rep.id}>
                      <td>
                        <strong>{rep.title}</strong>
                        <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                          {rep.description}
                        </div>
                      </td>
                      <td><code>{rep.category}</code></td>
                      <td><code>{rep.execution_reference_id ?? "—"}</code></td>
                      <td><span className="badge badge-neutral">{rep.status}</span></td>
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
