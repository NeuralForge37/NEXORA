import React, { useEffect, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import { ErrorBanner } from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { Locale } from "../../shared/i18n/translations";
import type { GoogleOAuthStatus } from "../../shared/types/api";

export function LoginPage() {
  const { login } = useAuth();
  const { locale, setLocale, t, tx } = useLocale();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googleStatus, setGoogleStatus] = useState<GoogleOAuthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    apiRequest<GoogleOAuthStatus>("/auth/google/status", { skipAuth: true })
      .then((res) => {
        if (mounted) setGoogleStatus(res.data);
      })
      .catch(() => {
        if (mounted) setGoogleStatus(null);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const googleConfigured = Boolean(googleStatus?.configured);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setCorrelationId(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId ?? null);
      } else {
        setError(t("auth.unableToSignIn"));
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGoogleSignIn() {
    if (!googleConfigured) return;
    setError(null);
    setCorrelationId(null);
    setGoogleLoading(true);
    try {
      const callbackUri =
        typeof window !== "undefined" && window.location?.origin
          ? `${window.location.origin}/auth/google/callback`
          : undefined;
      const res = await apiRequest<{ authorization_url: string }>("/auth/google/start", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ return_to: "/dashboard", redirect_uri: callbackUri }),
      });
      window.location.assign(res.data.authorization_url);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId ?? null);
      } else {
        setError(t("auth.googleNotConfigured"));
      }
      setGoogleLoading(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
          <div>
            <h1 style={{ marginTop: 0, marginBottom: 6 }}>{t("auth.signInTitle")}</h1>
            <p style={{ marginTop: 0, color: "var(--text-secondary)", marginBottom: 16 }}>
              {t("auth.signInSubtitle")}
            </p>
          </div>
          <select
            aria-label={t("common.language")}
            className="select"
            style={{ width: "auto", padding: "5px 8px", fontSize: 12 }}
            value={locale}
            onChange={(e) => setLocale(e.target.value as Locale)}
          >
            <option value="en">EN</option>
            <option value="tr">TR</option>
          </select>
        </div>

        <div style={{ marginBottom: 14 }}>
          <ErrorBanner
            error={error}
            correlationId={correlationId}
            onDismiss={() => {
              setError(null);
              setCorrelationId(null);
            }}
          />
        </div>

        <form className="form-grid" onSubmit={(e) => void handleSubmit(e)}>
          <div className="field">
            <label htmlFor="login-email">{t("auth.workEmail")}</label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="email"
              className="input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
            />
          </div>

          <div className="field">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <label htmlFor="login-password">{t("auth.password")}</label>
              <Link
                to="/forgot-password"
                data-testid="forgot-password-link"
                style={{ fontSize: 12, color: "var(--accent, var(--nx-primary))" }}
              >
                {tx("Forgot Password?", "Şifremi Unuttum?")}
              </Link>
            </div>
            <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
              <input
                id="login-password"
                type={showPassword ? "text" : "password"}
                required
                autoComplete="current-password"
                className="input"
                style={{ paddingRight: 42, width: "100%" }}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                aria-label={
                  showPassword
                    ? tx("Hide password", "Parolayı gizle")
                    : tx("Show password", "Parolayı göster")
                }
                onClick={() => setShowPassword((prev) => !prev)}
                style={{
                  position: "absolute",
                  right: 8,
                  background: "transparent",
                  border: "none",
                  cursor: "pointer",
                  color: "var(--text-secondary)",
                  display: "inline-flex",
                  alignItems: "center",
                  padding: 4,
                }}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <p style={{ margin: 0, fontSize: 12, color: "var(--text-muted)" }}>
            {tx(
              "You can sign in directly with any email (including @gmail.com) and your NEXORA password — Google OAuth is optional.",
              "@gmail.com dahil herhangi bir e-posta adresi ve NEXORA parolanızla doğrudan giriş yapabilirsiniz — Google OAuth zorunlu değildir."
            )}
          </p>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? t("auth.signingIn") : t("auth.signInButton")}
          </button>
        </form>

        <div style={{ margin: "16px 0", textAlign: "center", fontSize: 12, color: "var(--text-muted)" }}>
          — {t("auth.orContinueWith")} —
        </div>

        <button
          type="button"
          className="btn"
          data-testid="google-oauth-btn"
          style={{ width: "100%", opacity: googleConfigured ? 1 : 0.65 }}
          disabled={googleLoading || !googleConfigured}
          title={
            googleConfigured
              ? tx("Sign in with Google OAuth (PKCE)", "Google OAuth (PKCE) ile giriş yap")
              : t("auth.googleNotConfigured")
          }
          onClick={() => void handleGoogleSignIn()}
        >
          {googleLoading
            ? t("auth.googleRedirecting")
            : googleConfigured
              ? t("auth.googleSignIn")
              : `${t("auth.googleSignIn")} (${tx("Not configured", "Yapılandırılmadı")})`}
        </button>

        {!googleConfigured && (
          <p style={{ marginTop: 8, marginBottom: 0, fontSize: 11, color: "var(--text-muted)" }}>
            {t("auth.googleNotConfigured")}
          </p>
        )}

        <p style={{ marginTop: 18, marginBottom: 0, textAlign: "center", color: "var(--text-secondary)" }}>
          {t("auth.newOrgPrompt")}{" "}
          <Link to="/register">{tx("Create Account", "Hesap Oluştur")}</Link>
        </p>
      </div>
    </div>
  );
}
