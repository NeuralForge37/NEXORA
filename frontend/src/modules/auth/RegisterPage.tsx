import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { ApiError } from "../../shared/api/client";
import { ErrorBanner } from "../../shared/components/StatusWidgets";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await register({
        full_name: fullName,
        organization_name: organizationName,
        email,
        password,
      });
      navigate("/capabilities", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to register organization.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 style={{ marginTop: 0, marginBottom: 6 }}>Create NEXORA Organization</h1>
        <p style={{ marginTop: 0, color: "var(--text-secondary)", marginBottom: 20 }}>
          Set up your isolated tenant, default workspace, and admin account.
        </p>

        <div style={{ marginBottom: 14 }}>
          <ErrorBanner error={error} onDismiss={() => setError(null)} />
        </div>

        <form className="form-grid" onSubmit={(e) => void handleSubmit(e)}>
          <div className="field">
            <label htmlFor="reg-org">Organization Name</label>
            <input
              id="reg-org"
              type="text"
              required
              minLength={2}
              className="input"
              value={organizationName}
              onChange={(e) => setOrganizationName(e.target.value)}
              placeholder="Acme Operations"
            />
          </div>

          <div className="field">
            <label htmlFor="reg-name">Your Full Name</label>
            <input
              id="reg-name"
              type="text"
              required
              minLength={2}
              className="input"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Ada Lovelace"
            />
          </div>

          <div className="field">
            <label htmlFor="reg-email">Work Email</label>
            <input
              id="reg-email"
              type="email"
              required
              className="input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ada@acme.com"
            />
          </div>

          <div className="field">
            <label htmlFor="reg-password">Password (min 8 characters)</label>
            <input
              id="reg-password"
              type="password"
              required
              minLength={8}
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Creating organization..." : "Create account"}
          </button>
        </form>

        <p style={{ marginTop: 18, marginBottom: 0, textAlign: "center", color: "var(--text-secondary)" }}>
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </div>
    </div>
  );
}
