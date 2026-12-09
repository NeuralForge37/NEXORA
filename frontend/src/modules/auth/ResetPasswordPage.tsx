import React, { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { apiRequest, ApiError } from "../../shared/api/client";
import { ErrorBanner } from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { Locale } from "../../shared/i18n/translations";

interface PasswordResetConfirmResult {
  reset_completed: boolean;
  revoked_sessions: number;
  message: string;
}

export function ResetPasswordPage() {
  const { locale, setLocale, t, tx } = useLocale();
  const [searchParams] = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [completed, setCompleted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setCorrelationId(null);

    if (token.trim().length < 16) {
      setError(
        tx(
          "Please provide a valid password reset token.",
          "Lütfen geçerli bir şifre sıfırlama anahtarı girin."
        )
      );
      return;
    }
    if (newPassword.length < 8) {
      setError(
        tx(
          "New password must be at least 8 characters.",
          "Yeni parola en az 8 karakter olmalıdır."
        )
      );
      return;
    }
    if (newPassword !== confirmPassword) {
      setError(
        tx(
          "Passwords do not match. Please re-enter both fields.",
          "Parolalar eşleşmiyor. Lütfen her iki alanı da kontrol edin."
        )
      );
      return;
    }

    setSubmitting(true);
    try {
      await apiRequest<PasswordResetConfirmResult>("/auth/password-reset/confirm", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          token: token.trim(),
          new_password: newPassword,
        }),
      });
      setCompleted(true);
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId ?? null);
      } else {
        setError(
          tx(
            "Unable to reset password. Request a new reset link and try again.",
            "Parola sıfırlanamadı. Yeni bir sıfırlama bağlantısı talep edip tekrar deneyin."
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
              {tx("Set a New Password", "Yeni Parola Belirleyin")}
            </h1>
            <p style={{ marginTop: 0, color: "var(--text-secondary)", marginBottom: 16 }}>
              {tx(
                "Choose a strong new NEXORA password. Completing this reset signs out all prior sessions.",
                "Güçlü bir yeni NEXORA parolası belirleyin. Sıfırlama tamamlandığında önceki tüm oturumlar sonlandırılır."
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

        {completed ? (
          <div className="alert" role="status" style={{ borderLeft: "4px solid var(--success, #22c55e)" }}>
            <strong>
              {tx("Password Updated Successfully", "Parolanız Başarıyla Güncellendi")}
            </strong>
            <p style={{ margin: "6px 0 12px", fontSize: 13, color: "var(--text-secondary)" }}>
              {tx(
                "All previous refresh sessions were revoked. You can now sign in with your new password.",
                "Önceki tüm oturumlar iptal edildi. Artık yeni parolanızla giriş yapabilirsiniz."
              )}
            </p>
            <Link to="/login" className="btn btn-primary" style={{ display: "inline-block" }}>
              {t("auth.signInButton")}
            </Link>
          </div>
        ) : (
          <form className="form-grid" onSubmit={(e) => void handleSubmit(e)}>
            <div className="field">
              <label htmlFor="reset-token">{tx("Reset Token", "Sıfırlama Anahtarı")}</label>
              <input
                id="reset-token"
                type="text"
                required
                minLength={16}
                className="input"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder={tx("Paste your single-use reset token", "Tek kullanımlık sıfırlama anahtarını yapıştırın")}
              />
            </div>

            <div className="field">
              <label htmlFor="reset-new-password">{tx("New Password (min 8 characters)", "Yeni Parola (en az 8 karakter)")}</label>
              <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
                <input
                  id="reset-new-password"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={8}
                  autoComplete="new-password"
                  className="input"
                  style={{ paddingRight: 42, width: "100%" }}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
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

            <div className="field">
              <label htmlFor="reset-confirm-password">{tx("Confirm New Password", "Yeni Parolayı Onayla")}</label>
              <input
                id="reset-confirm-password"
                type={showPassword ? "text" : "password"}
                required
                minLength={8}
                autoComplete="new-password"
                className="input"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting
                ? tx("Updating password...", "Parola güncelleniyor...")
                : tx("Update Password", "Parolayı Güncelle")}
            </button>
          </form>
        )}

        <p style={{ marginTop: 18, marginBottom: 0, textAlign: "center", color: "var(--text-secondary)" }}>
          <Link to="/login">{tx("Back to Sign In", "Giriş Ekranına Dön")}</Link>
        </p>
      </div>
    </div>
  );
}
