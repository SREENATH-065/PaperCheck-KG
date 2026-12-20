import React from "react";
import { Activity } from "lucide-react";
import { useApp } from "../context/AppContext";

export const ActivityTicker: React.FC = () => {
  const { activity } = useApp();

  if (!activity.length) {
    return (
      <div
        className="h-9 border-t px-4 flex items-center gap-2 text-xs shrink-0"
        style={{
          background: "var(--bg-subtle)",
          borderColor: "var(--border)",
          color: "var(--text-muted)",
        }}
      >
        <Activity className="w-3.5 h-3.5" />
        <span>Verification activity ticker — load papers to stream entity merges and trust checks.</span>
      </div>
    );
  }

  const items = activity.slice(0, 12);
  const doubled = [...items, ...items];

  const dotColor = (sev: string) =>
    sev === "success"
      ? "var(--verified)"
      : sev === "warning"
        ? "var(--pending)"
        : sev === "error"
          ? "var(--flagged)"
          : "var(--accent)";

  return (
    <div
      className="h-9 border-t flex items-center overflow-hidden shrink-0"
      style={{
        background: "var(--bg-subtle)",
        borderColor: "var(--border)",
      }}
    >
      <div
        className="h-full px-3.5 flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider border-r shrink-0 z-10"
        style={{
          background: "var(--surface)",
          borderColor: "var(--border)",
          color: "var(--text-secondary)",
        }}
      >
        <Activity className="w-3.5 h-3.5" style={{ color: "var(--accent)" }} />
        <span>Live Log</span>
      </div>

      <div className="flex-1 overflow-hidden">
        <div className="ticker-track items-center gap-8 px-4">
          {doubled.map((ev, idx) => (
            <div
              key={`${ev.id}-${idx}`}
              className="flex items-center gap-2 text-xs whitespace-nowrap"
              style={{ color: "var(--text-secondary)" }}
            >
              <span
                className="w-1.5 h-1.5 rounded-full shrink-0"
                style={{ background: dotColor(ev.severity) }}
              />
              <span className="font-mono text-[10px] uppercase" style={{ color: "var(--text-muted)" }}>
                {ev.category}
              </span>
              <span>{ev.message}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
