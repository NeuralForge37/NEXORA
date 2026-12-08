import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { ApiError } from "../../shared/api/client";
import { ErrorBanner } from "../../shared/components/StatusWidgets";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/capabilities", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 style={{ marginTop: 0, marginBottom: 6 }}>Sign in to NEXORA</h1>
        <p style={{ marginTop: 0, color: "var(--text-secondary)", marginBottom: 20 }}>
          AI Business Automation &amp; Agent Operations Platform
        </p>

        <div style={{ marginBottom: 14 }}>
          <ErrorBanner error={error} onDismiss={() => setError(null)} />
        </div>

        <form className="form-grid" onSubmit={(e) => void handleSubmit(e)}>
          <div className="field">
            <label htmlFor="login-email">Work Email</label>
            <input
              id="login-email"
              type="email"
              required
              className="input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
            />
          </div>

          <div className="field">
            <label htmlFor="login-password">Password</label>
            <input
              id="login-password"
              type="password"
              required
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p style={{ marginTop: 18, marginBottom: 0, textAlign: "center", color: "var(--text-secondary)" }}>
          New organization? <Link to="/register">Create workspace account</Link>
        </p>
      </div>
    </div>
  );
}
