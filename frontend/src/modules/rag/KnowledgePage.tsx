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
  RAGAnswerResult,
  RAGDocument,
  RAGQueryResult,
} from "../../shared/types/api";

export function KnowledgePage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [docs, setDocs] = useState<RAGDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Ingest form
  const [title, setTitle] = useState("");
  const [sourceType, setSourceType] = useState("policy");
  const [content, setContent] = useState("");
  const [departmentTag, setDepartmentTag] = useState("operations");

  // Search / Answer form
  const [question, setQuestion] = useState("");
  const [queryRes, setQueryRes] = useState<RAGQueryResult | null>(null);
  const [answerRes, setAnswerRes] = useState<RAGAnswerResult | null>(null);
  const [busy, setBusy] = useState(false);

  const loadDocs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const wsQuery = activeWorkspace ? `?workspace_id=${encodeURIComponent(activeWorkspace.id)}` : "";
      const res = await apiRequest<RAGDocument[]>(`/rag/documents${wsQuery}`);
      setDocs(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to load knowledge documents.", "Bilgi belgeleri yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, tx]);

  useEffect(() => {
    void loadDocs();
  }, [loadDocs]);

  async function handleIngest(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<RAGDocument>("/rag/documents", {
        method: "POST",
        body: JSON.stringify({
          title,
          source_type: sourceType,
          content,
          workspace_id: activeWorkspace?.id ?? null,
          metadata: { department: departmentTag },
          embedding_provider: "deterministic_test",
        }),
      });
      setNotice(
        tx(
          `Indexed "${res.data.title}" into ${res.data.chunk_count} chunk(s) (${res.data.embedding_provider}).`,
          `"${res.data.title}" ${res.data.chunk_count} parçaya indekslendi (${res.data.embedding_provider}).`
        )
      );
      setTitle("");
      setContent("");
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Document ingestion failed.", "Belge içe aktarma başarısız."));
    }
  }

  async function handleDelete(docId: string) {
    setError(null);
    try {
      await apiRequest(`/rag/documents/${docId}`, { method: "DELETE" });
      setNotice(tx("Document and indexed chunks deleted.", "Belge ve indekslenmiş parçalar silindi."));
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Delete failed.", "Silme başarısız."));
    }
  }

  async function handleQuery(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiRequest<RAGQueryResult>("/rag/query", {
        method: "POST",
        body: JSON.stringify({
          query: question,
          workspace_id: activeWorkspace?.id ?? null,
          top_k: 5,
        }),
      });
      setQueryRes(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Knowledge retrieval failed.", "Bilgi arama başarısız."));
    } finally {
      setBusy(false);
    }
  }

  async function handleGroundedAnswer() {
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiRequest<RAGAnswerResult>("/rag/answer", {
        method: "POST",
        body: JSON.stringify({
          question,
          workspace_id: activeWorkspace?.id ?? null,
          top_k: 4,
          provider: "simulation",
        }),
      });
      setAnswerRes(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Document Intelligence answer failed.", "Belge Zekası yanıtı başarısız."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.knowledge.title")}</h1>
          <p className="page-subtitle">
            {t("page.knowledge.subtitle")}
          </p>
        </div>
        <ModeBadge mode="TESTED" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--accent)" }}>
          {notice}
        </div>
      )}

      <div className="grid-cards" style={{ marginBottom: 16 }}>
        {hasPermission("rag:write") && (
          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Ingest Knowledge Document", "Bilgi Belgesi Ekle")}</h2>
            <form onSubmit={(e) => void handleIngest(e)} style={{ display: "grid", gap: 10 }}>
              <input
                className="input"
                placeholder={tx("Document title (e.g. Refund & SLA Policy 2026)", "Belge başlığı (örn. İade ve SLA Politikası 2026)")}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <input
                  className="input"
                  placeholder={tx("Source type (policy, sop, wiki)", "Kaynak türü (policy, sop, wiki)")}
                  value={sourceType}
                  onChange={(e) => setSourceType(e.target.value)}
                />
                <input
                  className="input"
                  placeholder={tx("Department tag", "Departman etiketi")}
                  value={departmentTag}
                  onChange={(e) => setDepartmentTag(e.target.value)}
                />
              </div>
              <textarea
                className="input"
                rows={5}
                placeholder={tx("Paste plain text / markdown policy content...", "Düz metin veya markdown politika içeriğini yapıştırın...")}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary">
                {tx("Ingest & Index Document", "Belgeyi Aktar ve İndeksle")}
              </button>
            </form>
          </section>
        )}

        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Query & Grounded Q&A (Workflow 3)", "Sorgulama ve Kaynaklı Soru-Cevap (İş Akışı 3)")}</h2>
          <form onSubmit={(e) => void handleQuery(e)} style={{ display: "grid", gap: 10 }}>
            <textarea
              className="input"
              rows={3}
              placeholder={tx("Ask a question across your workspace knowledge documents...", "Çalışma alanı bilgi belgelerinizde bir soru sorun...")}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              required
            />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button type="submit" className="btn" disabled={busy}>
                {tx("Retrieve Chunks", "Parçaları Getir")}
              </button>
              {hasPermission("agents:run") && (
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={busy}
                  onClick={() => void handleGroundedAnswer()}
                >
                  {tx("Generate Cited Answer (Simulation)", "Kaynaklı Yanıt Üret (Simülasyon)")}
                </button>
              )}
            </div>
          </form>

          {answerRes && (
            <div
              style={{
                marginTop: 14,
                padding: 12,
                background: "var(--nx-surface-elevated)",
                border: "1px solid var(--nx-outline-subtle)",
                borderRadius: "var(--radius-sm)",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                <strong>
                  {t("common.status")}: {answerRes.status} ({answerRes.execution_mode})
                </strong>
                {answerRes.prompt_injection_boundary_triggered && (
                  <span className="badge badge-warning">{tx("Injection Signals Quarantined", "Enjeksiyon Sinyalleri Karantinaya Alındı")}</span>
                )}
              </div>
              <p style={{ margin: "6px 0", fontSize: 14 }}>{answerRes.answer}</p>
              {answerRes.citations.length > 0 && (
                <div style={{ fontSize: 12, marginTop: 8 }}>
                  <strong>{tx("Citations:", "Kaynaklar:")}</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                    {answerRes.citations.map((c) => (
                      <li key={c.chunk_id}>
                        {c.document_title} ({tx("chunk", "parça")} #{c.chunk_index}, {tx("score", "puan")} {c.score}): {c.excerpt}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {answerRes.limitations.length > 0 && (
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 8 }}>
                  <strong>{tx("Limitations:", "Kısıtlamalar:")}</strong> {answerRes.limitations.join(" ")}
                </div>
              )}
            </div>
          )}

          {queryRes && (
            <div style={{ marginTop: 12, fontSize: 13 }}>
              <strong>
                {tx(
                  `Retrieved ${queryRes.total_matches} chunk(s) via ${queryRes.vector_store_backend}`,
                  `${queryRes.vector_store_backend} üzerinden ${queryRes.total_matches} parça getirildi`
                )}
              </strong>
              {queryRes.matches.map((m) => (
                <div
                  key={m.chunk_id}
                  style={{
                    marginTop: 6,
                    padding: 8,
                    border: "1px solid var(--border)",
                    borderRadius: "var(--radius-sm)",
                  }}
                >
                  <div>
                    <strong>{m.document_title}</strong> • {tx("chunk", "parça")} #{m.chunk_index} • {tx("score", "puan")} {m.score}
                    {m.prompt_injection_detected && (
                      <span className="badge badge-warning" style={{ marginLeft: 8 }}>
                        {tx("Prompt-Injection Pattern Flagged", "İstem Enjeksiyonu Örüntüsü İşaretlendi")}
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: 12, marginTop: 4 }}>{m.content}</div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Indexed Documents", "İndekslenmiş Belgeler")}</h2>
        {loading ? (
          <LoadingState label={tx("Loading indexed documents...", "İndekslenmiş belgeler yükleniyor...")} />
        ) : docs.length === 0 ? (
          <EmptyState
            title={tx("No documents indexed in this workspace", "Bu çalışma alanında indekslenmiş belge yok")}
            description={tx("Ingest a policy, SOP, or operational note above to enable cited knowledge answers.", "Kaynaklı bilgi yanıtları için yukarıdan bir politika, SOP veya operasyon notu ekleyin.")}
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{tx("Title", "Başlık")}</th>
                  <th>{tx("Type", "Tür")}</th>
                  <th>{tx("Chunks", "Parçalar")}</th>
                  <th>{tx("Embedder", "Gömücü")}</th>
                  <th>{t("common.status")}</th>
                  <th>{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {docs.map((doc) => (
                  <tr key={doc.id}>
                    <td>{doc.title}</td>
                    <td>{doc.source_type}</td>
                    <td className="mono">{doc.chunk_count}</td>
                    <td className="mono">{doc.embedding_provider}</td>
                    <td>
                      <span className="badge badge-neutral">{doc.status}</span>
                    </td>
                    <td>
                      {hasPermission("rag:delete") && (
                        <button
                          type="button"
                          className="btn btn-danger"
                          onClick={() => void handleDelete(doc.id)}
                        >
                          {tx("Delete", "Sil")}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
