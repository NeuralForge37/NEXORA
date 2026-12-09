import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { TRANSLATIONS, type Locale, type TranslationKey } from "./translations";

const STORAGE_KEY = "nexora_locale";

function readInitialLocale(): Locale {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "tr" || saved === "en") {
      return saved;
    }
  } catch {
    // Ignore storage unavailability (e.g. restricted browser contexts)
  }
  return "en";
}

export interface ErrorFeedback {
  message: string;
  guidance: string;
}

interface LocaleContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  t: (key: TranslationKey) => string;
  tx: (en: string, tr: string) => string;
  formatErrorFeedback: (rawError: string) => ErrorFeedback;
}

function buildErrorFeedback(locale: Locale, rawError: string): ErrorFeedback {
  const dict = TRANSLATIONS[locale];
  const lower = rawError.toLowerCase();
  const isTr = locale === "tr";

  if (lower.includes("database schema is out of date") || lower.includes("pending migrations")) {
    return {
      message: isTr
        ? "Veritabanı şeması güncel değil; bekleyen migration adımlarının uygulanması gerekiyor."
        : rawError,
      guidance: isTr
        ? "Platform yöneticisi backend veritabanı migration güncellemesini (alembic upgrade head) uyguladıktan sonra tekrar deneyin."
        : "Apply pending database migrations (alembic upgrade head) on the backend server and retry.",
    };
  }
  if (lower.includes("already exists") || lower.includes("conflicts with an existing record")) {
    return {
      message: isTr ? "Bu e-posta adresiyle zaten kayıtlı bir hesap bulunuyor." : rawError,
      guidance: isTr
        ? "Mevcut hesabınızla Giriş Yap sayfasını kullanın veya parolanızı unuttuysanız Şifremi Unuttum adımından sıfırlayın."
        : "Sign in with your existing account, or use Forgot Password if you need to reset your password.",
    };
  }
  if (lower.includes("invalid email or password")) {
    return {
      message: isTr ? "E-posta adresi veya parola hatalı." : rawError,
      guidance: isTr
        ? "E-posta adresinizi ve NEXORA parolanızı kontrol edin. Parolanızı hatırlamıyorsanız 'Şifremi Unuttum?' bağlantısını kullanabilirsiniz."
        : "Check your email address and NEXORA password, or click 'Forgot Password?' to reset it.",
    };
  }
  if (lower.includes("disabled or locked")) {
    return {
      message: isTr ? "Bu hesap devre dışı bırakılmış veya kilitlenmiş." : rawError,
      guidance: isTr
        ? "Hesabınızın yeniden etkinleştirilmesi için organizasyon yöneticinizle iletişime geçin."
        : "Contact your organization administrator to reactivate your account.",
    };
  }
  if (lower.includes("reset link has already been used")) {
    return {
      message: isTr ? "Bu şifre sıfırlama bağlantısı daha önce kullanılmış." : rawError,
      guidance: isTr
        ? "Güvenlik nedeniyle her sıfırlama bağlantısı tek kullanımlıktır. Yeni bir şifre sıfırlama bağlantısı talep edin."
        : "Reset links are single-use for security. Request a new password reset link.",
    };
  }
  if (lower.includes("reset link has expired")) {
    return {
      message: isTr ? "Bu şifre sıfırlama bağlantısının süresi dolmuş." : rawError,
      guidance: isTr
        ? "Şifremi Unuttum ekranından yeni bir şifre sıfırlama bağlantısı oluşturun."
        : "Request a fresh password reset link from the Forgot Password page.",
    };
  }
  if (lower.includes("invalid or expired password reset")) {
    return {
      message: isTr ? "Şifre sıfırlama anahtarı geçersiz veya süresi dolmuş." : rawError,
      guidance: isTr
        ? "Bağlantının eksiksiz kopyalandığını kontrol edin veya yeni bir sıfırlama talebi gönderin."
        : "Verify the full reset token or request a new password reset link.",
    };
  }
  if (lower.includes("google login is not configured")) {
    return {
      message: isTr
        ? "Google OAuth bu sunucuda yapılandırılmamış."
        : rawError,
      guidance: isTr
        ? "Gmail adresiniz dahil herhangi bir e-posta ve NEXORA parolasıyla doğrudan giriş yapabilir veya kayıt olabilirsiniz."
        : "You can sign in or register directly with any email (including @gmail.com) and a NEXORA password.",
    };
  }
  if (lower.includes("an unexpected internal error occurred")) {
    return {
      message: isTr
        ? "Sunucu tarafında beklenmeyen bir hata oluştu."
        : "The server encountered an unexpected error while processing your request.",
      guidance: isTr
        ? "Aşağıdaki destek referans kimliğini kaydedip bir kez daha deneyin; hata sürerse sunucu günlüklerini veya veritabanı durumunu kontrol edin."
        : "Retry once and share the support reference ID below with your administrator if the problem persists.",
    };
  }

  if (
    lower.includes("401") ||
    lower.includes("unauthorized") ||
    lower.includes("invalid credentials") ||
    lower.includes("expired") ||
    lower.includes("not authenticated")
  ) {
    return { message: rawError, guidance: dict["err.authExpired"] };
  }
  if (
    lower.includes("403") ||
    lower.includes("forbidden") ||
    lower.includes("permission") ||
    lower.includes("lacks") ||
    lower.includes("not allowed") ||
    lower.includes("blocked")
  ) {
    return { message: rawError, guidance: dict["err.forbidden"] };
  }
  if (lower.includes("404") || lower.includes("not found")) {
    return { message: rawError, guidance: dict["err.notFound"] };
  }
  if (
    lower.includes("422") ||
    lower.includes("validation") ||
    lower.includes("invalid") ||
    lower.includes("required")
  ) {
    return { message: rawError, guidance: dict["err.validation"] };
  }
  if (lower.includes("429") || lower.includes("rate limit") || lower.includes("quota")) {
    return { message: rawError, guidance: dict["err.rateLimit"] };
  }
  if (
    lower.includes("failed to fetch") ||
    lower.includes("network") ||
    lower.includes("econnrefused") ||
    lower.includes("503") ||
    lower.includes("unavailable")
  ) {
    return { message: rawError, guidance: dict["err.network"] };
  }
  if (lower.includes("500") || lower.includes("502") || lower.includes("504")) {
    return { message: rawError, guidance: dict["err.server"] };
  }
  return { message: rawError, guidance: dict["common.retryHint"] };
}

const LocaleContext = createContext<LocaleContextValue | null>(null);

export function LocaleProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => readInitialLocale());

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage unavailability
    }
  }, []);

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = locale;
    }
  }, [locale]);

  const t = useCallback(
    (key: TranslationKey): string => TRANSLATIONS[locale][key] ?? TRANSLATIONS.en[key] ?? key,
    [locale]
  );

  const tx = useCallback(
    (en: string, tr: string): string => (locale === "tr" ? tr : en),
    [locale]
  );

  const formatErrorFeedback = useCallback(
    (rawError: string) => buildErrorFeedback(locale, rawError),
    [locale]
  );

  const value = useMemo<LocaleContextValue>(
    () => ({ locale, setLocale, t, tx, formatErrorFeedback }),
    [locale, setLocale, t, tx, formatErrorFeedback]
  );

  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

const FALLBACK_LOCALE_CONTEXT: LocaleContextValue = {
  locale: "en",
  setLocale: () => {},
  t: (key) => TRANSLATIONS.en[key] ?? key,
  tx: (en) => en,
  formatErrorFeedback: (rawError) => buildErrorFeedback("en", rawError),
};

export function useLocale(): LocaleContextValue {
  const ctx = useContext(LocaleContext);
  return ctx ?? FALLBACK_LOCALE_CONTEXT;
}
