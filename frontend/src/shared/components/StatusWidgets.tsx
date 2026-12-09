import { useLocale } from "../i18n/LocaleContext";

export type HonestStatus =
  | "LIVE"
  | "TESTED"
  | "SANDBOX"
  | "SIMULATION"
  | "NOT CONNECTED"
  | "NOT_CONNECTED"
  | "FAILED"
  | string;

export function ModeBadge({ mode }: { mode: HonestStatus }) {
  const { tx } = useLocale();
  const normalized = (mode ?? "NOT_CONNECTED").toUpperCase().trim();

  let cls = "badge-neutral";
  let hollow = false;
  let label = normalized.replace(/_/g, " ");

  if (normalized === "LIVE" || normalized === "LIVE_VERIFIED" || normalized === "CONNECTED") {
    cls = "badge-live";
    label = normalized === "LIVE_VERIFIED" ? "LIVE" : label;
  } else if (
    normalized === "TESTED" ||
    normalized === "ACTIVE" ||
    normalized === "COMPLETED" ||
    normalized === "HEALTHY" ||
    normalized === "READY"
  ) {
    cls = "badge-tested";
    if (normalized === "TESTED") label = tx("TESTED", "TEST EDİLDİ");
  } else if (
    normalized === "SANDBOX" ||
    normalized === "LOCAL" ||
    normalized === "LOCAL_ONLY"
  ) {
    cls = "badge-sandbox";
  } else if (
    normalized === "SIMULATION" ||
    normalized === "SIMULATION_BASED" ||
    normalized === "PENDING" ||
    normalized === "PENDING_APPROVAL"
  ) {
    cls = "badge-sim";
    if (normalized === "SIMULATION") label = tx("SIMULATION", "SİMÜLASYON");
  } else if (
    normalized === "NOT_CONNECTED" ||
    normalized === "NOT CONNECTED" ||
    normalized === "UNCONFIGURED" ||
    normalized === "NOT_TESTED" ||
    normalized === "PLANNED"
  ) {
    cls = "badge-not-connected";
    hollow = true;
    if (normalized === "NOT_CONNECTED" || normalized === "NOT CONNECTED" || normalized === "UNCONFIGURED") {
      label = tx("NOT CONNECTED", "BAĞLI DEĞİL");
    }
  } else if (
    normalized === "FAILED" ||
    normalized === "BLOCKED" ||
    normalized === "ERROR" ||
    normalized === "BLOCKED_APPROVAL_REQUIRED"
  ) {
    cls = "badge-failed";
    if (normalized === "FAILED") label = tx("FAILED", "BAŞARISIZ");
  }

  return (
    <span className={`badge ${cls}`} data-status={normalized}>
      <span className={`badge-dot ${hollow ? "hollow" : ""}`} aria-hidden="true" />
      {label}
    </span>
  );
}

export function LoadingState({ label }: { label?: string }) {
  const { t } = useLocale();
  return (
    <div className="empty-state" role="status" aria-live="polite">
      <div
        style={{
          width: 24,
          height: 24,
          margin: "0 auto 10px",
          borderRadius: "50%",
          border: "2px solid var(--nx-primary-border)",
          borderTopColor: "var(--nx-primary)",
        }}
        aria-hidden="true"
      />
      <p style={{ margin: 0, color: "var(--nx-on-surface-muted)" }}>
        {label ?? t("common.loading")}
      </p>
    </div>
  );
}

export function ErrorBanner({
  error,
  correlationId,
  onDismiss,
}: {
  error: string | null;
  correlationId?: string | null;
  onDismiss?: () => void;
}) {
  const { t, tx, formatErrorFeedback } = useLocale();
  if (!error) return null;
  const feedback = formatErrorFeedback(error);
  return (
    <div className="alert alert-error" role="alert">
      <div>
        <div>
          <strong>{feedback.message}</strong>
        </div>
        <div style={{ fontSize: 12, marginTop: 4, opacity: 0.9 }}>
          {t("common.whatToDoNext")} {feedback.guidance}
        </div>
        {correlationId && (
          <div style={{ fontSize: 11, marginTop: 6, opacity: 0.8 }}>
            {tx("Support reference ID:", "Destek referans kimliği:")}{" "}
            <code>{correlationId}</code>
          </div>
        )}
      </div>
      {onDismiss && (
        <button type="button" className="btn" onClick={onDismiss}>
          {t("common.close")}
        </button>
      )}
    </div>
  );
}

export function SuccessBanner({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div className="alert alert-success" role="status">
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  hint,
}: {
  title: string;
  description: string;
  hint?: string;
}) {
  const { t } = useLocale();
  return (
    <div className="empty-state">
      <h3 style={{ marginTop: 0, marginBottom: 6, color: "var(--nx-on-surface)" }}>{title}</h3>
      <p style={{ margin: 0, color: "var(--nx-on-surface-muted)" }}>{description}</p>
      <p style={{ margin: "8px 0 0", fontSize: 12, color: "var(--nx-on-surface-subtle)" }}>
        {hint ?? t("common.emptyHint")}
      </p>
    </div>
  );
}
