import React from "react";
import type { ExecutionMode } from "../types/api";

export function ModeBadge({ mode }: { mode: ExecutionMode | string }) {
  const cls =
    mode === "LIVE"
      ? "badge badge-live"
      : mode === "SANDBOX"
      ? "badge badge-sandbox"
      : "badge badge-sim";
  return <span className={cls}>{mode}</span>;
}

export function ErrorBanner({
  error,
  onDismiss,
}: {
  error: string | null;
  onDismiss?: () => void;
}) {
  if (!error) return null;
  return (
    <div className="alert alert-error" role="alert">
      <span>{error}</span>
      {onDismiss && (
        <button type="button" className="btn" onClick={onDismiss} aria-label="Dismiss error">
          Close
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

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="card" role="status" aria-live="polite">
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="card" style={{ textAlign: "center", padding: "36px 20px" }}>
      <h3 style={{ marginTop: 0 }}>{title}</h3>
      <p style={{ color: "var(--text-secondary)", marginBottom: action ? 16 : 0 }}>{description}</p>
      {action}
    </div>
  );
}
