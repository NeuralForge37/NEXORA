import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import { ErrorBanner, LoadingState, SuccessBanner } from "../../shared/components/StatusWidgets";
import type { EnvironmentInfo, OrgMember } from "../../shared/types/api";

const ROLES = [
  "TENANT_ADMIN",
  "OPS_MANAGER",
  "AI_ENGINEER",
  "AGENT_OPERATOR",
  "AUDITOR",
  "VIEWER",
];

export function SettingsPage() {
  const { user, hasPermission } = useAuth();
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [envInfo, setEnvInfo] = useState<EnvironmentInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("VIEWER");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      if (hasPermission("users:read")) {
        const mRes = await apiRequest<OrgMember[]>("/organizations/members");
        setMembers(mRes.data);
      }
      if (hasPermission("system:read")) {
        const eRes = await apiRequest<EnvironmentInfo>("/system/environment");
        setEnvInfo(eRes.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load settings.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAddMember(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<OrgMember>("/organizations/members", {
        method: "POST",
        body: JSON.stringify({
          email: newEmail,
          full_name: newName,
          password: newPassword,
          role: newRole,
        }),
      });
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      setSuccess("Team member added to organization.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add team member.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Account &amp; Team Settings</h1>
          <p className="page-subtitle">
            Manage your profile, organization RBAC team members, and runtime environment visibility.
          </p>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Your Profile</h2>
        <p style={{ margin: "4px 0" }}>
          <strong>Name:</strong> {user?.full_name}
        </p>
        <p style={{ margin: "4px 0" }}>
          <strong>Email:</strong> {user?.email}
        </p>
        <p style={{ margin: "4px 0" }}>
          <strong>Active Organization:</strong> {user?.active_organization.name} ({user?.active_organization.role})
        </p>
      </section>

      {hasPermission("users:manage") && (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Add Organization Member</h2>
          <form className="form-grid" onSubmit={(e) => void handleAddMember(e)}>
            <div className="field">
              <label htmlFor="mem-name">Full Name</label>
              <input
                id="mem-name"
                className="input"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="mem-email">Email</label>
              <input
                id="mem-email"
                type="email"
                className="input"
                required
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="mem-pass">Initial Password (min 8 chars)</label>
              <input
                id="mem-pass"
                type="password"
                className="input"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="mem-role">Role</label>
              <select
                id="mem-role"
                className="select"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <button type="submit" className="btn btn-primary">
                Add Member
              </button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingState label="Loading team and environment info..." />
      ) : (
        <>
          {hasPermission("users:read") && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Organization Team</h2>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Role</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {members.map((m) => (
                      <tr key={m.user_id}>
                        <td>{m.full_name}</td>
                        <td>{m.email}</td>
                        <td className="mono">{m.role}</td>
                        <td>{m.membership_status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {envInfo && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Platform Environment Status</h2>
              <div className="mono" style={{ display: "grid", gap: 6 }}>
                <div>Version: {envInfo.app_version} ({envInfo.app_env})</div>
                <div>Execution Mode: {envInfo.execution_mode}</div>
                <div>Database Backend: {envInfo.database_backend}</div>
                <div>Vault Cipher: {envInfo.vault_algorithm} ({envInfo.vault_key_version})</div>
                <div>Rate Limiter: {envInfo.rate_limiter_mode}</div>
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
