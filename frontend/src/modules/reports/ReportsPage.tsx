import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiDownloadCsv, apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { BusinessReport } from "../../shared/types/api";

const REPORT_OPTIONS = [
  { key: "sales-pipeline", en: "Sales Pipeline Report", tr: "Satış Hunisi Raporu" },
  { key: "lead-conversion", en: "Lead Conversion Report", tr: "Aday Dönüşüm Raporu" },
  { key: "accounts", en: "Customer Accounts Report", tr: "Müşteri Hesapları Raporu" },
  { key: "task-performance", en: "Task Completion & Overdue Report", tr: "Görev Tamamlama ve Gecikme Raporu" },
  { key: "operational-summary", en: "Operational Performance Summary", tr: "Operasyonel Performans Özeti" },
  { key: "reliability-and-ai", en: "Reliability & AI Telemetry Report", tr: "Güvenilirlik ve AI Telemetri Raporu" },
];

export function ReportsPage() {
  const { hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [reportKey, setReportKey] = useState("sales-pipeline");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [report, setReport] = useState<BusinessReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const buildQuery = useCallback(() => {
    const params = new URLSearchParams();
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    return params.toString() ? `?${params.toString()}` : "";
  }, [dateFrom, dateTo]);

  const loadReport = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<BusinessReport>(`/reports/${reportKey}${buildQuery()}`);
      setReport(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to generate report.", "Rapor oluşturulamadı."));
    } finally {
      setLoading(false);
    }
  }, [buildQuery, reportKey, tx]);

  useEffect(() => {
    void loadReport();
  }, [loadReport]);

  async function handleExport() {
    setError(null);
    setSuccess(null);
    try {
      await apiDownloadCsv(
        `/reports/${reportKey}/export${buildQuery()}`,
        `nexora_report_${reportKey}.csv`
      );
      setSuccess(tx("Report CSV exported and audited.", "Rapor CSV dışa aktarıldı ve denetim kaydına işlendi."));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to export report.", "Rapor dışa aktarılamadı."));
    }
  }

  const columns = report && report.rows.length > 0 ? Object.keys(report.rows[0]) : [];

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.reports.title")}</h1>
          <p className="page-subtitle">
            {t("page.reports.subtitle")}
          </p>
        </div>
        <div className="topbar-controls">
          <select
            aria-label={tx("Select report", "Rapor seçin")}
            className="select"
            style={{ width: "auto" }}
            value={reportKey}
            onChange={(e) => setReportKey(e.target.value)}
          >
            {REPORT_OPTIONS.map((opt) => (
              <option key={opt.key} value={opt.key}>{tx(opt.en, opt.tr)}</option>
            ))}
          </select>
          <input aria-label={tx("From date", "Başlangıç tarihi")} type="date" className="input" style={{ width: "auto" }} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          <input aria-label={tx("To date", "Bitiş tarihi")} type="date" className="input" style={{ width: "auto" }} value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          <button type="button" className="btn btn-primary" onClick={() => void loadReport()}>
            {tx("Run Report", "Raporu Çalıştır")}
          </button>
          {hasPermission("reports:export") && (
            <button type="button" className="btn" onClick={() => void handleExport()}>
              {tx("Export CSV", "CSV Dışa Aktar")}
            </button>
          )}
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading || !report ? (
        <LoadingState label={tx("Generating business report...", "İş raporu oluşturuluyor...")} />
      ) : (
        <>
          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {tx(`Report Data (${report.rows.length} rows)`, `Rapor Verileri (${report.rows.length} satır)`)}
            </h2>
            {report.rows.length === 0 ? (
              <EmptyState title={tx("No records in range", "Bu aralıkta kayıt yok")} description={tx("Adjust your date range or add CRM/Operations data.", "Tarih aralığını ayarlayın veya CRM/Operasyon verisi ekleyin.")} />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {columns.map((col) => (
                        <th key={col}>{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {report.rows.map((row, idx) => (
                      <tr key={idx}>
                        {columns.map((col) => (
                          <td key={col} className="mono">
                            {String(row[col] ?? "")}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <div className="grid-cards">
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 15 }}>{tx("Metric Definitions", "Metrik Tanımları")}</h2>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {Object.entries(report.metric_definitions).map(([k, desc]) => (
                  <li key={k}>
                    <strong className="mono">{k}:</strong> {desc}
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 15 }}>{tx("Unavailable Metrics (Honest Scope)", "Kullanılamayan Metrikler (Dürüst Kapsam)")}</h2>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {report.unavailable_metrics.map((u) => (
                  <li key={u}>{u}</li>
                ))}
              </ul>
            </section>
          </div>
        </>
      )}
    </>
  );
}
