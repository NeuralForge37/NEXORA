import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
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
  DocArticleItem,
  OnboardingChecklistSummary,
} from "../../shared/types/api";

export function DocsOnboardingPage() {
  const { hasPermission } = useAuth();
  const { locale, t } = useLocale();
  const [checklist, setChecklist] = useState<OnboardingChecklistSummary | null>(null);
  const [articles, setArticles] = useState<DocArticleItem[]>([]);
  const [selectedArticle, setSelectedArticle] = useState<DocArticleItem | null>(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = search.trim()
        ? `?lang=${locale}&search=${encodeURIComponent(search.trim())}`
        : `?lang=${locale}`;
      const [clRes, artRes] = await Promise.all([
        apiRequest<OnboardingChecklistSummary>(`/onboarding/checklist?lang=${locale}`),
        apiRequest<{ items: DocArticleItem[]; total: number }>(`/docs-hub/articles${qs}`),
      ]);
      setChecklist(clRes.data);
      setArticles(artRes.data.items);
      setSelectedArticle((prev) => {
        if (prev) {
          return artRes.data.items.find((a) => a.slug === prev.slug) ?? artRes.data.items[0] ?? null;
        }
        return artRes.data.items[0] ?? null;
      });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : locale === "tr"
          ? "Dokümantasyon ve kurulum verileri yüklenemedi."
          : "Failed to load documentation & onboarding data."
      );
    } finally {
      setLoading(false);
    }
  }, [locale, search]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleToggleStep(stepKey: string, nextCompleted: boolean) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest(`/onboarding/checklist/${stepKey}`, {
        method: "PATCH",
        body: JSON.stringify({ is_completed: nextCompleted, notes: "" }),
      });
      setSuccess(
        locale === "tr"
          ? `Kurulum adımı güncellendi (${stepKey}).`
          : `Onboarding step updated (${stepKey}).`
      );
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : locale === "tr"
          ? "Kurulum adımı güncellenemedi."
          : "Failed to update onboarding step."
      );
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.docsOnboarding.title")}</h1>
          <p className="page-subtitle">{t("page.docsOnboarding.subtitle")}</p>
        </div>
        {checklist && (
          <span className="badge badge-live">
            {checklist.completed_steps} / {checklist.total_steps} ({checklist.completion_pct}%)
          </span>
        )}
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading ? (
        <LoadingState />
      ) : (
        <>
          {checklist && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {locale === "tr" ? "Organizasyon Kurulum Kontrol Listesi" : "Organization Onboarding Checklist"}
              </h2>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>{t("common.status")}</th>
                      <th>{locale === "tr" ? "Adım" : "Step"}</th>
                      <th>{locale === "tr" ? "Kategori" : "Category"}</th>
                      <th>{t("common.actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {checklist.items.map((step) => (
                      <tr key={step.id}>
                        <td>
                          <span className={`badge ${step.is_completed ? "badge-live" : "badge-sim"}`}>
                            {step.is_completed
                              ? locale === "tr"
                                ? "TAMAMLANDI"
                                : "DONE"
                              : locale === "tr"
                              ? "BEKLİYOR"
                              : "PENDING"}
                          </span>
                        </td>
                        <td>
                          <strong>{step.title}</strong>
                          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                            {step.description}
                          </div>
                        </td>
                        <td className="mono">{step.category}</td>
                        <td style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                          <Link className="btn" to={step.route_path}>
                            {locale === "tr" ? "Modüle Git" : "Open Module"}
                          </Link>
                          {hasPermission("onboarding:manage") && (
                            <button
                              type="button"
                              className={`btn ${step.is_completed ? "" : "btn-primary"}`}
                              onClick={() => void handleToggleStep(step.step_key, !step.is_completed)}
                            >
                              {step.is_completed
                                ? locale === "tr"
                                  ? "Geri Al"
                                  : "Reopen"
                                : locale === "tr"
                                ? "Tamamlandı İşaretle"
                                : "Mark Complete"}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
              <h2 style={{ margin: 0, fontSize: 16 }}>
                {locale === "tr" ? "Uygulama İçi Rehberler" : "Curated Operational Guides"}
              </h2>
              <input
                type="search"
                className="input"
                style={{ width: 260 }}
                placeholder={locale === "tr" ? "Rehberlerde ara..." : "Search guides..."}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>

            {articles.length === 0 ? (
              <EmptyState
                title={locale === "tr" ? "Eşleşen rehber bulunamadı" : "No matching guides"}
                description={
                  locale === "tr"
                    ? "Arama filtresini temizleyerek tüm kurumsal dokümanlara ulaşabilirsiniz."
                    : "Clear the search filter to browse all built-in NEXORA guides."
                }
              />
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1.6fr", gap: 16 }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {articles.map((art) => (
                    <button
                      key={art.slug}
                      type="button"
                      className={`btn ${selectedArticle?.slug === art.slug ? "btn-primary" : ""}`}
                      style={{ justifyContent: "flex-start", textAlign: "left", padding: "10px 12px" }}
                      onClick={() => setSelectedArticle(art)}
                    >
                      <div>
                        <div style={{ fontWeight: 600 }}>{art.title}</div>
                        <div style={{ fontSize: 11, opacity: 0.85 }}>{art.category} · {art.audience}</div>
                      </div>
                    </button>
                  ))}
                </div>

                {selectedArticle && (
                  <div style={{ border: "1px solid var(--border-default)", borderRadius: 8, padding: 16 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                      <h3 style={{ marginTop: 0, marginBottom: 4 }}>{selectedArticle.title}</h3>
                      <span className="badge badge-neutral mono">{selectedArticle.doc_ref}</span>
                    </div>
                    <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>{selectedArticle.summary}</p>
                    <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0, lineHeight: 1.6 }}>
                      {selectedArticle.body_markdown}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}
