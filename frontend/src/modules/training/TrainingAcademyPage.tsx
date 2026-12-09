import { useCallback, useEffect, useState } from "react";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  AdoptionSummaryData,
  TrainingModuleItem,
} from "../../shared/types/api";

export function TrainingAcademyPage() {
  const { locale, t, tx } = useLocale();
  const [modules, setModules] = useState<TrainingModuleItem[]>([]);
  const [summary, setSummary] = useState<AdoptionSummaryData | null>(null);
  const [department, setDepartment] = useState("Operations");
  const [loading, setLoading] = useState(true);
  const [savingSlug, setSavingSlug] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [modRes, sumRes] = await Promise.all([
        apiRequest<{ items: TrainingModuleItem[]; total: number }>("/training/modules"),
        apiRequest<AdoptionSummaryData>("/training/adoption-summary"),
      ]);
      setModules(modRes.data.items);
      setSummary(sumRes.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load AI Academy training data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleRecordProgress(slug: string, status: "IN_PROGRESS" | "COMPLETED") {
    setSavingSlug(slug);
    setError(null);
    setSuccess(null);
    try {
      await apiRequest("/training/progress", {
        method: "POST",
        body: JSON.stringify({
          module_slug: slug,
          department,
          status,
          score_pct: status === "COMPLETED" ? 100 : 50,
        }),
      });
      setSuccess(
        locale === "tr"
          ? `Eğitim ilerlemesi kaydedildi (${slug} → ${status}).`
          : `Training progress saved (${slug} → ${status}).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record training progress.");
    } finally {
      setSavingSlug(null);
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.training.title")}</h1>
          <p className="page-subtitle">{t("page.training.subtitle")}</p>
        </div>
        <div className="topbar-controls">
          <label htmlFor="training-dept" style={{ fontSize: 13, fontWeight: 600 }}>
            {locale === "tr" ? "Departman:" : "Department:"}
          </label>
          <select
            id="training-dept"
            className="select"
            style={{ width: "auto" }}
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
          >
            <option value="Operations">{tx("Operations", "Operasyonlar")}</option>
            <option value="Engineering">{tx("Engineering", "Mühendislik")}</option>
            <option value="Sales & CRM">{tx("Sales & CRM", "Satış ve CRM")}</option>
            <option value="Security & Compliance">{tx("Security & Compliance", "Güvenlik ve Uyum")}</option>
            <option value="Executive">{tx("Executive", "Yönetim")}</option>
          </select>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading ? (
        <LoadingState />
      ) : (
        <>
          {summary && (
            <div className="grid-cards">
              <div className="card">
                <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>
                  {locale === "tr" ? "Kişisel Tamamlama Oranı" : "Your Completion Rate"}
                </div>
                <div style={{ fontSize: 28, fontWeight: 700 }}>{summary.user_completion_pct}%</div>
                <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  {summary.user_completed_modules} / {summary.total_modules}{" "}
                  {locale === "tr" ? "modül tamamlandı" : "modules completed"}
                </div>
              </div>

              <div className="card">
                <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>
                  {locale === "tr" ? "Organizasyon AI Benimseme" : "Organization AI Adoption"}
                </div>
                <div style={{ fontSize: 28, fontWeight: 700 }}>{summary.org_adoption_pct}%</div>
                <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  {summary.active_members} {locale === "tr" ? "aktif üye" : "active members"} ·{" "}
                  {summary.mandatory_modules} {locale === "tr" ? "zorunlu modül" : "mandatory modules"}
                </div>
              </div>

              <div className="card">
                <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>
                  {locale === "tr" ? "Zorunlu Yönetişim Uyumunuz" : "Your Mandatory Governance Modules"}
                </div>
                <div style={{ fontSize: 28, fontWeight: 700 }}>
                  {summary.user_mandatory_completed} / {summary.mandatory_modules}
                </div>
                <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  {locale === "tr"
                    ? "PII güvenliği, prompt hijyeni ve HITL onay eğitimi"
                    : "PII safety, prompt hygiene, and HITL approval duties"}
                </div>
              </div>
            </div>
          )}

          {modules.length === 0 ? (
            <EmptyState
              title={locale === "tr" ? "Eğitim modülü yok" : "No training modules available"}
              description={
                locale === "tr"
                  ? "Yerleşik AI yönetişim modülleri bu alanda listelenir."
                  : "Built-in AI governance training modules will appear here."
              }
            />
          ) : (
            <div className="grid-cards">
              {modules.map((mod) => (
                <section key={mod.id} className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "flex-start" }}>
                    <div>
                      <h2 style={{ margin: 0, fontSize: 16 }}>{mod.title}</h2>
                      <div className="mono" style={{ color: "var(--text-secondary)", marginTop: 2 }}>
                        {mod.category} · {mod.difficulty} · {mod.estimated_minutes} min
                      </div>
                    </div>
                    <span className={`badge ${mod.user_status === "COMPLETED" ? "badge-live" : "badge-sim"}`}>
                      {mod.user_status}
                    </span>
                  </div>

                  <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: 13 }}>{mod.summary}</p>

                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
                    {mod.key_takeaways.map((tk) => (
                      <li key={tk}>{tk}</li>
                    ))}
                  </ul>

                  <div style={{ marginTop: "auto", display: "flex", gap: 8, paddingTop: 8 }}>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={savingSlug === mod.slug}
                      onClick={() => void handleRecordProgress(mod.slug, "COMPLETED")}
                    >
                      {mod.user_status === "COMPLETED"
                        ? locale === "tr"
                          ? "Tamamlandı (Tekrar Kaydet)"
                          : "Completed (Update)"
                        : locale === "tr"
                        ? "Eğitimi Tamamla"
                        : "Mark Completed"}
                    </button>
                    {mod.user_status !== "COMPLETED" && (
                      <button
                        type="button"
                        className="btn"
                        disabled={savingSlug === mod.slug}
                        onClick={() => void handleRecordProgress(mod.slug, "IN_PROGRESS")}
                      >
                        {locale === "tr" ? "Devam Ediyor" : "In Progress"}
                      </button>
                    )}
                  </div>
                </section>
              ))}
            </div>
          )}

          {summary && summary.departments.length > 0 && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {locale === "tr" ? "Departman Bazlı AI Benimseme" : "Department AI Adoption Breakdown"}
              </h2>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>{locale === "tr" ? "Departman" : "Department"}</th>
                      <th>{locale === "tr" ? "Aktif Katılımcı" : "Active Learners"}</th>
                      <th>{locale === "tr" ? "Tamamlanan Modül" : "Completed Modules"}</th>
                      <th>{locale === "tr" ? "Benimseme %" : "Adoption %"}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.departments.map((d) => (
                      <tr key={d.department}>
                        <td>{d.department}</td>
                        <td className="mono">{d.active_learners}</td>
                        <td className="mono">{d.completed_modules}</td>
                        <td className="mono"><strong>{d.adoption_pct}%</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
