import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ActivityEvent, KPIs, StorageStatus } from "../types";

interface Toast {
  id: number;
  message: string;
  kind: "success" | "info" | "warning" | "error";
}

interface AppContextValue {
  theme: "light" | "dark";
  toggleTheme: () => void;
  kpis: KPIs;
  storage: StorageStatus | null;
  activity: ActivityEvent[];
  backendOnline: boolean;
  refreshGlobal: () => Promise<void>;
  setKpisFromResponse: (next: KPIs) => void;
  notify: (message: string, kind?: Toast["kind"]) => void;
}

const DEFAULT_KPIS: KPIs = {
  papers: 0,
  nodes: 0,
  triples: 0,
  verified: 0,
  pending: 0,
  flagged: 0,
  contradictions: 0,
  low_confidence: 0,
  merges: 0,
  confirmed_merges: 0,
  verified_pct: 0,
  node_breakdown: {},
  edge_breakdown: {},
};

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("papercheck-theme");
    return saved === "dark" ? "dark" : "light";
  });
  const [kpis, setKpis] = useState<KPIs>(DEFAULT_KPIS);
  const [storage, setStorage] = useState<StorageStatus | null>(null);
  const [activity, setActivity] = useState<ActivityEvent[]>([]);
  const [backendOnline, setBackendOnline] = useState(true);
  const [toasts, setToasts] = useState<Toast[]>([]);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem("papercheck-theme", theme);
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "light" ? "dark" : "light"));
  }, []);

  const notify = useCallback((message: string, kind: Toast["kind"] = "info") => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev.slice(-3), { id, message, kind }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3800);
  }, []);

  const setKpisFromResponse = useCallback((next: KPIs) => {
    setKpis(next);
    if (next.storage) setStorage(next.storage);
  }, []);

  const refreshGlobal = useCallback(async () => {
    try {
      const data = await api.getDashboardSummary();
      setKpis(data.kpis);
      if (data.kpis.storage) setStorage(data.kpis.storage);
      setActivity(data.activity);
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    refreshGlobal();
    const timer = setInterval(refreshGlobal, 15000);
    return () => clearInterval(timer);
  }, [refreshGlobal]);

  return (
    <AppContext.Provider
      value={{
        theme,
        toggleTheme,
        kpis,
        storage,
        activity,
        backendOnline,
        refreshGlobal,
        setKpisFromResponse,
        notify,
      }}
    >
      {children}

      {/* Minimal Claude-style floating toast notifications */}
      <div className="fixed bottom-14 right-5 z-50 flex flex-col gap-2 pointer-events-none">
        {toasts.map((t) => (
          <div
            key={t.id}
            className="pointer-events-auto px-4 py-2.5 rounded-xl text-sm shadow-lg border flex items-center gap-2.5 max-w-sm"
            style={{
              background: "var(--surface)",
              borderColor:
                t.kind === "success"
                  ? "var(--verified)"
                  : t.kind === "warning"
                    ? "var(--pending)"
                    : t.kind === "error"
                      ? "var(--flagged)"
                      : "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          >
            <span
              className="w-2 h-2 rounded-full shrink-0"
              style={{
                background:
                  t.kind === "success"
                    ? "var(--verified)"
                    : t.kind === "warning"
                      ? "var(--pending)"
                      : t.kind === "error"
                        ? "var(--flagged)"
                        : "var(--accent)",
              }}
            />
            <span className="leading-snug">{t.message}</span>
          </div>
        ))}
      </div>
    </AppContext.Provider>
  );
};

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
