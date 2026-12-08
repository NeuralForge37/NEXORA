import { useEffect, useState } from "react";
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
            Discover ready-to-use automation outcomes for your organization without managing low-level plumbing.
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
            return (
              <section key={cap.key} className="card" aria-label={cap.title}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span className="badge badge-neutral">{cap.category}</span>
                  <ModeBadge mode={cap.active_mode} />
                </div>

                <h2 style={{ fontSize: 17, margin: "12px 0 6px" }}>{cap.title}</h2>
                <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>{cap.business_problem}</p>

                <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 10 }}>
                  <strong>Availability:</strong> {cap.stage_target} ·{" "}
                  <strong>Status:</strong> {cap.status.replaceAll("_", " ")}
                </div>

                <div style={{ marginBottom: 12 }}>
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

                <div style={{ fontSize: 12, color: "var(--text-secondary)", marginBottom: 12 }}>
                  <div>
                    <strong>Connections:</strong> {cap.required_integrations.join(", ")}
                  </div>
                  <div>
                    <strong>Supported Modes:</strong> {cap.supported_modes.join(" / ")}
                  </div>
                </div>

                <button type="button" className="btn" onClick={() => toggleTech(cap.key)}>
                  {techOpen ? "Hide technical details" : "Show technical details"}
                </button>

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
