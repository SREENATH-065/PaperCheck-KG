import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Flag,
  Pencil,
  Quote,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { NODE_TYPE_COLORS, type GraphEdge, type GraphNode } from "../types";

interface Props {
  edge: GraphEdge | null;
  node: GraphNode | null;
  onAction: (
    edgeId: string,
    payload: {
      action: "approve" | "flag" | "reject" | "edit";
      note?: string;
      source_snippet?: string;
      metric_value?: string;
      metric_unit?: string;
      confidence?: number;
    }
  ) => Promise<void>;
  loading?: boolean;
}

export const InspectorPanel: React.FC<Props> = ({ edge, node, onAction, loading }) => {
  const [editing, setEditing] = useState(false);
  const [draftSnippet, setDraftSnippet] = useState("");
  const [draftMetric, setDraftMetric] = useState("");
  const [draftUnit, setDraftUnit] = useState("");
  const [draftConf, setDraftConf] = useState(0.9);

  const openEdit = () => {
    if (!edge) return;
    setDraftSnippet(edge.source_snippet);
    setDraftMetric(edge.metric_value || "");
    setDraftUnit(edge.metric_unit || "");
    setDraftConf(edge.confidence);
    setEditing(true);
  };

  const saveEdit = async () => {
    if (!edge) return;
    await onAction(edge.id, {
      action: "edit",
      source_snippet: draftSnippet,
      metric_value: draftMetric || undefined,
      metric_unit: draftUnit || undefined,
      confidence: draftConf,
    });
    setEditing(false);
  };

  if (!edge && !node) {
    return (
      <div className="h-full flex flex-col items-center justify-center p-6 text-center">
        <div
          className="w-11 h-11 rounded-2xl flex items-center justify-center mb-3 border"
          style={{ background: "var(--bg-subtle)", borderColor: "var(--border)", color: "var(--accent)" }}
        >
          <Sparkles className="w-5 h-5" />
        </div>
        <h4 className="font-serif text-[17px] font-medium mb-1">Provenance Inspector</h4>
        <p className="text-xs leading-relaxed max-w-[230px]" style={{ color: "var(--text-muted)" }}>
          Click any edge or node on the canvas to inspect exact source quotes, confidence scores, contradiction alerts, and review actions.
        </p>
      </div>
    );
  }

  if (node && !edge) {
    return (
      <div className="h-full overflow-y-auto p-4 space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <span
              className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full text-white mb-2"
              style={{ background: NODE_TYPE_COLORS[node.node_type] }}
            >
              {node.node_type}
            </span>
            <h3 className="font-serif text-[19px] font-medium leading-snug">{node.label}</h3>
          </div>
        </div>

        <div className="p-3 rounded-xl border text-xs space-y-1.5" style={{ background: "var(--bg)", borderColor: "var(--border)" }}>
          <div className="flex justify-between">
            <span style={{ color: "var(--text-muted)" }}>Node ID</span>
            <span className="font-mono text-[10px]">{node.id}</span>
          </div>
          <div className="flex justify-between">
            <span style={{ color: "var(--text-muted)" }}>Connections</span>
            <span className="font-mono">{node.degree ?? "—"}</span>
          </div>
        </div>

        {node.aliases && node.aliases.length > 0 && (
          <div>
            <h4 className="text-[11px] font-semibold uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Merged Aliases
            </h4>
            <div className="flex flex-wrap gap-1.5">
              {node.aliases.map((a) => (
                <span
                  key={a}
                  className="px-2 py-0.5 rounded-md text-xs border"
                  style={{ background: "var(--accent-soft)", borderColor: "transparent", color: "var(--accent)" }}
                >
                  {a}
                </span>
              ))}
            </div>
          </div>
        )}

        {Boolean(node.properties?.abstract) && (
          <div>
            <h4 className="text-[11px] font-semibold uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Abstract Preview
            </h4>
            <p className="font-serif text-[13px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {String(node.properties.abstract)}
            </p>
          </div>
        )}

        {Boolean(node.properties?.url) && (
          <a
            href={String(node.properties.url)}
            target="_blank"
            rel="noreferrer"
            className="btn-secondary w-full py-2 text-xs flex items-center justify-center gap-1.5"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            View Source Paper
          </a>
        )}
      </div>
    );
  }

  if (!edge) return null;

  const statusStyle =
    edge.status === "verified"
      ? { bg: "var(--verified-soft)", color: "var(--verified)", label: "Verified" }
      : edge.status === "pending"
        ? { bg: "var(--pending-soft)", color: "var(--pending)", label: "Pending Review" }
        : edge.status === "contradiction"
          ? { bg: "var(--flagged-soft)", color: "var(--flagged)", label: "Contradiction" }
          : { bg: "var(--flagged-soft)", color: "var(--flagged)", label: "Flagged" };

  return (
    <div className="h-full overflow-y-auto p-4 space-y-4">
      {/* Header status badge */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
          Triple Provenance
        </span>
        <span
          className="px-2.5 py-0.5 rounded-full text-[11px] font-medium"
          style={{ background: statusStyle.bg, color: statusStyle.color }}
        >
          {statusStyle.label}
        </span>
      </div>

      {/* Triple visual card */}
      <div
        className="p-3.5 rounded-xl border space-y-2"
        style={{ background: "var(--bg)", borderColor: "var(--border)" }}
      >
        <div className="text-xs font-medium leading-snug">{edge.source_label || edge.source_id}</div>
        <div className="flex items-center gap-2">
          <span
            className="font-mono text-[10px] px-2 py-0.5 rounded-md border"
            style={{ background: "var(--surface)", borderColor: "var(--border)", color: "var(--accent)" }}
          >
            —[{edge.predicate}]→
          </span>
          {edge.metric_value && (
            <span className="font-mono text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
              {edge.metric_value}
              {edge.metric_unit || ""}
            </span>
          )}
        </div>
        <div className="text-xs font-medium leading-snug">{edge.target_label || edge.target_id}</div>
        {edge.dataset_context && (
          <div className="text-[11px] pt-1 border-t" style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
            Dataset context: <strong style={{ color: "var(--text-secondary)" }}>{edge.dataset_context}</strong>
          </div>
        )}
      </div>

      {/* Contradiction Alert */}
      {(edge.status === "flagged" || edge.status === "contradiction") && edge.flag_reason && (
        <div
          className="p-3 rounded-xl border text-xs space-y-1.5"
          style={{
            background: "var(--flagged-soft)",
            borderColor: "color-mix(in srgb, var(--flagged) 40%, transparent)",
            color: "var(--flagged)",
          }}
        >
          <div className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
            <span>
              {edge.conflict_type === "metric_contradiction"
                ? "Contradiction Detected"
                : edge.conflict_type === "snippet_mismatch"
                  ? "Evidence Mismatch"
                  : "Flagged for Review"}
            </span>
          </div>
          <p className="leading-relaxed opacity-95">{edge.flag_reason}</p>
        </div>
      )}

      {/* Confidence Meter */}
      <div className="space-y-1.5">
        <div className="flex justify-between text-xs">
          <span style={{ color: "var(--text-muted)" }}>Extraction Confidence</span>
          <span className="font-mono font-medium">{Math.round(edge.confidence * 100)}%</span>
        </div>
        <div className="h-2 rounded-full overflow-hidden" style={{ background: "var(--bg-subtle)" }}>
          <div
            className="h-full rounded-full"
            style={{
              width: `${Math.round(edge.confidence * 100)}%`,
              background:
                edge.confidence >= 0.85
                  ? "var(--verified)"
                  : edge.confidence >= 0.72
                    ? "var(--pending)"
                    : "var(--flagged)",
            }}
          />
        </div>
      </div>

      {/* Exact Source Evidence Quote */}
      <div>
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
          <Quote className="w-3 h-3" />
          <span>Source Evidence</span>
        </div>
        <blockquote
          className="font-serif italic text-[13.5px] leading-relaxed p-3 rounded-xl border-l-2"
          style={{
            background: "var(--bg)",
            borderLeftColor: "var(--accent)",
            color: "var(--text-primary)",
          }}
        >
          “{edge.source_snippet}”
        </blockquote>
        <p className="text-[11px] mt-1.5 leading-snug" style={{ color: "var(--text-muted)" }}>
          From: <span style={{ color: "var(--text-secondary)" }}>{edge.paper_title || "Research Paper"}</span>
          {edge.paper_year ? ` (${edge.paper_year})` : ""}
        </p>
      </div>

      {/* Conflicting Paper B Preview */}
      {edge.conflict_edge && (
        <div className="p-3 rounded-xl border space-y-1" style={{ background: "var(--surface)", borderColor: "var(--border)" }}>
          <div className="text-[10px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
            Conflicting Report
          </div>
          <div className="text-xs font-medium">
            {edge.conflict_edge.metric_value}
            {edge.conflict_edge.metric_unit || ""} on {edge.conflict_edge.dataset_context}
          </div>
          <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
            {edge.conflict_edge.paper_title}
          </div>
        </div>
      )}

      {/* Inline Editor */}
      {editing && (
        <div className="p-3 rounded-xl border space-y-2.5" style={{ background: "var(--bg)", borderColor: "var(--border-strong)" }}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold">Edit Triple</span>
            <button onClick={() => setEditing(false)} className="cursor-pointer" style={{ color: "var(--text-muted)" }}>
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px]" style={{ color: "var(--text-muted)" }}>Metric Value</label>
              <input
                value={draftMetric}
                onChange={(e) => setDraftMetric(e.target.value)}
                className="input-editorial w-full px-2 py-1 text-xs mt-0.5 font-mono"
                placeholder="e.g. 76.4"
              />
            </div>
            <div>
              <label className="text-[10px]" style={{ color: "var(--text-muted)" }}>Unit</label>
              <input
                value={draftUnit}
                onChange={(e) => setDraftUnit(e.target.value)}
                className="input-editorial w-full px-2 py-1 text-xs mt-0.5 font-mono"
                placeholder="%"
              />
            </div>
          </div>
          <div>
            <label className="text-[10px]" style={{ color: "var(--text-muted)" }}>
              Confidence ({Math.round(draftConf * 100)}%)
            </label>
            <input
              type="range"
              min={0.1}
              max={1}
              step={0.01}
              value={draftConf}
              onChange={(e) => setDraftConf(Number(e.target.value))}
              className="w-full"
            />
          </div>
          <div>
            <label className="text-[10px]" style={{ color: "var(--text-muted)" }}>Source Snippet</label>
            <textarea
              rows={3}
              value={draftSnippet}
              onChange={(e) => setDraftSnippet(e.target.value)}
              className="input-editorial w-full px-2 py-1.5 text-xs mt-0.5"
            />
          </div>
          <button onClick={saveEdit} disabled={loading} className="btn-primary w-full py-1.5 text-xs cursor-pointer">
            Save Changes
          </button>
        </div>
      )}

      {/* Quick Action Buttons */}
      <div className="grid grid-cols-2 gap-2 pt-1">
        <button
          disabled={loading}
          onClick={() => onAction(edge.id, { action: "approve" })}
          className="py-2 px-2.5 rounded-xl text-xs font-medium flex items-center justify-center gap-1.5 border cursor-pointer transition-colors"
          style={{
            background: "var(--verified-soft)",
            borderColor: "color-mix(in srgb, var(--verified) 35%, transparent)",
            color: "var(--verified)",
          }}
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          Approve Fact
        </button>

        <button
          disabled={loading}
          onClick={() => onAction(edge.id, { action: "flag", note: "Flagged from Graph Explorer for investigation." })}
          className="py-2 px-2.5 rounded-xl text-xs font-medium flex items-center justify-center gap-1.5 border cursor-pointer transition-colors"
          style={{
            background: "var(--flagged-soft)",
            borderColor: "color-mix(in srgb, var(--flagged) 35%, transparent)",
            color: "var(--flagged)",
          }}
        >
          <Flag className="w-3.5 h-3.5" />
          Flag / Review
        </button>

        <button
          disabled={loading}
          onClick={openEdit}
          className="btn-secondary py-2 px-2.5 text-xs flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <Pencil className="w-3.5 h-3.5" />
          Edit Triple
        </button>

        <a
          href={edge.paper_url}
          target="_blank"
          rel="noreferrer"
          className="btn-secondary py-2 px-2.5 text-xs flex items-center justify-center gap-1.5"
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Source PDF
        </a>
      </div>

      <button
        disabled={loading}
        onClick={() => onAction(edge.id, { action: "reject" })}
        className="w-full py-1.5 text-[11px] flex items-center justify-center gap-1 cursor-pointer opacity-70 hover:opacity-100"
        style={{ color: "var(--flagged)" }}
      >
        <Trash2 className="w-3 h-3" />
        Reject & remove triple
      </button>
    </div>
  );
};
