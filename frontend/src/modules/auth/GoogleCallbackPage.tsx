import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import { ErrorBanner, LoadingState } from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { AuthSession } from "../../shared/types/api";

interface GoogleCallbackResponse extends AuthSession {
  return_to?: string;
}

export function GoogleCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { establishSession } = useAuth();
  const { t, tx } = useLocale();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function completeOAuth() {
      const oauthError = searchParams.get("error");
      if (oauthError) {
        setError(
          tx(
            `Google OAuth returned error: ${oauthError}`,
            `Google OAuth hata döndürdü: ${oauthError}`
          )
        );
        return;
      }
      const code = searchParams.get("code");
      const state = searchParams.get("state");
      if (!code || !state) {
        setError(
          tx(
            "Missing OAuth authorization code or state parameter.",
            "Eksik OAuth yetkilendirme kodu veya state parametresi."
          )
        );
        return;
      }
      try {
        const callbackUri =
          typeof window !== "undefined" && window.location?.origin
            ? `${window.location.origin}/auth/google/callback`
            : undefined;
        const res = await apiRequest<GoogleCallbackResponse>("/auth/google/callback", {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({ code, state, redirect_uri: callbackUri }),
        });
        if (!active) return;
        await establishSession(res.data, res.meta.execution_mode);
        const dest =
          res.data.return_to &&
          res.data.return_to.startsWith("/") &&
          !res.data.return_to.startsWith("//")
            ? res.data.return_to
            : "/dashboard";
        navigate(dest, { replace: true });
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiError
            ? err.message
            : tx(
                "Google OAuth callback verification failed.",
                "Google OAuth geri çağrı doğrulaması başarısız oldu."
              )
        );
      }
    }
    void completeOAuth();
    return () => {
      active = false;
    };
  }, [establishSession, navigate, searchParams, tx]);

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 style={{ marginTop: 0 }}>{t("auth.googleCallbackTitle")}</h1>
        {error ? (
          <>
            <ErrorBanner error={error} />
            <p style={{ marginTop: 14 }}>
              <Link to="/login" className="btn btn-primary">
                {t("auth.signInLink")}
              </Link>
            </p>
          </>
        ) : (
          <LoadingState label={t("auth.googleCallbackWorking")} />
        )}
      </div>
    </div>
  );
}
