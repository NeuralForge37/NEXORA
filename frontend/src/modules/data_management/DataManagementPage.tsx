import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiDownloadCsv, apiRequest, ApiError } from "../../shared/api/client";
import {
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import type { ExportJob, ImportJob, ImportPreview } from "../../shared/types/api";

export function DataManagementPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [entityType, setEntityType] = useState("crm_companies");
  const [dupStrategy, setDupStrategy] = useState("SKIP");
  const [transactional, setTransactional] = useState(true);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [jobs, setJobs] = useState<{ imports: ImportJob[]; exports: ExportJob[] }>({
    imports: [],
    exports: [],
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    if (!hasPermission("data:import")) return;
    setLoading(true);
    try {
      const res = await apiRequest<{ imports: ImportJob[]; exports: ExportJob[] }>("/data/jobs");
      setJobs(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load data jobs.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission]);

  useEffect(() => {
    void loadJobs();
  }, [loadJobs]);

  async function handlePreview(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedFile) return;
    setError(null);
    setSuccess(null);
    const form = new FormData();
    form.append("file", selectedFile);
    form.append("entity_type", entityType);
    form.append("duplicate_strategy", dupStrategy);
    try {
      const res = await apiRequest<ImportPreview>("/data/import/preview", {
        method: "POST",
        body: form,
      });
      setPreview(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "CSV preview failed.");
    }
  }

  async function handleCommit() {
    if (!selectedFile) return;
    setError(null);
    setSuccess(null);
    const form = new FormData();
    form.append("file", selectedFile);
    form.append("entity_type", entityType);
    form.append("duplicate_strategy", dupStrategy);
    form.append("transactional", String(transactional));
    if (activeWorkspace) form.append("workspace_id", activeWorkspace.id);
    try {
      const res = await apiRequest<ImportJob>("/data/import/commit", {
        method: "POST",
        body: form,
      });
      setSuccess(
        `Import job finished with status ${res.data.status}: ${res.data.imported_rows} imported, ${res.data.skipped_rows} skipped, ${res.data.error_rows} errors.`
      );
      setPreview(null);
      await loadJobs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "CSV import failed.");
    }
  }

  async function handleExport(target: string) {
    setError(null);
    try {
      await apiDownloadCsv(`/data/export/${target}`, `nexora_${target}.csv`);
      setSuccess(`Formula-safe CSV exported for ${target}.`);
      await loadJobs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "CSV export failed.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Data Import &amp; Export</h1>
          <p className="page-subtitle">
            Validated UTF-8 CSV imports with preview &amp; transactional rollback, plus formula-safe audited exports.
          </p>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("data:import") && (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>CSV Import Wizard</h2>
          <form className="form-grid" onSubmit={(e) => void handlePreview(e)}>
            <div className="grid-cards">
              <div className="field">
                <label htmlFor="imp-ent">Target Record Type</label>
                <select id="imp-ent" className="select" value={entityType} onChange={(e) => setEntityType(e.target.value)}>
                  <option value="crm_companies">CRM Companies (name, domain, industry)</option>
                  <option value="crm_contacts">CRM Contacts (first_name, last_name, email)</option>
                  <option value="crm_leads">CRM Leads (full_name, email, company_name, source)</option>
                  <option value="ops_tasks">Operations Tasks (title, priority, description)</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="imp-dup">Duplicate Strategy</label>
                <select id="imp-dup" className="select" value={dupStrategy} onChange={(e) => setDupStrategy(e.target.value)}>
                  <option value="SKIP">Skip duplicates (preserve existing)</option>
                  <option value="ERROR">Treat duplicates as errors</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="imp-file">CSV File (UTF-8, max 2 MB / 2,000 rows)</label>
                <input
                  id="imp-file"
                  type="file"
                  accept=".csv,text/csv"
                  className="input"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                />
              </div>
            </div>

            <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input type="checkbox" checked={transactional} onChange={(e) => setTransactional(e.target.checked)} />
              <span>Transactional mode (roll back entire import if any row has an error)</span>
            </label>

            <div style={{ display: "flex", gap: 8 }}>
              <button type="submit" className="btn btn-primary" disabled={!selectedFile}>
                Preview &amp; Validate
              </button>
              {preview && (
                <button type="button" className="btn btn-primary" onClick={() => void handleCommit()}>
                  Commit Import ({preview.valid_rows} valid rows)
                </button>
              )}
            </div>
          </form>

          {preview && (
            <div style={{ marginTop: 16 }}>
              <h3>Preview Summary ({preview.filename})</h3>
              <p>
                Total: {preview.total_rows} · Valid: {preview.valid_rows} · Duplicates:{" "}
                {preview.duplicate_rows} · Errors: {preview.error_rows}
              </p>
              {preview.errors.length > 0 && (
                <div className="alert alert-error">
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {preview.errors.map((er, idx) => (
                      <li key={idx}>
                        Row {er.row_number} ({er.field}): {er.message}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {hasPermission("data:export") && (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Formula-Safe CSV Exports</h2>
          <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>
            Every export is tenant-scoped, sanitized against spreadsheet formula injection, and logged to the Audit Trail.
          </p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {[
              ["crm_companies", "Export Companies"],
              ["crm_contacts", "Export Contacts"],
              ["crm_leads", "Export Leads"],
              ["crm_opportunities", "Export Opportunities"],
              ["ops_tasks", "Export Tasks"],
            ].map(([key, label]) => (
              <button key={key} type="button" className="btn" onClick={() => void handleExport(key)}>
                {label}
              </button>
            ))}
          </div>
        </section>
      )}

      {loading ? (
        <LoadingState label="Loading job history..." />
      ) : (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Recent Import Jobs</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Time</th><th>Entity</th><th>File</th><th>Status</th><th>Imported / Errors</th></tr>
              </thead>
              <tbody>
                {jobs.imports.map((j) => (
                  <tr key={j.id}>
                    <td>{new Date(j.created_at).toLocaleString()}</td>
                    <td className="mono">{j.entity_type}</td>
                    <td>{j.filename}</td>
                    <td><span className="badge badge-neutral">{j.status}</span></td>
                    <td className="mono">{j.imported_rows} / {j.error_rows}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
