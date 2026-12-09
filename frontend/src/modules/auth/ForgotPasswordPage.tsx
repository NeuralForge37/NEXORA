import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest, ApiError } from "../../shared/api/client";
import { ErrorBanner } from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { Locale } from "../../shared/i18n/translations";

interface PasswordResetStatus {
  smtp_configured: boolean;
  delivery_mode: string;
  token_ttl_minutes: number;
  verification_status: string;
  required_env_vars: string[];
}

interface PasswordResetRequestResult {
  accepted: boolean;
  email_delivery_status: string;
  smtp_configured: boolean;
  token_ttl_minutes: number;
  message: string;
}

export function ForgotPasswordPage() {
  const { locale, setLocale, t, tx } = useLocale();
  const [email, setEmail] = useState("");
  const [statusInfo, setStatusInfo] = useState<PasswordResetStatus | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<PasswordResetRequestResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    apiRequest<PasswordResetStatus>("/auth/password-reset/status", { skipAuth: true })
      .then((res) => {
        if (mounted) setStatusInfo(res.data);
      })
      .catch(() => {
        if (mounted) setStatusInfo(null);
      });
    return () => {
      mounted = false;
    };
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setCorrelationId(null);
    setResult(null);
    setSubmitting(true);
    try {
      const res = await apiRequest<PasswordResetRequestResult>("/auth/password-reset/request", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ email: email.trim() }),
      });
      setResult(res.data);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId ?? null);
      } else {
        setError(
          tx(
            "Unable to submit password reset request.",
            "Şifre sıfırlama talebi gönderilemedi."
          )
        );
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
          <div>
            <h1 style={{ marginTop: 0, marginBottom: 6 }}>
              {tx("Reset Your Password", "Parolanızı Sıfırlayın")}
            </h1>
            <p style={{ marginTop: 0, color: "var(--text-secondary)", marginBottom: 16 }}>
              {tx(
                "Enter your account email to generate a single-use, time-limited password reset token.",
                "Tek kullanımlık ve süreli şifre sıfırlama anahtarı oluşturmak için hesap e-posta adresinizi girin."
              )}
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

        {statusInfo && !statusInfo.smtp_configured && (
          <div
            className="alert"
            style={{
              marginBottom: 14,
              borderLeft: "4px solid var(--warning, #f59e0b)",
              fontSize: 12,
            }}
          >
            <strong>
              {tx(
                "SMTP Email Delivery Not Configured on Server",
                "Sunucuda SMTP E-posta Gönderimi Yapılandırılmamış"
              )}
            </strong>
            <div style={{ marginTop: 4, color: "var(--text-secondary)" }}>
              {tx(
                "Reset tokens are securely hashed and stored in the database, but automatic outbound email requires configuring SMTP_HOST and SMTP_FROM_EMAIL on the backend server. No fake email is sent.",
                "Sıfırlama anahtarları veritabanında güvenli SHA-256 özetiyle saklanır; ancak gerçek e-posta gönderimi için sunucuda SMTP_HOST ve SMTP_FROM_EMAIL tanımlanmalıdır. Sahte e-posta gönderilmez."
              )}
            </div>
          </div>
        )}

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

        {result && (
          <div
            className="alert"
            role="status"
            style={{
              marginBottom: 14,
              borderLeft: "4px solid var(--accent, var(--nx-primary))",
              fontSize: 13,
            }}
          >
            <strong>
              {result.smtp_configured && result.email_delivery_status === "SENT"
                ? tx("Reset Instructions Sent", "Sıfırlama Talimatları Gönderildi")
                : tx("Reset Request Processed", "Sıfırlama Talebi Kaydedildi")}
            </strong>
            <p style={{ margin: "6px 0 0", color: "var(--text-secondary)" }}>
              {result.smtp_configured && result.email_delivery_status === "SENT"
                ? tx(
                    "If an active account matches this email, password reset instructions have been sent.",
                    "Bu e-posta ile eşleşen aktif bir hesap varsa şifre sıfırlama talimatları gönderildi."
                  )
                : tx(
                    "If an active account matches this email, a single-use reset token has been created (valid for 30 minutes). Automatic email delivery is not configured on this server (SMTP_NOT_CONFIGURED).",
                    "Bu e-posta ile eşleşen aktif bir hesap varsa tek kullanımlık şifre sıfırlama anahtarı oluşturuldu (30 dakika geçerli). Sunucuda SMTP yapılandırılmadığı için e-posta gönderilmedi (SMTP_NOT_CONFIGURED)."
                  )}
            </p>
          </div>
        )}

        <form className="form-grid" onSubmit={(e) => void handleSubmit(e)}>
          <div className="field">
            <label htmlFor="forgot-email">{t("auth.workEmail")}</label>
            <input
              id="forgot-email"
              type="email"
              required
              autoComplete="email"
              className="input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting
              ? tx("Submitting request...", "Talep gönderiliyor...")
              : tx("Request Password Reset", "Şifre Sıfırlama Talebi Gönder")}
          </button>
        </form>

        <div
          style={{
            marginTop: 18,
            display: "flex",
            justifyContent: "space-between",
            fontSize: 13,
            color: "var(--text-secondary)",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <Link to="/login">{tx("Back to Sign In", "Giriş Ekranına Dön")}</Link>
          <Link to="/reset-password">
            {tx("Already have a reset token?", "Sıfırlama anahtarınız var mı?")}
          </Link>
        </div>
      </div>
    </div>
  );
}
