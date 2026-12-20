import React, { useEffect, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  Loader2,
  Play,
  Sparkles,
  Terminal,
} from "lucide-react";
import { api } from "../api/client";
import { GraphCanvas } from "../components/GraphCanvas";
import { useApp } from "../context/AppContext";
import type { PresetQuery, QueryResult } from "../types";

export const QueryLabPage: React.FC = () => {
  const { notify } = useApp();
  const [presets, setPresets] = useState<PresetQuery[]>([]);
  const [mode, setMode] = useState<"natural_language" | "cypher">("natural_language");
  const [input, setInput] = useState("Show methods improving on Naive RAG across HotpotQA");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [running, setRunning] = useState(false);
  const [showTechnical, setShowTechnical] = useState(false);

  useEffect(() => {
    api.getPresets().then((res) => {
      setPresets(res.presets);
      if (res.presets.length > 0) {
        // Run the first preset immediately so the lab feels alive
        runPreset(res.presets[0]);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const runPreset = async (preset: PresetQuery) => {
    try {
      setRunning(true);
      setInput(preset.title);
      const res = await api.runQuery({
        query: preset.cypher,
        mode: "preset",
        preset_id: preset.id,
      });
      setResult(res);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Query failed", "error");
    } finally {
      setRunning(false);
    }
  };

  const handleRunCustom = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!input.trim()) return;
    try {
      setRunning(true);
      const res = await api.runQuery({ query: input, mode });
      setResult(res);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Query failed", "error");
    } finally {
      setRunning(false);
    }
  };

  const copyCypher = () => {
    if (!result?.cypher) return;
    navigator.clipboard.writeText(result.cypher);
    notify("Cypher query copied to clipboard.", "success");
  };

  const columns = result && result.rows.length > 0 ? Object.keys(result.rows[0]) : [];

  return (
    <div className="max-w-[1440px] mx-auto px-4 lg:px-8 py-8 space-y-6">
      <div className="space-y-1">
        <h1 className="font-serif text-[32px] font-normal tracking-tight">Query Lab</h1>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          Ask research questions in plain English or explore curated multi-hop comparisons. Every answer is backed by cited papers, confidence scores, and an interactive subgraph.
        </p>
      </div>

      {/* Preset Multi-Hop Chips */}
      <div className="flex flex-wrap gap-2">
        {presets.map((p) => (
          <button
            key={p.id}
            onClick={() => runPreset(p)}
            disabled={running}
            className="btn-secondary px-3.5 py-2 text-xs inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5" style={{ color: "var(--accent)" }} />
            <span>{p.title}</span>
          </button>
        ))}
      </div>

      {/* Input Box */}
      <form onSubmit={handleRunCustom} className="card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div
            className="inline-flex p-0.5 rounded-lg border"
            style={{ background: "var(--bg)", borderColor: "var(--border)" }}
          >
            <button
              type="button"
              onClick={() => setMode("natural_language")}
              className="px-3 py-1 rounded-md text-xs font-medium cursor-pointer"
              style={{
                background: mode === "natural_language" ? "var(--surface)" : "transparent",
                color: mode === "natural_language" ? "var(--text-primary)" : "var(--text-muted)",
                boxShadow: mode === "natural_language" ? "var(--shadow-sm)" : "none",
              }}
            >
              Natural Language
            </button>
            <button
              type="button"
              onClick={() => setMode("cypher")}
              className="px-3 py-1 rounded-md text-xs font-medium inline-flex items-center gap-1 cursor-pointer"
              style={{
                background: mode === "cypher" ? "var(--surface)" : "transparent",
                color: mode === "cypher" ? "var(--text-primary)" : "var(--text-muted)",
                boxShadow: mode === "cypher" ? "var(--shadow-sm)" : "none",
              }}
            >
              <Terminal className="w-3 h-3" />
              Cypher
            </button>
          </div>
          {result && (
            <span className="text-[11px] font-mono" style={{ color: "var(--text-muted)" }}>
              {result.execution_mode} · {result.summary}
            </span>
          )}
        </div>

        <div className="flex flex-col sm:flex-row gap-2.5">
          {mode === "cypher" ? (
            <textarea
              rows={3}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              className="input-editorial flex-1 px-3 py-2 text-xs font-mono"
              placeholder="MATCH (m1:Method)-[r:IMPROVES_ON]->(m2:Method) RETURN m1.label, m2.label, r.confidence LIMIT 20"
            />
          ) : (
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              className="input-editorial flex-1 px-3.5 py-2.5 text-sm"
              placeholder="Ask about methods, benchmarks, authors, or contradictions…"
            />
          )}
          <button
            type="submit"
            disabled={running}
            className="btn-primary px-5 py-2.5 text-sm inline-flex items-center justify-center gap-2 shrink-0 cursor-pointer"
          >
            {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            Run Query
          </button>
        </div>
      </form>

      {/* Split Output: Answer Summary + Table + Mini Sub-Graph */}
      {result && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
          {result.answer && (
            <div
              className="xl:col-span-12 card p-5 flex items-start gap-3.5"
              style={{ borderLeft: "3px solid var(--accent)" }}
            >
              <div
                className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0"
                style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
              >
                <Sparkles className="w-4 h-4" />
              </div>
              <div className="space-y-1 min-w-0">
                <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                  Cited Research Summary
                </span>
                <p className="font-serif text-[16px] leading-relaxed" style={{ color: "var(--text-primary)" }}>
                  {result.answer}
                </p>
              </div>
            </div>
          )}

          {/* Results Table */}
          <div className="xl:col-span-7 card overflow-hidden flex flex-col">
            <div className="px-4 py-3 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
              <h3 className="font-serif text-[17px] font-medium">Results Table</h3>
              <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                {result.rows.length} rows
              </span>
            </div>
            <div className="overflow-x-auto max-h-[420px]">
              {result.rows.length === 0 ? (
                <p className="p-8 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                  No matching rows returned.
                </p>
              ) : (
                <table className="w-full text-xs text-left border-collapse">
                  <thead
                    className="sticky top-0"
                    style={{ background: "var(--bg-subtle)", color: "var(--text-secondary)" }}
                  >
                    <tr>
                      {columns.map((col) => (
                        <th key={col} className="px-3.5 py-2.5 font-semibold whitespace-nowrap border-b" style={{ borderColor: "var(--border)" }}>
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows.map((row, idx) => (
                      <tr
                        key={idx}
                        className="border-b last:border-b-0 transition-colors"
                        style={{ borderColor: "var(--border)" }}
                      >
                        {columns.map((col) => {
                          const val = row[col];
                          if (col.toLowerCase() === "url" && typeof val === "string") {
                            return (
                              <td key={col} className="px-3.5 py-2 whitespace-nowrap">
                                <a
                                  href={val}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 hover:underline"
                                  style={{ color: "var(--accent)" }}
                                >
                                  <ExternalLink className="w-3 h-3" />
                                  Link
                                </a>
                              </td>
                            );
                          }
                          if (col.toLowerCase() === "status" && typeof val === "string") {
                            const s =
                              val === "verified"
                                ? { bg: "var(--verified-soft)", color: "var(--verified)" }
                                : val === "flagged" || val === "contradiction"
                                  ? { bg: "var(--flagged-soft)", color: "var(--flagged)" }
                                  : { bg: "var(--pending-soft)", color: "var(--pending)" };
                            return (
                              <td key={col} className="px-3.5 py-2 whitespace-nowrap">
                                <span
                                  className="px-2 py-0.5 rounded-full text-[10px] font-medium"
                                  style={{ background: s.bg, color: s.color }}
                                >
                                  {val}
                                </span>
                              </td>
                            );
                          }
                          return (
                            <td key={col} className="px-3.5 py-2 max-w-[230px] truncate" title={String(val ?? "")}>
                              <span className={col === "Confidence" || col === "Score" || col === "Value" ? "font-mono" : ""}>
                                {String(val ?? "—")}
                              </span>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          {/* Mini Subgraph */}
          <div className="xl:col-span-5 card overflow-hidden flex flex-col">
            <div className="px-4 py-3 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
              <h3 className="font-serif text-[17px] font-medium">Matching Sub-Graph</h3>
              <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                {result.nodes.length} nodes · {result.edges.length} edges
              </span>
            </div>
            <div className="flex-1 min-h-[340px]" style={{ background: "var(--bg)" }}>
              <GraphCanvas nodes={result.nodes} edges={result.edges} height="360px" compact />
            </div>
          </div>

          {/* Collapsible Technical Query (for curious researchers / viva demos) */}
          <div className="xl:col-span-12 card overflow-hidden">
            <button
              type="button"
              onClick={() => setShowTechnical((v) => !v)}
              className="w-full px-4 py-2.5 flex items-center justify-between cursor-pointer"
              style={{ background: "var(--bg-subtle)" }}
            >
              <span className="text-[11px] font-semibold uppercase tracking-wider flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
                <Terminal className="w-3.5 h-3.5" />
                {showTechnical ? "Hide technical query (Cypher)" : "Show technical query (Cypher)"}
              </span>
              <span className="inline-flex items-center gap-2 text-xs" style={{ color: "var(--text-muted)" }}>
                {showTechnical && (
                  <span
                    onClick={(e) => {
                      e.stopPropagation();
                      copyCypher();
                    }}
                    className="inline-flex items-center gap-1 hover:underline"
                    style={{ color: "var(--accent)" }}
                  >
                    <Copy className="w-3 h-3" />
                    Copy
                  </span>
                )}
                {showTechnical ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </span>
            </button>
            {showTechnical && (
              <pre
                className="p-4 text-xs font-mono overflow-x-auto leading-relaxed border-t"
                style={{ color: "var(--text-primary)", background: "var(--surface)", borderColor: "var(--border)" }}
              >
                {result.cypher}
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
