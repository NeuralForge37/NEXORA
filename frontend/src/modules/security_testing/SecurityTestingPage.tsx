import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { SecurityTestRunItem } from "../../shared/types/api";

export function SecurityTestingPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [runs, setRuns] = useState<SecurityTestRunItem[]>([]);
  const [selectedRun, setSelectedRun] = useState<SecurityTestRunItem | null>(null);
  const [categories, setCategories] = useState<Array<{ category: string; label: string }>>([]);
  const [selectedCats, setSelectedCats] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [catRes, runRes] = await Promise.all([
        apiRequest<{ items: Array<{ category: string; label: string }> }>(
          "/security-testing/categories"
        ),
        apiRequest<{ items: SecurityTestRunItem[] }>("/security-testing/runs"),
      ]);
      setCategories(catRes.data.items);
      setRuns(runRes.data.items);
      if (runRes.data.items.length > 0 && !selectedRun) {
        const detail = await apiRequest<SecurityTestRunItem>(
          `/security-testing/runs/${runRes.data.items[0].id}`
        );
        setSelectedRun(detail.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Security Testing Center.");
    } finally {
      setLoading(false);
    }
  }, [selectedRun]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  function toggleCategory(cat: string) {
    setSelectedCats((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  }

  async function handleRunSuite() {
    setRunning(true);
    setError(null);
    try {
      const res = await apiRequest<SecurityTestRunItem>("/security-testing/runs", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          suite_name: "NEXORA Controlled Internal Security Scan",
          categories: selectedCats.length > 0 ? selectedCats : null,
        }),
      });
      setSelectedRun(res.data);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to execute security suite.");
    } finally {
      setRunning(false);
    }
  }

  async function openRun(id: string) {
    setError(null);
    try {
      const res = await apiRequest<SecurityTestRunItem>(`/security-testing/runs/${id}`);
      setSelectedRun(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to fetch security run.");
    }
  }

  if (loading) return <LoadingState label={tx("Loading Internal Security Testing Center...", "Dahili Güvenlik Test Merkezi yükleniyor...")} />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>{t("page.securityTesting.title")}</h1>
          <p className="muted">
            {t("page.securityTesting.subtitle")}
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}

      {hasPermission("security:run") && (
        <section className="card" style={{ marginBottom: 16 }}>
          <h2>{tx("Run Controlled Security Suite", "Kontrollü Güvenlik Paketini Çalıştır")}</h2>
          <p className="muted">
            {tx(
              "Leave all unchecked to execute all 10 categories; unselected categories are honestly recorded as NOT_TESTED.",
              "10 kategorinin tamamını çalıştırmak için tümünü işaretsiz bırakın; seçilmeyen kategoriler dürüstçe NOT_TESTED olarak kaydedilir."
            )}
          </p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 6, marginBottom: 12 }}>
            {categories.map((c) => (
              <label key={c.category} style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={selectedCats.includes(c.category)}
                  onChange={() => toggleCategory(c.category)}
                />
                {c.label}
              </label>
            ))}
          </div>
          <button type="button" className="btn btn-primary" disabled={running} onClick={() => void handleRunSuite()}>
            {running
              ? tx("Executing Internal Checks...", "Dahili Kontroller Çalıştırılıyor...")
              : tx("Run Internal Security Suite", "Dahili Güvenlik Paketini Çalıştır")}
          </button>
        </section>
      )}

      {selectedRun && (
        <section className="card" style={{ marginBottom: 16 }}>
          <h2>
            {tx("Run Results", "Çalıştırma Sonuçları")} — {selectedRun.suite_name} ({tx("Risk", "Risk")}: {selectedRun.overall_risk_level})
          </h2>
          <p className="muted">
            PASS: <strong>{selectedRun.passed_count}</strong> | FAIL: <strong>{selectedRun.failed_count}</strong> | WARNING: <strong>{selectedRun.warning_count}</strong> | NOT_TESTED: <strong>{selectedRun.not_tested_count}</strong>
          </p>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Category", "Kategori")}</th>
                  <th>{tx("Check", "Kontrol")}</th>
                  <th>{t("common.status")}</th>
                  <th>{tx("Severity", "Önem")}</th>
                  <th>{tx("Executed", "Çalıştırıldı")}</th>
                  <th>{tx("Remediation", "Düzeltme")}</th>
                </tr>
              </thead>
              <tbody>
                {selectedRun.results.map((r) => (
                  <tr key={r.id}>
                    <td>{r.category}</td>
                    <td>{r.title}</td>
                    <td><strong>{r.status}</strong></td>
                    <td>{r.severity}</td>
                    <td>{r.executed ? tx("Yes", "Evet") : tx("No", "Hayır")}</td>
                    <td>{r.remediation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="card">
        <h2>{tx(`Historical Security Runs (${runs.length})`, `Geçmiş Güvenlik Çalıştırmaları (${runs.length})`)}</h2>
        {runs.length === 0 ? (
          <EmptyState title={tx("No security runs yet", "Henüz güvenlik çalıştırması yok")} description={tx("Execute the internal security suite to collect evidence.", "Kanıt toplamak için dahili güvenlik paketini çalıştırın.")} />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Suite", "Paket")}</th>
                  <th>{tx("Passed / Total", "Geçen / Toplam")}</th>
                  <th>{tx("Failed", "Başarısız")}</th>
                  <th>{tx("Not Tested", "Test Edilmedi")}</th>
                  <th>{tx("Risk", "Risk")}</th>
                  <th>{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td>{run.suite_name}</td>
                    <td className="mono">{run.passed_count} / {run.total_checks}</td>
                    <td className="mono">{run.failed_count}</td>
                    <td className="mono">{run.not_tested_count}</td>
                    <td>{run.overall_risk_level}</td>
                    <td>
                      <button type="button" className="btn" onClick={() => void openRun(run.id)}>{t("common.inspect")}</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
