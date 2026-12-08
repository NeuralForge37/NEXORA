import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import type {
  PromptDiffResult,
  PromptTemplate,
  PromptTestResult,
} from "../../shared/types/api";

export function PromptStudioPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [templates, setTemplates] = useState<PromptTemplate[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create template form
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [category, setCategory] = useState("operations");
  const [initialText, setInitialText] = useState(
    "Summarize the operational status for {{company_name}} focusing on {{topic}}."
  );

  // New version form
  const [newVersionText, setNewVersionText] = useState("");
  const [newVersionChangelog, setNewVersionChangelog] = useState("");

  // Diff & test state
  const [diffRes, setDiffRes] = useState<PromptDiffResult | null>(null);
  const [varsJson, setVarsJson] = useState('{"company_name":"Acme Corp","topic":"SLA review"}');
  const [testRes, setTestRes] = useState<PromptTestResult | null>(null);

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<PromptTemplate[]>("/prompts");
      setTemplates(res.data);
      if (!selectedId && res.data.length > 0) {
        setSelectedId(res.data[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load prompt templates.");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void loadTemplates();
  }, [loadTemplates]);

  const selected = templates.find((t) => t.id === selectedId) ?? null;

  async function handleCreateTemplate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<PromptTemplate>("/prompts", {
        method: "POST",
        body: JSON.stringify({
          name,
          slug,
          category,
          workspace_id: activeWorkspace?.id ?? null,
          initial_template_text: initialText,
          changelog: "Initial draft v1",
        }),
      });
      setNotice(`Created prompt template "${res.data.name}" (v1 DRAFT).`);
      setName("");
      setSlug("");
      setSelectedId(res.data.id);
      await loadTemplates();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create prompt template.");
    }
  }

  async function handleCreateVersion(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !newVersionText.trim()) return;
    setError(null);
    try {
      await apiRequest(`/prompts/${selected.id}/versions`, {
        method: "POST",
        body: JSON.stringify({
          template_text: newVersionText,
          changelog: newVersionChangelog || "New draft version",
        }),
      });
      setNotice("Created new draft prompt version.");
      setNewVersionText("");
      setNewVersionChangelog("");
      await loadTemplates();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create version.");
    }
  }

  async function handlePublish(versionNumber: number) {
    if (!selected) return;
    setError(null);
    try {
      await apiRequest(`/prompts/${selected.id}/versions/${versionNumber}/publish`, {
        method: "POST",
      });
      setNotice(`Published v${versionNumber} (now immutable).`);
      await loadTemplates();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Publish failed.");
    }
  }

  async function handleCompareLatest() {
    if (!selected || selected.versions.length < 2) return;
    setError(null);
    const vFrom = selected.versions[selected.versions.length - 2].version_number;
    const vTo = selected.versions[selected.versions.length - 1].version_number;
    try {
      const res = await apiRequest<PromptDiffResult>(
        `/prompts/${selected.id}/compare?from_version=${vFrom}&to_version=${vTo}`
      );
      setDiffRes(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Diff comparison failed.");
    }
  }

  async function handleTestPrompt() {
    if (!selected) return;
    setError(null);
    try {
      const parsedVars = JSON.parse(varsJson) as Record<string, string>;
      const res = await apiRequest<PromptTestResult>(`/prompts/${selected.id}/test`, {
        method: "POST",
        body: JSON.stringify({
          variables: parsedVars,
          provider: "simulation",
          output_schema_name: "generic_answer",
        }),
      });
      setTestRes(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid variables JSON or prompt test failed.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Prompt Engineering Studio</h1>
          <p className="page-subtitle">
            Versioned prompt templates with immutable published versions, safe data-only {"{{variable}}"} rendering, diff comparisons, and offline simulation testing.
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

      <div className="grid-cards" style={{ marginBottom: 16 }}>
        {hasPermission("prompts:manage") && (
          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>Create Prompt Template</h2>
            <form onSubmit={(e) => void handleCreateTemplate(e)} style={{ display: "grid", gap: 10 }}>
              <input
                className="input"
                placeholder="Template name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <input
                  className="input"
                  placeholder="slug (e.g. ops-status-summary)"
                  value={slug}
                  onChange={(e) => setSlug(e.target.value)}
                  required
                />
                <input
                  className="input"
                  placeholder="Category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                />
              </div>
              <textarea
                className="input"
                rows={4}
                value={initialText}
                onChange={(e) => setInitialText(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary">
                Create Template (v1 DRAFT)
              </button>
            </form>
          </section>
        )}

        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Template Library &amp; Versions</h2>
          {loading ? (
            <LoadingState label="Loading prompt templates..." />
          ) : templates.length === 0 ? (
            <EmptyState
              title="No prompt templates yet"
              description="Create a versioned prompt template to manage drafts, immutable releases, and diffs."
            />
          ) : (
            <div style={{ display: "grid", gap: 10 }}>
              <select
                className="select"
                value={selectedId}
                onChange={(e) => {
                  setSelectedId(e.target.value);
                  setDiffRes(null);
                  setTestRes(null);
                }}
              >
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.slug}) • latest v{t.latest_version}
                    {t.published_version ? ` • published v${t.published_version}` : ""}
                  </option>
                ))}
              </select>

              {selected && (
                <div style={{ display: "grid", gap: 8 }}>
                  {selected.versions.map((v) => (
                    <div
                      key={v.id}
                      style={{
                        padding: 10,
                        border: "1px solid var(--border)",
                        borderRadius: "var(--radius-sm)",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <strong>
                          v{v.version_number} • {v.status}
                        </strong>
                        {v.status === "DRAFT" && hasPermission("prompts:publish") && (
                          <button
                            type="button"
                            className="btn btn-primary"
                            onClick={() => void handlePublish(v.version_number)}
                          >
                            Publish (Make Immutable)
                          </button>
                        )}
                      </div>
                      <pre style={{ whiteSpace: "pre-wrap", fontSize: 12, margin: "6px 0" }}>
                        {v.template_text}
                      </pre>
                      <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                        Variables: {v.detected_variables.join(", ") || "none"} • {v.changelog}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {selected && (
        <div className="grid-cards">
          {hasPermission("prompts:manage") && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Create Next Version &amp; Compare Diff</h2>
              <form onSubmit={(e) => void handleCreateVersion(e)} style={{ display: "grid", gap: 8 }}>
                <textarea
                  className="input"
                  rows={3}
                  placeholder="Updated prompt template text..."
                  value={newVersionText}
                  onChange={(e) => setNewVersionText(e.target.value)}
                  required
                />
                <input
                  className="input"
                  placeholder="Changelog summary"
                  value={newVersionChangelog}
                  onChange={(e) => setNewVersionChangelog(e.target.value)}
                />
                <div style={{ display: "flex", gap: 8 }}>
                  <button type="submit" className="btn btn-primary">
                    Save New Draft Version
                  </button>
                  {selected.versions.length >= 2 && (
                    <button type="button" className="btn" onClick={() => void handleCompareLatest()}>
                      Compare Latest 2 Versions
                    </button>
                  )}
                </div>
              </form>
              {diffRes && (
                <pre
                  style={{
                    marginTop: 10,
                    padding: 10,
                    background: "var(--bg-subtle)",
                    fontSize: 12,
                    overflowX: "auto",
                  }}
                >
                  {diffRes.unified_diff.join("\n") || "No text differences."}
                </pre>
              )}
            </section>
          )}

          {hasPermission("agents:run") && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Safe Render &amp; Simulation Test</h2>
              <div style={{ display: "grid", gap: 8 }}>
                <textarea
                  className="input"
                  rows={3}
                  value={varsJson}
                  onChange={(e) => setVarsJson(e.target.value)}
                  placeholder='{"company_name":"Acme"}'
                />
                <button type="button" className="btn btn-primary" onClick={() => void handleTestPrompt()}>
                  Render &amp; Test in Simulation
                </button>
              </div>
              {testRes && (
                <div
                  style={{
                    marginTop: 10,
                    padding: 10,
                    background: "var(--bg-subtle)",
                    fontSize: 13,
                  }}
                >
                  <div>
                    <strong>
                      v{testRes.version_number} • {testRes.provider} ({testRes.execution_mode})
                    </strong>
                  </div>
                  <div style={{ marginTop: 4 }}>
                    <strong>Rendered:</strong> {testRes.rendered_prompt}
                  </div>
                  <div style={{ marginTop: 4 }}>
                    <strong>Output:</strong> {testRes.output_text}
                  </div>
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </>
  );
}
