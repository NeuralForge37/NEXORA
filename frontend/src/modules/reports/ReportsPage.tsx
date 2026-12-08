import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiDownloadCsv, apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import type { BusinessReport } from "../../shared/types/api";

const REPORT_OPTIONS = [
  { key: "sales-pipeline", label: "Sales Pipeline Report" },
  { key: "lead-conversion", label: "Lead Conversion Report" },
  { key: "accounts", label: "Customer Accounts Report" },
  { key: "task-performance", label: "Task Completion & Overdue Report" },
  { key: "operational-summary", label: "Operational Performance Summary" },
  { key: "reliability-and-ai", label: "Reliability & AI Telemetry Report" },
];

export function ReportsPage() {
  const { hasPermission } = useAuth();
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
      setError(err instanceof ApiError ? err.message : "Failed to generate report.");
    } finally {
      setLoading(false);
    }
  }, [buildQuery, reportKey]);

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
      setSuccess("Report CSV exported and audited.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to export report.");
    }
  }

  const columns = report && report.rows.length > 0 ? Object.keys(report.rows[0]) : [];

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Business Reporting &amp; Analytics</h1>
          <p className="page-subtitle">
            Deterministic historical business reports with transparent metric definitions and audited CSV export.
          </p>
        </div>
        <div className="topbar-controls">
          <select
            aria-label="Select report"
            className="select"
            style={{ width: "auto" }}
            value={reportKey}
            onChange={(e) => setReportKey(e.target.value)}
          >
            {REPORT_OPTIONS.map((opt) => (
              <option key={opt.key} value={opt.key}>{opt.label}</option>
            ))}
          </select>
          <input aria-label="From date" type="date" className="input" style={{ width: "auto" }} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          <input aria-label="To date" type="date" className="input" style={{ width: "auto" }} value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          <button type="button" className="btn btn-primary" onClick={() => void loadReport()}>
            Run Report
          </button>
          {hasPermission("reports:export") && (
            <button type="button" className="btn" onClick={() => void handleExport()}>
              Export CSV
            </button>
          )}
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading || !report ? (
        <LoadingState label="Generating business report..." />
      ) : (
        <>
          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Report Data ({report.rows.length} rows)</h2>
            {report.rows.length === 0 ? (
              <EmptyState title="No records in range" description="Adjust your date range or add CRM/Operations data." />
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
              <h2 style={{ marginTop: 0, fontSize: 15 }}>Metric Definitions</h2>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {Object.entries(report.metric_definitions).map(([k, desc]) => (
                  <li key={k}>
                    <strong className="mono">{k}:</strong> {desc}
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 15 }}>Unavailable Metrics (Honest Scope)</h2>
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
