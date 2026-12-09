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
import type { VoiceSession } from "../../shared/types/api";

export function VoiceOpsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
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

  if (loading) return <LoadingState label={tx("Loading Voice AI & Telephony Operations...", "Sesli AI ve Telefon Operasyonları yükleniyor...")} />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>{t("page.voice.title")}</h1>
          <p className="muted">
            {t("page.voice.subtitle")}
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="grid-cards">
        {hasPermission("voice:use") && (
          <section className="card">
            <h2>{tx("Start Voice Session (SIMULATION)", "Sesli Oturum Başlat (SIMULATION)")}</h2>
            <form onSubmit={handleCreateSession} className="form-stack">
              <label>
                {tx("Caller Phone (Masked & Hashed for CRM Match)", "Arayan Telefonu (CRM Eşleştirme İçin Maskeli ve Özetli)")}
                <input className="input" value={callerPhone} onChange={(e) => setCallerPhone(e.target.value)} />
              </label>
              <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={consentRecorded}
                  onChange={(e) => setConsentRecorded(e.target.checked)}
                />
                {tx("Caller recording & AI transcription consent recorded", "Arayan kayıt ve AI transkripsiyon rızası kaydedildi")}
              </label>
              <button type="submit" className="btn btn-primary">{tx("Create Voice Session", "Sesli Oturum Oluştur")}</button>
            </form>
          </section>
        )}

        <section className="card">
          <h2>{tx(`Voice Sessions (${sessions.length})`, `Sesli Oturumlar (${sessions.length})`)}</h2>
          {sessions.length === 0 ? (
            <EmptyState title={tx("No voice sessions yet", "Henüz sesli oturum yok")} description={tx("Create a simulation session to test transcription and summarization.", "Transkripsiyon ve özetlemeyi test etmek için bir simülasyon oturumu oluşturun.")} />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>{tx("Ref", "Ref")}</th>
                    <th>{tx("Caller", "Arayan")}</th>
                    <th>{t("common.status")}</th>
                    <th>{tx("Intent", "Niyet")}</th>
                    <th>{tx("Consent", "Rıza")}</th>
                    <th>{t("common.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((s) => (
                    <tr key={s.id}>
                      <td className="mono">{s.session_ref}</td>
                      <td className="mono">{s.caller_masked}</td>
                      <td>{s.status}</td>
                      <td>{s.detected_intent ?? "—"}</td>
                      <td>{s.consent_recorded ? tx("YES", "EVET") : tx("NO", "HAYIR")}</td>
                      <td>
                        <button type="button" className="btn" onClick={() => void inspectSession(s.id)}>{tx("Open", "Aç")}</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      {selectedSession && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>
            {tx("Session", "Oturum")} {selectedSession.session_ref} — {selectedSession.status} ({selectedSession.channel_mode})
          </h2>
          <p className="muted">
            {tx("Caller:", "Arayan:")} {selectedSession.caller_masked} | {tx("Intent:", "Niyet:")} {selectedSession.detected_intent ?? tx("Pending", "Bekliyor")} | {tx("PII Redacted:", "PII Redakte:")} {selectedSession.pii_redacted ? tx("Yes", "Evet") : tx("No", "Hayır")} | {tx("CRM Activity Approved:", "CRM Aktivitesi Onaylı:")} {selectedSession.crm_activity_approved ? tx("Yes", "Evet") : tx("No", "Hayır")}
          </p>

          <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
            {!selectedSession.consent_recorded && hasPermission("voice:use") && (
              <button type="button" className="btn btn-primary" onClick={() => void handleGrantConsent(selectedSession.id)}>
                {tx("Record Consent", "Rızayı Kaydet")}
              </button>
            )}
            {hasPermission("voice:use") && (
              <button type="button" className="btn" onClick={() => void handleHandoff(selectedSession.id)}>
                {tx("Request Human Handoff", "İnsana Devir İste")}
              </button>
            )}
            {hasPermission("voice:manage") && selectedSession.crm_contact_id && !selectedSession.crm_activity_approved && (
              <button type="button" className="btn btn-primary" onClick={() => void handleApproveCRM(selectedSession.id)}>
                {tx("Approve & Log CRM Call Activity", "Onayla ve CRM Çağrı Aktivitesi Kaydet")}
              </button>
            )}
          </div>

          {hasPermission("voice:use") && (
            <form onSubmit={handleSubmitTurn} className="form-stack" style={{ marginBottom: 16 }}>
              <label>
                {tx("Submit Caller Transcript Turn (PII auto-scrubbed before persistence)", "Arayan Transkript Turu Gönder (Kayıt öncesi PII otomatik temizlenir)")}
                <input className="input" value={turnText} onChange={(e) => setTurnText(e.target.value)} required />
              </label>
              <button type="submit" className="btn btn-primary">{tx("Process Transcript Turn", "Transkript Turunu İşle")}</button>
            </form>
          )}

          {selectedSession.summary_text && (
            <div style={{ marginBottom: 12 }}>
              <strong>{tx("Call Summary:", "Çağrı Özeti:")}</strong> {selectedSession.summary_text}
            </div>
          )}
          {selectedSession.ai_response_draft && (
            <div style={{ marginBottom: 12 }}>
              <strong>{tx("AI Response Draft:", "AI Yanıt Taslağı:")}</strong> {selectedSession.ai_response_draft}
            </div>
          )}

          <h3>{tx("Transcript Segments (PII-Redacted)", "Transkript Bölümleri (PII-Redakte)")}</h3>
          {selectedSession.segments.length === 0 ? (
            <p className="muted">{tx("No transcript segments yet.", "Henüz transkript bölümü yok.")}</p>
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
