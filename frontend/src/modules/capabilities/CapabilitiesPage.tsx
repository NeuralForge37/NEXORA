import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import type { CapabilityItem } from "../../shared/types/api";

export function CapabilitiesPage() {
  const [items, setItems] = useState<CapabilityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showTechFor, setShowTechFor] = useState<Record<string, boolean>>({});

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await apiRequest<CapabilityItem[]>("/capabilities");
        if (active) setItems(res.data);
      } catch (err) {
        if (active) setError(err instanceof ApiError ? err.message : "Failed to load capabilities.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  function toggleTech(key: string) {
    setShowTechFor((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Business Capability Catalog</h1>
          <p className="page-subtitle">
            Operational business capabilities are marked LIVE; Stage 4 AI capabilities run offline in SIMULATION by default (with optional explicit Gemini configuration) and Stage 7 external channels remain clearly marked as planned.
          </p>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {loading ? (
        <LoadingState label="Loading business capabilities..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No capabilities available"
          description="Your organization capability catalog will appear here once initialized."
        />
      ) : (
        <div className="grid-cards">
          {items.map((cap) => {
            const techOpen = Boolean(showTechFor[cap.key]);
            const displayMode = cap.availability_state ?? cap.active_mode;
            return (
              <section key={cap.key} className="card" aria-label={cap.title}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span className="badge badge-neutral">{cap.category}</span>
                  <ModeBadge mode={displayMode} />
                </div>

                <h2 style={{ fontSize: 17, margin: "12px 0 6px" }}>{cap.title}</h2>
                <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>{cap.business_problem}</p>
                {cap.expected_outcome && (
                  <p style={{ fontSize: 13, marginTop: 0 }}>
                    <strong>Outcome:</strong> {cap.expected_outcome}
                  </p>
                )}

                <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 10 }}>
                  <strong>Availability:</strong> {cap.stage_target}
                </div>

                <div style={{ marginBottom: 10 }}>
                  <strong style={{ fontSize: 13 }}>Prerequisites</strong>
                  <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                    {cap.prerequisites.map((pre) => (
                      <li key={pre.label} style={{ fontSize: 13 }}>
                        <span>{pre.met ? "✓" : "○"} </span>
                        <span>{pre.label}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                {cap.limitations && cap.limitations.length > 0 && (
                  <div style={{ fontSize: 12, color: "var(--text-secondary)", marginBottom: 12 }}>
                    <strong>Limitations:</strong> {cap.limitations.join(" ")}
                  </div>
                )}

                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                  {cap.route_path && cap.status === "ACTIVE" && (
                    <Link to={cap.route_path} className="btn btn-primary">
                      Open Capability
                    </Link>
                  )}
                  {cap.works_offline && (
                    <span className="badge badge-neutral">Works Offline</span>
                  )}
                  <button type="button" className="btn" onClick={() => toggleTech(cap.key)}>
                    {techOpen ? "Hide technical details" : "Technical details"}
                  </button>
                </div>

                {techOpen && (
                  <div
                    style={{
                      marginTop: 12,
                      padding: 10,
                      background: "var(--bg-subtle)",
                      borderRadius: "var(--radius-sm)",
                      fontSize: 12,
                    }}
                  >
                    <div>
                      <strong>Required Permissions:</strong> {cap.required_permissions.join(", ")}
                    </div>
                    {cap.configuration_requirements && (
                      <div style={{ marginTop: 4 }}>
                        <strong>Configuration:</strong> {cap.configuration_requirements.join(", ")}
                      </div>
                    )}
                    {Object.entries(cap.technical_details).map(([group, vals]) => (
                      <div key={group} style={{ marginTop: 4 }}>
                        <strong style={{ textTransform: "capitalize" }}>{group}:</strong>{" "}
                        {vals.join(", ")}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
    </>
  );
}
