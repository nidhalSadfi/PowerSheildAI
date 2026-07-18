import {
  createContext, useCallback, useContext, useEffect, useMemo, useState,
} from 'react';
import type { ReactNode } from 'react';

export type ThemeName = 'morning' | 'black';

export const THEME_STORAGE_KEY = 'powershield-theme';
const DEFAULT_THEME: ThemeName = 'morning';

interface ThemeContextValue {
  theme: ThemeName;
  setTheme: (t: ThemeName) => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: DEFAULT_THEME,
  setTheme: () => undefined,
});

function readStoredTheme(): ThemeName {
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return stored === 'black' || stored === 'morning' ? stored : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeName>(readStoredTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const setTheme = useCallback((t: ThemeName) => {
    setThemeState(t);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, t);
    } catch {
      /* private mode */
    }
  }, []);

  const value = useMemo(() => ({ theme, setTheme }), [theme, setTheme]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}

/** Chart colors per theme — Recharts needs concrete values, not CSS vars. */
export function chartPalette(theme: ThemeName) {
  return theme === 'black'
    ? {
        axis: '#8fa0b3', grid: '#232c3a', tooltipBg: '#161b24', tooltipText: '#e8edf4',
        tooltipBorder: '#2c3648',
        series: ['#3da5ff', '#34c07c', '#ffab40', '#ff5252', '#b388ff'],
      }
    : {
        axis: '#5a7089', grid: '#dbe3ec', tooltipBg: '#ffffff', tooltipText: '#122a44',
        tooltipBorder: '#c9d5e2',
        series: ['#1565c0', '#1b8a4c', '#c77700', '#c62828', '#6a4fb3'],
      };
}
