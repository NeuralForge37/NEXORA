import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { VaultSecretMeta } from "../../shared/types/api";

export function VaultPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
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
          <h1>{t("page.vault.title")}</h1>
          <p className="page-subtitle">
            {t("page.vault.subtitle")}
          </p>
        </div>
      </div>

      <div className="alert alert-info">
        <span>
          {tx(
            "Local Vault Security Note: Uses AES-256-GCM envelope encryption keyed from VAULT_MASTER_KEY. Not an external KMS/HSM. Keep SIMULATION mode active when you do not want to enter live credentials.",
            "Yerel Kasa Güvenlik Notu: VAULT_MASTER_KEY tabanlı AES-256-GCM zarf şifreleme kullanır. Harici bir KMS/HSM değildir. Canlı kimlik bilgisi girmek istemiyorsanız SIMULATION modunu aktif tutun."
          )}
        </span>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("vault:manage") && (
        <section className="card" aria-label={tx("Store encrypted credential", "Şifreli kimlik bilgisi sakla")}>
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Add Credential", "Kimlik Bilgisi Ekle")}</h2>
          <form className="form-grid" onSubmit={(e) => void handleCreate(e)}>
            <div className="field">
              <label htmlFor="sec-name">{tx("Credential Name", "Kimlik Bilgisi Adı")}</label>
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
              <label htmlFor="sec-provider">{tx("Integration Provider", "Entegrasyon Sağlayıcısı")}</label>
              <select
                id="sec-provider"
                className="select"
                value={provider}
                onChange={(e) => setProvider(e.target.value)}
              >
                <option value="gemini">Gemini AI</option>
                <option value="openai">OpenAI (BYOK)</option>
                <option value="anthropic">Anthropic (BYOK)</option>
                <option value="whatsapp">WhatsApp Business Cloud</option>
                <option value="google_workspace">Google Workspace</option>
                <option value="n8n">n8n Automation</option>
                <option value="make">Make.com</option>
                <option value="zapier">Zapier</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="sec-val">
                {tx("Secret Value (stored encrypted, never displayed again)", "Gizli Değer (şifreli saklanır, bir daha gösterilmez)")}
              </label>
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
              <label htmlFor="sec-desc">{tx("Description", "Açıklama")}</label>
              <input
                id="sec-desc"
                className="input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder={tx("Used for Sandbox testing", "Sandbox testleri için kullanılır")}
              />
            </div>

            <div>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? tx("Encrypting...", "Şifreleniyor...") : tx("Encrypt & Store", "Şifrele ve Sakla")}
              </button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingState label={tx("Loading encrypted secret metadata...", "Şifreli anahtar üst verileri yükleniyor...")} />
      ) : secrets.length === 0 ? (
        <EmptyState
          title={tx("Vault is empty", "Kasa boş")}
          description={tx(
            "No integration credentials stored for this organization yet. SIMULATION capabilities do not require real keys.",
            "Bu kuruluş için henüz kayıtlı kimlik bilgisi yok. SIMULATION özellikleri gerçek anahtar gerektirmez."
          )}
        />
      ) : (
        <section className="card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t("common.name")}</th>
                  <th>{tx("Provider", "Sağlayıcı")}</th>
                  <th>{tx("Masked Preview", "Maskeli Önizleme")}</th>
                  <th>{tx("Encryption", "Şifreleme")}</th>
                  <th>{tx("Updated", "Güncellendi")}</th>
                  {hasPermission("vault:manage") && <th>{t("common.actions")}</th>}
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
                          {tx("Delete", "Sil")}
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
