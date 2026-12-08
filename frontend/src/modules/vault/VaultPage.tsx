import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import type { VaultSecretMeta } from "../../shared/types/api";

export function VaultPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [secrets, setSecrets] = useState<VaultSecretMeta[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [provider, setProvider] = useState("gemini");
  const [secretValue, setSecretValue] = useState("");
  const [description, setDescription] = useState("");
  const [saving, setSaving] = useState(false);

  const loadSecrets = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest<VaultSecretMeta[]>("/vault/secrets");
      setSecrets(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load secrets metadata.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSecrets();
  }, [loadSecrets]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSaving(true);
    try {
      const res = await apiRequest<VaultSecretMeta>("/vault/secrets", {
        method: "POST",
        body: JSON.stringify({
          name,
          provider,
          secret_value: secretValue,
          workspace_id: activeWorkspace?.id ?? null,
          description,
        }),
      });
      setName("");
      setSecretValue("");
      setDescription("");
      setSuccess(`Encrypted secret '${res.data.name}' stored with AES-256-GCM.`);
      await loadSecrets();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save secret.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string, secretName: string) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest(`/vault/secrets/${id}`, { method: "DELETE" });
      setSuccess(`Secret '${secretName}' deleted and logged to Audit Trail.`);
      await loadSecrets();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete secret.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Secrets Vault</h1>
          <p className="page-subtitle">
            Credentials are encrypted locally with AES-256-GCM envelope encryption. Values are never shown after saving.
          </p>
        </div>
      </div>

      <div className="alert alert-info">
        <span>
          Local Vault Security Note: Uses AES-256-GCM envelope encryption keyed from `VAULT_MASTER_KEY`. Not an external KMS/HSM. Keep `SIMULATION` mode active when you do not want to enter live credentials.
        </span>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("vault:manage") && (
        <section className="card" aria-label="Store encrypted credential">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Add Credential</h2>
          <form className="form-grid" onSubmit={(e) => void handleCreate(e)}>
            <div className="field">
              <label htmlFor="sec-name">Credential Name</label>
              <input
                id="sec-name"
                className="input"
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="GEMINI_SANDBOX_KEY"
              />
            </div>

            <div className="field">
              <label htmlFor="sec-provider">Integration Provider</label>
              <select
                id="sec-provider"
                className="select"
                value={provider}
                onChange={(e) => setProvider(e.target.value)}
              >
                <option value="gemini">Gemini AI</option>
                <option value="whatsapp">WhatsApp Business Cloud</option>
                <option value="google_workspace">Google Workspace</option>
                <option value="n8n">n8n Automation</option>
                <option value="make">Make.com</option>
                <option value="zapier">Zapier</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="sec-val">Secret Value (stored encrypted, never displayed again)</label>
              <input
                id="sec-val"
                type="password"
                className="input"
                required
                value={secretValue}
                onChange={(e) => setSecretValue(e.target.value)}
              />
            </div>

            <div className="field">
              <label htmlFor="sec-desc">Description</label>
              <input
                id="sec-desc"
                className="input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Used for Sandbox testing"
              />
            </div>

            <div>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? "Encrypting..." : "Encrypt & Store"}
              </button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingState label="Loading encrypted secret metadata..." />
      ) : secrets.length === 0 ? (
        <EmptyState
          title="Vault is empty"
          description="No integration credentials stored for this organization yet. SIMULATION capabilities do not require real keys."
        />
      ) : (
        <section className="card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Provider</th>
                  <th>Masked Preview</th>
                  <th>Encryption</th>
                  <th>Updated</th>
                  {hasPermission("vault:manage") && <th>Actions</th>}
                </tr>
              </thead>
              <tbody>
                {secrets.map((sec) => (
                  <tr key={sec.id}>
                    <td className="mono">{sec.name}</td>
                    <td>{sec.provider}</td>
                    <td className="mono">{sec.masked_preview}</td>
                    <td className="mono">
                      {sec.algorithm} ({sec.key_version})
                    </td>
                    <td>{new Date(sec.updated_at).toLocaleString()}</td>
                    {hasPermission("vault:manage") && (
                      <td>
                        <button
                          type="button"
                          className="btn btn-danger"
                          onClick={() => void handleDelete(sec.id, sec.name)}
                        >
                          Delete
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
