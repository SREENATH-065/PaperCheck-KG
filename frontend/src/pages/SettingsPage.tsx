import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileJson,
  FileSpreadsheet,
  Save,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";

const PRESETS = [
  {
    label: "Strict",
    desc: "Flags more claims for human review and merges only near-identical names.",
    dedup: 0.92,
    conf: 0.82,
  },
  {
    label: "Balanced",
    desc: "Recommended for most literature reviews and honours projects.",
    dedup: 0.85,
    conf: 0.72,
  },
  {
    label: "Exploratory",
    desc: "Captures broader alias clusters and surfaces fewer low-confidence alerts.",
    dedup: 0.78,
    conf: 0.58,
  },
];

export const SettingsPage: React.FC = () => {
  const { kpis, refreshGlobal, setKpisFromResponse, notify } = useApp();

  const [dedupThreshold, setDedupThreshold] = useState(0.85);
  const [confThreshold, setConfThreshold] = useState(0.72);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .getSettings()
      .then((data) => {
        setDedupThreshold(data.settings.dedup_similarity_threshold);
        setConfThreshold(data.settings.confidence_threshold);
      })
      .catch(() => {
        // handled by context
      });
  }, []);

  const handleSave = async () => {
    try {
      setSaving(true);
      await api.updateSettings({
        dedup_similarity_threshold: dedupThreshold,
        confidence_threshold: confThreshold,
      });
      refreshGlobal();
      notify("Verification preferences saved.", "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not save preferences", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    if (!window.confirm("Remove all papers, claims, and conflict logs from this workspace?")) return;
    try {
      const res = await api.resetGraph();
      setKpisFromResponse(res.kpis);
      refreshGlobal();
      notify("Workspace cleared.", "info");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Reset failed", "error");
    }
  };

  return (
    <div className="max-w-[980px] mx-auto px-4 lg:px-8 py-8 space-y-6">
      <div className="space-y-1">
        <h1 className="font-serif text-[32px] font-normal tracking-tight">Preferences & Export</h1>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          Tune how strictly PaperCheck KG flags questionable claims, merge similar entity names, and download your verified research tables.
        </p>
      </div>

      {/* Export Research Outputs */}
      <div className="card p-6 space-y-4">
        <div className="flex items-center gap-2.5">
          <Download className="w-5 h-5" style={{ color: "var(--accent)" }} />
          <div>
            <h2 className="font-serif text-[20px] font-medium">Export Your Findings</h2>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Download verified facts, source quotes, and flagged contradictions for your thesis, spreadsheet, or literature review.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
          <a
            href="/api/export/claims.csv"
            download
            className="p-4 rounded-xl border flex flex-col gap-2 transition-colors hover:opacity-95"
            style={{ background: "var(--bg)", borderColor: "var(--border)" }}
          >
            <FileSpreadsheet className="w-5 h-5" style={{ color: "var(--verified)" }} />
            <div>
              <div className="text-sm font-medium">All Claims (CSV)</div>
              <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                {kpis.triples} facts with scores, quotes & links
              </p>
            </div>
          </a>

          <a
            href="/api/export/contradictions.csv"
            download
            className="p-4 rounded-xl border flex flex-col gap-2 transition-colors hover:opacity-95"
            style={{ background: "var(--bg)", borderColor: "var(--border)" }}
          >
            <AlertTriangle className="w-5 h-5" style={{ color: "var(--flagged)" }} />
            <div>
              <div className="text-sm font-medium">Contradictions (CSV)</div>
              <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                {kpis.contradictions} conflicting benchmark reports
              </p>
            </div>
          </a>

          <a
            href="/api/export/graph.json"
            download
            className="p-4 rounded-xl border flex flex-col gap-2 transition-colors hover:opacity-95"
            style={{ background: "var(--bg)", borderColor: "var(--border)" }}
          >
            <FileJson className="w-5 h-5" style={{ color: "var(--accent)" }} />
            <div>
              <div className="text-sm font-medium">Full Snapshot (JSON)</div>
              <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                {kpis.papers} papers, {kpis.nodes} nodes & merge log
              </p>
            </div>
          </a>
        </div>
      </div>

      {/* Verification Sensitivity Presets + Sliders */}
      <div className="card p-6 space-y-5">
        <div className="flex items-center gap-2.5">
          <SlidersHorizontal className="w-5 h-5" style={{ color: "var(--accent)" }} />
          <div>
            <h2 className="font-serif text-[20px] font-medium">Verification Sensitivity</h2>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Applies the next time you import papers or run a verification check.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {PRESETS.map((p) => {
            const active =
              Math.abs(dedupThreshold - p.dedup) < 0.01 &&
              Math.abs(confThreshold - p.conf) < 0.01;
            return (
              <button
                key={p.label}
                type="button"
                onClick={() => {
                  setDedupThreshold(p.dedup);
                  setConfThreshold(p.conf);
                }}
                className="p-3.5 rounded-xl border text-left cursor-pointer transition-all"
                style={{
                  background: active ? "var(--accent-soft)" : "var(--bg)",
                  borderColor: active ? "var(--accent)" : "var(--border)",
                }}
              >
                <div className="text-sm font-medium mb-1">{p.label}</div>
                <p className="text-[11px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {p.desc}
                </p>
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 pt-1">
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="font-medium">Duplicate-Matching Strictness</span>
              <span className="font-mono font-semibold">{Math.round(dedupThreshold * 100)}%</span>
            </div>
            <input
              type="range"
              min={0.65}
              max={0.98}
              step={0.01}
              value={dedupThreshold}
              onChange={(e) => setDedupThreshold(Number(e.target.value))}
              className="w-full"
            />
            <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              Higher values merge only very similar names (e.g., “K. He” and “Kaiming He”).
            </p>
          </div>

          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="font-medium">Minimum Confidence to Auto-Verify</span>
              <span className="font-mono font-semibold">{Math.round(confThreshold * 100)}%</span>
            </div>
            <input
              type="range"
              min={0.4}
              max={0.9}
              step={0.02}
              value={confThreshold}
              onChange={(e) => setConfThreshold(Number(e.target.value))}
              className="w-full"
            />
            <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              Claims below this score are routed to your Verification Queue for human review.
            </p>
          </div>
        </div>

        <div className="pt-2 flex justify-end">
          <button
            onClick={handleSave}
            disabled={saving}
            className="btn-primary px-5 py-2 text-sm inline-flex items-center gap-2 cursor-pointer"
          >
            {saving ? <CheckCircle2 className="w-4 h-4 animate-pulse" /> : <Save className="w-4 h-4" />}
            {saving ? "Saving…" : "Save Preferences"}
          </button>
        </div>
      </div>

      {/* Workspace Cleanup */}
      <div className="card p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="font-serif text-[18px] font-medium">Reset Workspace</h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
            Remove all currently indexed papers and claims so you can start a fresh literature review.
          </p>
        </div>
        <button
          onClick={handleReset}
          className="btn-secondary px-4 py-2 text-xs inline-flex items-center justify-center gap-1.5 cursor-pointer shrink-0"
          style={{ color: "var(--flagged)" }}
        >
          <Trash2 className="w-3.5 h-3.5" />
          Clear Workspace
        </button>
      </div>
    </div>
  );
};
