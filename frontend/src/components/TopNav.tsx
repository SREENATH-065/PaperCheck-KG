import React from "react";
import { NavLink } from "react-router-dom";
import {
  CheckCircle2,
  Moon,
  Network,
  SearchCode,
  SlidersHorizontal,
  ShieldCheck,
  Sun,
  UploadCloud,
} from "lucide-react";
import { useApp } from "../context/AppContext";

const NAV_ITEMS = [
  { to: "/", label: "Import Papers", icon: UploadCloud, end: true },
  { to: "/graph", label: "Graph Explorer", icon: Network },
  { to: "/review", label: "Verification Queue", icon: ShieldCheck },
  { to: "/query", label: "Query Lab", icon: SearchCode },
  { to: "/settings", label: "Preferences", icon: SlidersHorizontal },
];

export const TopNav: React.FC = () => {
  const { theme, toggleTheme, kpis, backendOnline } = useApp();

  return (
    <header
      className="sticky top-0 z-30 border-b backdrop-blur-md"
      style={{
        backgroundColor: "color-mix(in srgb, var(--bg) 90%, transparent)",
        borderColor: "var(--border)",
      }}
    >
      <div className="max-w-[1600px] mx-auto px-4 lg:px-6 h-14 flex items-center justify-between gap-3">
        {/* Brand + Connection Pill */}
        <div className="flex items-center gap-3 shrink-0">
          <NavLink to="/" className="flex items-center gap-2.5 group">
            <span
              className="w-8 h-8 rounded-lg flex items-center justify-center shadow-sm transition-transform group-hover:scale-105"
              style={{ background: "var(--accent)", color: "var(--accent-ink)" }}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="6" cy="12" r="2.5" />
                <circle cx="18" cy="6" r="2.5" />
                <circle cx="18" cy="18" r="2.5" />
                <line x1="8.3" y1="10.9" x2="15.7" y2="7.1" />
                <line x1="8.3" y1="13.1" x2="15.7" y2="16.9" />
              </svg>
            </span>
            <span className="font-serif text-[20px] font-medium tracking-tight leading-none">
              PaperCheck <span style={{ color: "var(--accent)" }}>KG</span>
            </span>
          </NavLink>

          <span
            className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors"
            style={{
              background: backendOnline ? "var(--verified-soft)" : "var(--flagged-soft)",
              borderColor: backendOnline
                ? "color-mix(in srgb, var(--verified) 30%, transparent)"
                : "var(--flagged)",
              color: backendOnline ? "var(--verified)" : "var(--flagged)",
            }}
          >
            <span
              className="w-1.5 h-1.5 rounded-full"
              style={{ background: backendOnline ? "var(--verified)" : "var(--flagged)" }}
            />
            <span>{backendOnline ? "Ready" : "Offline"}</span>
          </span>
        </div>

        {/* Center Navigation Tabs */}
        <nav className="flex items-center gap-1 overflow-x-auto no-scrollbar">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `relative flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[13px] font-medium whitespace-nowrap transition-colors ${
                  isActive ? "" : "hover:opacity-90"
                }`
              }
              style={({ isActive }) => ({
                background: isActive ? "var(--surface)" : "transparent",
                color: isActive ? "var(--text-primary)" : "var(--text-secondary)",
                border: isActive ? "1px solid var(--border)" : "1px solid transparent",
                boxShadow: isActive ? "var(--shadow-sm)" : "none",
              })}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
              {to === "/review" && kpis.flagged > 0 && (
                <span
                  className="ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-semibold font-mono"
                  style={{
                    background: "var(--flagged-soft)",
                    color: "var(--flagged)",
                  }}
                >
                  {kpis.flagged}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Right KPI Pills + Theme Toggle */}
        <div className="flex items-center gap-2 shrink-0">
          <div className="hidden xl:flex items-center gap-1.5">
            <span
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] border font-mono"
              style={{
                background: "var(--surface)",
                borderColor: "var(--border)",
                color: "var(--text-secondary)",
              }}
            >
              <span className="font-sans" style={{ color: "var(--text-muted)" }}>Papers</span>
              <strong style={{ color: "var(--text-primary)" }}>{kpis.papers}</strong>
            </span>
            <span
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] border font-mono"
              style={{
                background: "var(--surface)",
                borderColor: "var(--border)",
                color: "var(--text-secondary)",
              }}
            >
              <span className="font-sans" style={{ color: "var(--text-muted)" }}>Triples</span>
              <strong style={{ color: "var(--text-primary)" }}>{kpis.triples}</strong>
            </span>
            <span
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] border font-mono"
              style={{
                background: "var(--verified-soft)",
                borderColor: "color-mix(in srgb, var(--verified) 30%, transparent)",
                color: "var(--verified)",
              }}
            >
              <CheckCircle2 className="w-3 h-3" />
              <strong>{kpis.verified_pct}%</strong>
            </span>
          </div>

          <button
            onClick={toggleTheme}
            aria-label="Toggle theme"
            className="w-8 h-8 rounded-lg flex items-center justify-center border transition-colors cursor-pointer"
            style={{
              background: "var(--surface)",
              borderColor: "var(--border)",
              color: "var(--text-secondary)",
            }}
          >
            {theme === "light" ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
          </button>
        </div>
      </div>
    </header>
  );
};
