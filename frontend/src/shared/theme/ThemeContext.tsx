import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

export type ThemeId =
  | "premium-dark"
  | "neon-future"
  | "light-professional"
  | "graphite-executive"
  | "aurora";

export interface ThemeMeta {
  id: ThemeId;
  nameEn: string;
  nameTr: string;
  descEn: string;
  descTr: string;
  swatches: [string, string, string];
  colorScheme: "dark" | "light";
}

export const NEXORA_THEMES: readonly ThemeMeta[] = [
  {
    id: "premium-dark",
    nameEn: "Premium Dark",
    nameTr: "Premium Koyu",
    descEn: "Balanced dark workspace engineered for daily focus and zero glare.",
    descTr: "Günlük odaklanma ve göz yormayan netlik için dengeli koyu çalışma alanı.",
    swatches: ["#090b10", "#161a24", "#6366f1"],
    colorScheme: "dark",
  },
  {
    id: "neon-future",
    nameEn: "Neon Future",
    nameTr: "Neon Gelecek",
    descEn: "NEXORA signature obsidian and ultraviolet neon operating aesthetic.",
    descTr: "NEXORA imzalı obsidyen ve ultraviyole neon işletim estetiği.",
    swatches: ["#07080d", "#151828", "#8b5cf6"],
    colorScheme: "dark",
  },
  {
    id: "light-professional",
    nameEn: "Light Professional",
    nameTr: "Aydınlık Kurumsal",
    descEn: "Clean, high-contrast daylight interface for bright office environments.",
    descTr: "Aydınlık ofis ortamları için temiz, yüksek kontrastlı kurumsal arayüz.",
    swatches: ["#f5f7fb", "#ffffff", "#4f46e5"],
    colorScheme: "light",
  },
  {
    id: "graphite-executive",
    nameEn: "Graphite Executive",
    nameTr: "Grafit Yönetici",
    descEn: "Refined monochrome graphite with warm champagne-gold accents.",
    descTr: "Sıcak şampanya altın vurgularla sade, sofistike grafit yönetim deneyimi.",
    swatches: ["#111215", "#1f2228", "#c9a86a"],
    colorScheme: "dark",
  },
  {
    id: "aurora",
    nameEn: "Aurora",
    nameTr: "Aurora",
    descEn: "Atmospheric deep Nordic teal and cyan lighting with crisp readability.",
    descTr: "Zarif derinlik ve yüksek okunabilirlik sunan kuzey ışıkları atmosferi.",
    swatches: ["#061015", "#10232e", "#14b8a6"],
    colorScheme: "dark",
  },
] as const;

const THEME_STORAGE_KEY = "nexora_theme";
const VALID_THEME_IDS = new Set<string>(NEXORA_THEMES.map((t) => t.id));

function readInitialTheme(): ThemeId {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved && VALID_THEME_IDS.has(saved)) {
      return saved as ThemeId;
    }
  } catch {
    // Ignore restricted storage environments
  }
  return "premium-dark";
}

function applyThemeToDocument(theme: ThemeId) {
  if (typeof document === "undefined") return;
  const meta = NEXORA_THEMES.find((t) => t.id === theme) ?? NEXORA_THEMES[0];
  document.documentElement.setAttribute("data-theme", theme);
  document.documentElement.style.colorScheme = meta.colorScheme;
}

interface ThemeContextValue {
  theme: ThemeId;
  themeMeta: ThemeMeta;
  themes: readonly ThemeMeta[];
  setTheme: (next: ThemeId) => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

const FALLBACK_THEME_CONTEXT: ThemeContextValue = {
  theme: "premium-dark",
  themeMeta: NEXORA_THEMES[0],
  themes: NEXORA_THEMES,
  setTheme: () => {},
};

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<ThemeId>(() => readInitialTheme());

  useEffect(() => {
    applyThemeToDocument(theme);
  }, [theme]);

  const setTheme = useCallback((next: ThemeId) => {
    if (!VALID_THEME_IDS.has(next)) return;
    setThemeState(next);
    applyThemeToDocument(next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Ignore storage unavailability
    }
  }, []);

  const themeMeta = useMemo(
    () => NEXORA_THEMES.find((t) => t.id === theme) ?? NEXORA_THEMES[0],
    [theme]
  );

  const value = useMemo<ThemeContextValue>(
    () => ({ theme, themeMeta, themes: NEXORA_THEMES, setTheme }),
    [theme, themeMeta, setTheme]
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  return ctx ?? FALLBACK_THEME_CONTEXT;
}
