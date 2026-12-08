import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import type { VoiceSession } from "../../shared/types/api";

export function VoiceOpsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [sessions, setSessions] = useState<VoiceSession[]>([]);
  const [selectedSession, setSelectedSession] = useState<VoiceSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create session form
  const [callerPhone, setCallerPhone] = useState("+16505559876");
  const [consentRecorded, setConsentRecorded] = useState(true);

  // Turn simulation form
  const [turnText, setTurnText] = useState(
    "Hello, I need help with my invoice and payment status."
  );

  const loadSessions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<{ items: VoiceSession[] }>("/voice/sessions");
      setSessions(res.data.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load voice sessions.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  async function inspectSession(id: string) {
    setError(null);
    try {
      const res = await apiRequest<VoiceSession>(`/voice/sessions/${id}`);
      setSelectedSession(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load session detail.");
    }
  }

  async function handleCreateSession(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<VoiceSession>("/voice/sessions", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          direction: "LOCAL_UPLOAD",
          channel_mode: "SIMULATION",
          caller_phone: callerPhone || null,
          consent_recorded: consentRecorded,
        }),
      });
      setSelectedSession(res.data);
      setNotice(`Voice session ${res.data.session_ref} created (SIMULATION).`);
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create voice session.");
    }
  }

  async function handleSubmitTurn(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedSession) return;
    setError(null);
    try {
      const res = await apiRequest<VoiceSession>(`/voice/sessions/${selectedSession.id}/turn`, {
        method: "POST",
        body: JSON.stringify({ speaker: "CALLER", transcript_text: turnText }),
      });
      setSelectedSession(res.data);
      setNotice(`Transcribed & analyzed (intent=${res.data.detected_intent}, PII redacted=${String(res.data.pii_redacted)}).`);
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to process voice turn.");
    }
  }

  async function handleGrantConsent(id: string) {
    setError(null);
    try {
      const res = await apiRequest<VoiceSession>(`/voice/sessions/${id}/consent`, {
        method: "POST",
        body: JSON.stringify({ consent_recorded: true }),
      });
      setSelectedSession(res.data);
      setNotice("Caller recording & AI consent recorded.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update consent.");
    }
  }

  async function handleHandoff(id: string) {
    setError(null);
    try {
      const res = await apiRequest<VoiceSession>(`/voice/sessions/${id}/handoff`, {
        method: "POST",
        body: JSON.stringify({ reason: "Escalated from Voice Operations UI" }),
      });
      setSelectedSession(res.data);
      setNotice("Human handoff requested and voice alert notification emitted.");
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to request handoff.");
    }
  }

  async function handleApproveCRM(id: string) {
    setError(null);
    try {
      const res = await apiRequest<VoiceSession>(`/voice/sessions/${id}/approve-crm-activity`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setSelectedSession(res.data);
      setNotice("Approved CRM call activity logged.");
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to log approved CRM activity.");
    }
  }

  if (loading) return <LoadingState label="Loading Voice AI & Telephony Operations..." />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>Voice AI &amp; Telephony Operations</h1>
          <p className="muted">
            Consent-gated local transcription, automatic PII redaction, intent extraction, call summarization, approved CRM logging, and human handoff. Live PSTN/SIP telephony is disabled locally.
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      {error && <ErrorBanner error={error} />}
      {notice && <div className="card" style={{ borderLeft: "4px solid #16a34a" }}>{notice}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        {hasPermission("voice:use") && (
          <section className="card">
            <h2>Start Voice Session (SIMULATION)</h2>
            <form onSubmit={handleCreateSession} className="form-stack">
              <label>
                Caller Phone (Masked &amp; Hashed for CRM Match)
                <input value={callerPhone} onChange={(e) => setCallerPhone(e.target.value)} />
              </label>
              <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={consentRecorded}
                  onChange={(e) => setConsentRecorded(e.target.checked)}
                />
                Caller recording &amp; AI transcription consent recorded
              </label>
              <button type="submit" className="btn-primary">Create Voice Session</button>
            </form>
          </section>
        )}

        <section className="card">
          <h2>Voice Sessions ({sessions.length})</h2>
          {sessions.length === 0 ? (
            <EmptyState title="No voice sessions yet" description="Create a simulation session to test transcription and summarization." />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ref</th>
                  <th>Caller</th>
                  <th>Status</th>
                  <th>Intent</th>
                  <th>Consent</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((s) => (
                  <tr key={s.id}>
                    <td>{s.session_ref}</td>
                    <td>{s.caller_masked}</td>
                    <td>{s.status}</td>
                    <td>{s.detected_intent ?? "—"}</td>
                    <td>{s.consent_recorded ? "YES" : "NO"}</td>
                    <td>
                      <button type="button" onClick={() => void inspectSession(s.id)}>Open</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>

      {selectedSession && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>
            Session {selectedSession.session_ref} — {selectedSession.status} ({selectedSession.channel_mode})
          </h2>
          <p className="muted">
            Caller: {selectedSession.caller_masked} | Intent: {selectedSession.detected_intent ?? "Pending"} | PII Redacted: {selectedSession.pii_redacted ? "Yes" : "No"} | CRM Activity Approved: {selectedSession.crm_activity_approved ? "Yes" : "No"}
          </p>

          <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
            {!selectedSession.consent_recorded && hasPermission("voice:use") && (
              <button type="button" className="btn-primary" onClick={() => void handleGrantConsent(selectedSession.id)}>
                Record Consent
              </button>
            )}
            {hasPermission("voice:use") && (
              <button type="button" onClick={() => void handleHandoff(selectedSession.id)}>
                Request Human Handoff
              </button>
            )}
            {hasPermission("voice:manage") && selectedSession.crm_contact_id && !selectedSession.crm_activity_approved && (
              <button type="button" className="btn-primary" onClick={() => void handleApproveCRM(selectedSession.id)}>
                Approve &amp; Log CRM Call Activity
              </button>
            )}
          </div>

          {hasPermission("voice:use") && (
            <form onSubmit={handleSubmitTurn} className="form-stack" style={{ marginBottom: 16 }}>
              <label>
                Submit Caller Transcript Turn (PII auto-scrubbed before persistence)
                <input value={turnText} onChange={(e) => setTurnText(e.target.value)} required />
              </label>
              <button type="submit" className="btn-primary">Process Transcript Turn</button>
            </form>
          )}

          {selectedSession.summary_text && (
            <div style={{ marginBottom: 12 }}>
              <strong>Call Summary:</strong> {selectedSession.summary_text}
            </div>
          )}
          {selectedSession.ai_response_draft && (
            <div style={{ marginBottom: 12 }}>
              <strong>AI Response Draft:</strong> {selectedSession.ai_response_draft}
            </div>
          )}

          <h3>Transcript Segments (PII-Redacted)</h3>
          {selectedSession.segments.length === 0 ? (
            <p className="muted">No transcript segments yet.</p>
          ) : (
            <ul>
              {selectedSession.segments.map((seg) => (
                <li key={seg.id}>
                  <strong>#{seg.sequence_number} [{seg.speaker}]</strong> ({seg.stt_provider}): {seg.raw_text_redacted}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
