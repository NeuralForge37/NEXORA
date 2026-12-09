import React, { useEffect, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import { ErrorBanner } from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { Locale } from "../../shared/i18n/translations";
import type { GoogleOAuthStatus } from "../../shared/types/api";

export function RegisterPage() {
  const { register } = useAuth();
  const { locale, setLocale, t, tx } = useLocale();
  const navigate = useNavigate();
  const [organizationName, setOrganizationName] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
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

    const combinedName = `${firstName.trim()} ${lastName.trim()}`.trim();
    if (combinedName.length < 2) {
      setError(
        tx(
          "Please enter your first and last name.",
          "Lütfen adınızı ve soyadınızı girin."
        )
      );
      return;
    }
    if (password.length < 8) {
      setError(
        tx(
          "Password must be at least 8 characters.",
          "Parola en az 8 karakter olmalıdır."
        )
      );
      return;
    }

    setSubmitting(true);
    try {
      await register({
        organization_name: organizationName.trim(),
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        full_name: combinedName,
        email: email.trim(),
        password,
      });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId ?? null);
      } else {
        setError(t("auth.unableToRegister"));
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGoogleSignUp() {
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
            <h1 style={{ marginTop: 0, marginBottom: 6 }}>{t("auth.registerTitle")}</h1>
            <p style={{ marginTop: 0, color: "var(--text-secondary)", marginBottom: 16 }}>
              {t("auth.registerSubtitle")}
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
            <label htmlFor="reg-org">{t("auth.orgName")}</label>
            <input
              id="reg-org"
              type="text"
              required
              minLength={2}
              autoComplete="organization"
              className="input"
              value={organizationName}
              onChange={(e) => setOrganizationName(e.target.value)}
              placeholder={tx("Acme Operations", "Örnek İşletme A.Ş.")}
            />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <div className="field">
              <label htmlFor="reg-first-name">{tx("First Name", "Ad")}</label>
              <input
                id="reg-first-name"
                type="text"
                required
                minLength={1}
                autoComplete="given-name"
                className="input"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                placeholder={tx("Ada", "Ayşe")}
              />
            </div>

            <div className="field">
              <label htmlFor="reg-last-name">{tx("Last Name", "Soyad")}</label>
              <input
                id="reg-last-name"
                type="text"
                required
                minLength={1}
                autoComplete="family-name"
                className="input"
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                placeholder={tx("Lovelace", "Yılmaz")}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="reg-email">{t("auth.workEmail")}</label>
            <input
              id="reg-email"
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
            <label htmlFor="reg-password">{t("auth.passwordMin8")}</label>
            <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
              <input
                id="reg-password"
                type={showPassword ? "text" : "password"}
                required
                minLength={8}
                autoComplete="new-password"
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
              "Normal email & NEXORA password registration works with any email (including @gmail.com) without Google OAuth.",
              "@gmail.com dahil herhangi bir e-posta ve NEXORA parolasıyla Google OAuth olmadan doğrudan hesap oluşturabilirsiniz."
            )}
          </p>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? t("auth.creatingOrg") : t("auth.createAccountButton")}
          </button>
        </form>

        <div style={{ margin: "16px 0", textAlign: "center", fontSize: 12, color: "var(--text-muted)" }}>
          — {t("auth.orContinueWith")} —
        </div>

        <button
          type="button"
          className="btn"
          style={{ width: "100%", opacity: googleConfigured ? 1 : 0.65 }}
          disabled={googleLoading || !googleConfigured}
          onClick={() => void handleGoogleSignUp()}
        >
          {googleLoading
            ? t("auth.googleRedirecting")
            : googleConfigured
              ? t("auth.googleSignIn")
              : `${t("auth.googleSignIn")} (${tx("Not configured", "Yapılandırılmadı")})`}
        </button>

        <p style={{ marginTop: 18, marginBottom: 0, textAlign: "center", color: "var(--text-secondary)" }}>
          {t("auth.alreadyHaveAccount")} <Link to="/login">{t("auth.signInLink")}</Link>
        </p>
      </div>
    </div>
  );
}
