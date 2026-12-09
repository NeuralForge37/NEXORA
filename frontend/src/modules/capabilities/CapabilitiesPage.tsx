import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { CapabilityItem } from "../../shared/types/api";

export function CapabilitiesPage() {
  const { locale, t, tx } = useLocale();
  const [items, setItems] = useState<CapabilityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showTechFor, setShowTechFor] = useState<Record<string, boolean>>({});

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await apiRequest<CapabilityItem[]>(`/capabilities?lang=${locale}`);
        if (active) setItems(res.data);
      } catch (err) {
        if (active) setError(err instanceof ApiError ? err.message : tx("Failed to load capabilities.", "Yetenekler yüklenemedi."));
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [locale, tx]);

  function toggleTech(key: string) {
    setShowTechFor((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.capabilities.title")}</h1>
          <p className="page-subtitle">
            {t("page.capabilities.subtitle")}
          </p>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {loading ? (
        <LoadingState label={tx("Loading business capabilities...", "İş yetenekleri yükleniyor...")} />
      ) : items.length === 0 ? (
        <EmptyState
          title={tx("No capabilities available", "Kullanılabilir yetenek yok")}
          description={tx(
            "Your organization capability catalog will appear here once initialized.",
            "Kuruluş yetenek kataloğunuz başlatıldığında burada görünecektir."
          )}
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
                    <strong>{tx("Outcome:", "Beklenen Sonuç:")}</strong> {cap.expected_outcome}
                  </p>
                )}

                <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 10 }}>
                  <strong>{tx("Availability:", "Kullanılabilirlik:")}</strong> {cap.stage_target}
                </div>

                <div style={{ marginBottom: 10 }}>
                  <strong style={{ fontSize: 13 }}>{tx("Prerequisites", "Ön Koşullar")}</strong>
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
                    <strong>{tx("Limitations:", "Kısıtlamalar:")}</strong> {cap.limitations.join(" ")}
                  </div>
                )}

                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                  {cap.route_path && cap.status === "ACTIVE" && (
                    <Link to={cap.route_path} className="btn btn-primary">
                      {tx("Open Capability", "Yeteneği Aç")}
                    </Link>
                  )}
                  {cap.works_offline && (
                    <span className="badge badge-neutral">{tx("Works Offline", "Çevrimdışı Çalışır")}</span>
                  )}
                  <button type="button" className="btn" onClick={() => toggleTech(cap.key)}>
                    {techOpen
                      ? tx("Hide technical details", "Teknik detayları gizle")
                      : tx("Technical details", "Teknik detaylar")}
                  </button>
                </div>

                {techOpen && (
                  <div
                    style={{
                      marginTop: 12,
                      padding: 10,
                      background: "var(--nx-surface-elevated)",
                      borderRadius: "var(--radius-sm)",
                      fontSize: 12,
                    }}
                  >
                    <div>
                      <strong>{tx("Required Permissions:", "Gerekli İzinler:")}</strong> {cap.required_permissions.join(", ")}
                    </div>
                    {cap.configuration_requirements && (
                      <div style={{ marginTop: 4 }}>
                        <strong>{tx("Configuration:", "Yapılandırma:")}</strong> {cap.configuration_requirements.join(", ")}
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
