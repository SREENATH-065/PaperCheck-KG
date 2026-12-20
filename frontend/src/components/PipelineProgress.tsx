import React from "react";
import { Check, Loader2 } from "lucide-react";
import type { PipelineState } from "../types";

interface Props {
  pipeline: PipelineState;
}

export const PipelineProgress: React.FC<Props> = ({ pipeline }) => {
  return (
    <div className="card p-5 lg:p-6">
      <div className="flex items-center justify-between gap-4 mb-4">
        <div>
          <h3 className="font-serif text-[18px] font-medium">Construction & Verification Pipeline</h3>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
            {pipeline.message}
          </p>
        </div>
        <span
          className="font-mono text-sm font-medium px-2.5 py-1 rounded-full border shrink-0"
          style={{
            background: pipeline.error
              ? "var(--flagged-soft)"
              : pipeline.running
                ? "var(--accent-soft)"
                : pipeline.progress_pct === 100
                  ? "var(--verified-soft)"
                  : "var(--bg-subtle)",
            borderColor: "transparent",
            color: pipeline.error
              ? "var(--flagged)"
              : pipeline.running
                ? "var(--accent)"
                : pipeline.progress_pct === 100
                  ? "var(--verified)"
                  : "var(--text-secondary)",
          }}
        >
          {pipeline.progress_pct}%
        </span>
      </div>

      {/* Smooth linear progress track */}
      <div
        className="w-full h-2 rounded-full overflow-hidden mb-5"
        style={{ background: "var(--bg-subtle)" }}
      >
        <div
          className="h-full rounded-full transition-all duration-300 ease-out"
          style={{
            width: `${Math.max(0, Math.min(100, pipeline.progress_pct))}%`,
            background: pipeline.error
              ? "var(--flagged)"
              : pipeline.progress_pct === 100
                ? "var(--verified)"
                : "var(--accent)",
          }}
        />
      </div>

      {/* 5 Stages */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {pipeline.stages.map((stage, i) => {
          const isDone = stage.status === "done";
          const isActive = stage.status === "active";
          return (
            <div
              key={stage.key}
              className="flex items-center gap-2.5 p-2.5 rounded-xl border transition-colors"
              style={{
                background: isActive
                  ? "var(--accent-soft)"
                  : isDone
                    ? "var(--verified-soft)"
                    : "var(--bg)",
                borderColor: isActive
                  ? "var(--accent)"
                  : isDone
                    ? "color-mix(in srgb, var(--verified) 35%, transparent)"
                    : "var(--border)",
              }}
            >
              <span
                className="w-6 h-6 rounded-full flex items-center justify-center shrink-0 text-[11px] font-mono font-medium"
                style={{
                  background: isDone
                    ? "var(--verified)"
                    : isActive
                      ? "var(--accent)"
                      : "var(--bg-subtle)",
                  color: isDone || isActive ? "#fff" : "var(--text-muted)",
                }}
              >
                {isDone ? (
                  <Check className="w-3.5 h-3.5" />
                ) : isActive ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  i + 1
                )}
              </span>
              <span
                className="text-xs font-medium leading-tight"
                style={{
                  color: isDone || isActive ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                {stage.label}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
