import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiDownloadCsv, apiRequest, ApiError } from "../../shared/api/client";
import {
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { ExportJob, ImportJob, ImportPreview } from "../../shared/types/api";

export function DataManagementPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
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
      setError(err instanceof ApiError ? err.message : tx("Failed to load data jobs.", "Veri işleri yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [hasPermission, tx]);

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
      setError(err instanceof ApiError ? err.message : tx("CSV preview failed.", "CSV önizleme başarısız."));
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
        tx(
          `Import job finished with status ${res.data.status}: ${res.data.imported_rows} imported, ${res.data.skipped_rows} skipped, ${res.data.error_rows} errors.`,
          `İçe aktarma tamamlandı (${res.data.status}): ${res.data.imported_rows} aktarıldı, ${res.data.skipped_rows} atlandı, ${res.data.error_rows} hata.`
        )
      );
      setPreview(null);
      await loadJobs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("CSV import failed.", "CSV içe aktarma başarısız."));
    }
  }

  async function handleExport(target: string) {
    setError(null);
    try {
      await apiDownloadCsv(`/data/export/${target}`, `nexora_${target}.csv`);
      setSuccess(tx(`Formula-safe CSV exported for ${target}.`, `${target} için formül-güvenli CSV dışa aktarıldı.`));
      await loadJobs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("CSV export failed.", "CSV dışa aktarma başarısız."));
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.data.title")}</h1>
          <p className="page-subtitle">
            {t("page.data.subtitle")}
          </p>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("data:import") && (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("CSV Import Wizard", "CSV İçe Aktarma Sihirbazı")}</h2>
          <form className="form-grid" onSubmit={(e) => void handlePreview(e)}>
            <div className="grid-cards">
              <div className="field">
                <label htmlFor="imp-ent">{tx("Target Record Type", "Hedef Kayıt Türü")}</label>
                <select id="imp-ent" className="select" value={entityType} onChange={(e) => setEntityType(e.target.value)}>
                  <option value="crm_companies">{tx("CRM Companies (name, domain, industry)", "CRM Şirketleri (name, domain, industry)")}</option>
                  <option value="crm_contacts">{tx("CRM Contacts (first_name, last_name, email)", "CRM Kişileri (first_name, last_name, email)")}</option>
                  <option value="crm_leads">{tx("CRM Leads (full_name, email, company_name, source)", "CRM Adayları (full_name, email, company_name, source)")}</option>
                  <option value="ops_tasks">{tx("Operations Tasks (title, priority, description)", "Operasyon Görevleri (title, priority, description)")}</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="imp-dup">{tx("Duplicate Strategy", "Yinelenen Kayıt Stratejisi")}</label>
                <select id="imp-dup" className="select" value={dupStrategy} onChange={(e) => setDupStrategy(e.target.value)}>
                  <option value="SKIP">{tx("Skip duplicates (preserve existing)", "Yinelenenleri atla (mevcut kaydı koru)")}</option>
                  <option value="ERROR">{tx("Treat duplicates as errors", "Yinelenenleri hata say")}</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="imp-file">{tx("CSV File (UTF-8, max 2 MB / 2,000 rows)", "CSV Dosyası (UTF-8, maks 2 MB / 2.000 satır)")}</label>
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
              <span>{tx("Transactional mode (roll back entire import if any row has an error)", "İşlemsel mod (herhangi bir satır hatalıysa tüm aktarımı geri al)")}</span>
            </label>

            <div style={{ display: "flex", gap: 8 }}>
              <button type="submit" className="btn btn-primary" disabled={!selectedFile}>
                {tx("Preview & Validate", "Önizle ve Doğrula")}
              </button>
              {preview && (
                <button type="button" className="btn btn-primary" onClick={() => void handleCommit()}>
                  {tx(`Commit Import (${preview.valid_rows} valid rows)`, `Aktarımı Onayla (${preview.valid_rows} geçerli satır)`)}
                </button>
              )}
            </div>
          </form>

          {preview && (
            <div style={{ marginTop: 16 }}>
              <h3>{tx("Preview Summary", "Önizleme Özeti")} ({preview.filename})</h3>
              <p>
                {tx("Total", "Toplam")}: {preview.total_rows} · {tx("Valid", "Geçerli")}: {preview.valid_rows} · {tx("Duplicates", "Yinelenen")}:{" "}
                {preview.duplicate_rows} · {tx("Errors", "Hatalar")}: {preview.error_rows}
              </p>
              {preview.errors.length > 0 && (
                <div className="alert alert-error">
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {preview.errors.map((er, idx) => (
                      <li key={idx}>
                        {tx("Row", "Satır")} {er.row_number} ({er.field}): {er.message}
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
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Formula-Safe CSV Exports", "Formül-Güvenli CSV Dışa Aktarımları")}</h2>
          <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>
            {tx(
              "Every export is tenant-scoped, sanitized against spreadsheet formula injection, and logged to the Audit Trail.",
              "Her dışa aktarım kiracı-kapsamlıdır, tablo formül enjeksiyonuna karşı temizlenir ve Denetim Kaydına işlenir."
            )}
          </p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {[
              ["crm_companies", tx("Export Companies", "Şirketleri Dışa Aktar")],
              ["crm_contacts", tx("Export Contacts", "Kişileri Dışa Aktar")],
              ["crm_leads", tx("Export Leads", "Adayları Dışa Aktar")],
              ["crm_opportunities", tx("Export Opportunities", "Fırsatları Dışa Aktar")],
              ["ops_tasks", tx("Export Tasks", "Görevleri Dışa Aktar")],
            ].map(([key, label]) => (
              <button key={key} type="button" className="btn" onClick={() => void handleExport(key)}>
                {label}
              </button>
            ))}
          </div>
        </section>
      )}

      {loading ? (
        <LoadingState label={tx("Loading job history...", "İş geçmişi yükleniyor...")} />
      ) : (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Recent Import Jobs", "Son İçe Aktarma İşleri")}</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>{t("common.time")}</th><th>{tx("Entity", "Kayıt Türü")}</th><th>{tx("File", "Dosya")}</th><th>{t("common.status")}</th><th>{tx("Imported / Errors", "Aktarılan / Hata")}</th></tr>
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
