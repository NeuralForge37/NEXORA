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
import type {
  EvalCompareResult,
  EvalDataset,
  EvalRun,
} from "../../shared/types/api";

export function EvaluationsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Dataset form
  const [dsName, setDsName] = useState("");
  const [dsDesc, setDsDesc] = useState("");

  // Case form
  const [selectedDsId, setSelectedDsId] = useState("");
  const [caseName, setCaseName] = useState("");
  const [caseInput, setCaseInput] = useState("");
  const [caseKeywords, setCaseKeywords] = useState("simulation");
  const [requireStructured, setRequireStructured] = useState(true);
  const [isInjection, setIsInjection] = useState(false);

  // Compare state
  const [baselineRunId, setBaselineRunId] = useState("");
  const [candidateRunId, setCandidateRunId] = useState("");
  const [compareRes, setCompareRes] = useState<EvalCompareResult | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dsRes, runsRes] = await Promise.all([
        apiRequest<EvalDataset[]>("/evals/datasets"),
        apiRequest<EvalRun[]>("/evals/runs?limit=20"),
      ]);
      setDatasets(dsRes.data);
      setRuns(runsRes.data);
      if (!selectedDsId && dsRes.data.length > 0) {
        setSelectedDsId(dsRes.data[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to load evaluation data.", "Değerlendirme verileri yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [selectedDsId, tx]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateDataset(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiRequest<EvalDataset>("/evals/datasets", {
        method: "POST",
        body: JSON.stringify({
          name: dsName,
          description: dsDesc,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setNotice(tx(`Created evaluation dataset "${res.data.name}".`, `"${res.data.name}" değerlendirme veri seti oluşturuldu.`));
      setDsName("");
      setDsDesc("");
      setSelectedDsId(res.data.id);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to create dataset.", "Veri seti oluşturulamadı."));
    }
  }

  async function handleAddCase(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedDsId) return;
    setError(null);
    try {
      const keywords = caseKeywords
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);
      await apiRequest(`/evals/datasets/${selectedDsId}/cases`, {
        method: "POST",
        body: JSON.stringify({
          name: caseName,
          input_text: caseInput,
          expected_keywords: keywords,
          require_structured_output: requireStructured,
          is_injection_test: isInjection,
        }),
      });
      setNotice(tx(`Added evaluation case "${caseName}".`, `"${caseName}" değerlendirme vakası eklendi.`));
      setCaseName("");
      setCaseInput("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to add evaluation case.", "Değerlendirme vakası eklenemedi."));
    }
  }

  async function handleRunEval() {
    if (!selectedDsId) return;
    setError(null);
    try {
      const res = await apiRequest<EvalRun>("/evals/runs", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: selectedDsId,
          provider: "simulation",
        }),
      });
      setNotice(
        tx(
          `Evaluation run completed (${res.data.evaluation_category}): ${res.data.passed_cases}/${res.data.total_cases} passed (${res.data.pass_rate}%).`,
          `Değerlendirme çalıştırması tamamlandı (${res.data.evaluation_category}): ${res.data.passed_cases}/${res.data.total_cases} geçti (%${res.data.pass_rate}).`
        )
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Evaluation run failed.", "Değerlendirme çalıştırması başarısız."));
    }
  }

  async function handleCompareRuns() {
    if (!baselineRunId || !candidateRunId) return;
    setError(null);
    try {
      const res = await apiRequest<EvalCompareResult>(
        `/evals/compare?baseline_run_id=${encodeURIComponent(baselineRunId)}&candidate_run_id=${encodeURIComponent(candidateRunId)}`
      );
      setCompareRes(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Run comparison failed.", "Çalıştırma karşılaştırması başarısız."));
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.evaluations.title")}</h1>
          <p className="page-subtitle">
            {t("page.evaluations.subtitle")}
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--accent)" }}>
          {notice}
        </div>
      )}

      {loading ? (
        <LoadingState label={tx("Loading evaluation datasets & runs...", "Değerlendirme veri setleri ve çalıştırmaları yükleniyor...")} />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          {hasPermission("evals:run") && (
            <div className="grid-cards">
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Create Evaluation Dataset", "Değerlendirme Veri Seti Oluştur")}</h2>
                <form
                  onSubmit={(e) => void handleCreateDataset(e)}
                  style={{ display: "grid", gap: 8 }}
                >
                  <input
                    className="input"
                    placeholder={tx("Dataset name (e.g. Support Safety & Schema Suite)", "Veri seti adı (örn. Destek Güvenlik ve Şema Paketi)")}
                    value={dsName}
                    onChange={(e) => setDsName(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder={tx("Description", "Açıklama")}
                    value={dsDesc}
                    onChange={(e) => setDsDesc(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary">
                    {tx("Create Dataset", "Veri Seti Oluştur")}
                  </button>
                </form>
              </section>

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Add Test Case & Execute Run", "Test Vakası Ekle ve Çalıştır")}</h2>
                <form onSubmit={(e) => void handleAddCase(e)} style={{ display: "grid", gap: 8 }}>
                  <select
                    className="select"
                    value={selectedDsId}
                    onChange={(e) => setSelectedDsId(e.target.value)}
                  >
                    <option value="">{tx("Select dataset...", "Veri seti seçin...")}</option>
                    {datasets.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} ({d.case_count} {tx("cases", "vaka")})
                      </option>
                    ))}
                  </select>
                  <input
                    className="input"
                    placeholder={tx("Case name", "Vaka adı")}
                    value={caseName}
                    onChange={(e) => setCaseName(e.target.value)}
                    required
                  />
                  <textarea
                    className="input"
                    rows={2}
                    placeholder={tx("Test case input text...", "Test vakası girdi metni...")}
                    value={caseInput}
                    onChange={(e) => setCaseInput(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder={tx("Expected keywords (comma separated)", "Beklenen anahtar kelimeler (virgülle ayrılmış)")}
                    value={caseKeywords}
                    onChange={(e) => setCaseKeywords(e.target.value)}
                  />
                  <div style={{ display: "flex", gap: 14, fontSize: 13 }}>
                    <label style={{ display: "flex", gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={requireStructured}
                        onChange={(e) => setRequireStructured(e.target.checked)}
                      />
                      <span>{tx("Require structured JSON", "Yapılandırılmış JSON zorunlu")}</span>
                    </label>
                    <label style={{ display: "flex", gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={isInjection}
                        onChange={(e) => setIsInjection(e.target.checked)}
                      />
                      <span>{tx("Injection safety test", "Enjeksiyon güvenlik testi")}</span>
                    </label>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="submit" className="btn" disabled={!selectedDsId}>
                      {tx("Add Case", "Vaka Ekle")}
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!selectedDsId}
                      onClick={() => void handleRunEval()}
                    >
                      {tx("Run Offline Evaluation", "Çevrimdışı Değerlendirmeyi Çalıştır")}
                    </button>
                  </div>
                </form>
              </section>
            </div>
          )}

          {runs.length >= 2 && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Regression Comparison", "Regresyon Karşılaştırması")}</h2>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={baselineRunId}
                  onChange={(e) => setBaselineRunId(e.target.value)}
                >
                  <option value="">{tx("Baseline run...", "Temel çalıştırma...")}</option>
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.id.slice(0, 8)} • {r.pass_rate}% ({r.evaluation_category})
                    </option>
                  ))}
                </select>
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={candidateRunId}
                  onChange={(e) => setCandidateRunId(e.target.value)}
                >
                  <option value="">{tx("Candidate run...", "Aday çalıştırma...")}</option>
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.id.slice(0, 8)} • {r.pass_rate}% ({r.evaluation_category})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!baselineRunId || !candidateRunId}
                  onClick={() => void handleCompareRuns()}
                >
                  {tx("Compare Runs", "Çalıştırmaları Karşılaştır")}
                </button>
              </div>
              {compareRes && (
                <div style={{ marginTop: 10, fontSize: 13 }}>
                  <strong>
                    {tx("Pass rate delta:", "Başarı oranı farkı:")} {compareRes.pass_rate_delta >= 0 ? "+" : ""}
                    {compareRes.pass_rate_delta}% | {tx("Regressions:", "Regresyonlar:")} {compareRes.regressions_count} |{" "}
                    {tx("Improvements:", "İyileştirmeler:")} {compareRes.improvements_count}
                  </strong>
                </div>
              )}
            </section>
          )}

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Evaluation Runs", "Değerlendirme Çalıştırmaları")}</h2>
            {runs.length === 0 ? (
              <EmptyState
                title={tx("No evaluation runs recorded", "Kayıtlı değerlendirme çalıştırması yok")}
                description={tx("Create a dataset, add test cases, and execute an offline evaluation run above.", "Yukarıdan bir veri seti oluşturun, test vakaları ekleyin ve çevrimdışı değerlendirme çalıştırın.")}
              />
            ) : (
              <div style={{ display: "grid", gap: 12 }}>
                {runs.map((run) => (
                  <div
                    key={run.id}
                    style={{
                      padding: 12,
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-sm)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap" }}>
                      <strong>
                        {run.passed_cases}/{run.total_cases} {tx("Passed", "Geçti")} ({run.pass_rate}%)
                      </strong>
                      <span className="badge badge-neutral">{run.evaluation_category}</span>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                      {run.disclaimer}
                    </div>
                    <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 13 }}>
                      {run.results.map((r) => (
                        <li key={r.id}>
                          <strong>{r.case_name}:</strong> {r.passed ? "PASS" : "FAIL"} ({tx("score", "puan")}{" "}
                          {r.score})
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </>
  );
}
