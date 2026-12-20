import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ExternalLink,
  GitMerge,
  Quote,
  ShieldAlert,
  Trash2,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { ContradictionPair, EntityMergeRecord, GraphEdge } from "../types";

type TabKey = "all_flagged" | "contradictions" | "low_confidence" | "pending" | "merges";

export const VerificationQueuePage: React.FC = () => {
  const { setKpisFromResponse, refreshGlobal, notify } = useApp();
  const [activeTab, setActiveTab] = useState<TabKey>("contradictions");
  const [counts, setCounts] = useState({
    all_flagged: 0,
    contradictions: 0,
    low_confidence: 0,
    pending: 0,
    merges: 0,
  });
  const [contradictions, setContradictions] = useState<ContradictionPair[]>([]);
  const [flaggedItems, setFlaggedItems] = useState<GraphEdge[]>([]);
  const [lowConfItems, setLowConfItems] = useState<GraphEdge[]>([]);
  const [pendingItems, setPendingItems] = useState<GraphEdge[]>([]);
  const [merges, setMerges] = useState<EntityMergeRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    try {
      setLoading(true);
      const data = await api.getReviewQueue(activeTab);
      setCounts(data.counts);
      setContradictions(data.contradiction_pairs);
      setFlaggedItems(data.flagged_items);
      setLowConfItems(data.low_confidence_items);
      setPendingItems(data.pending_items);
      setMerges(data.merges);
      setKpisFromResponse(data.kpis);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load queue", "error");
    } finally {
      setLoading(false);
    }
  }, [activeTab, setKpisFromResponse, notify]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const handleEdgeAction = async (edgeId: string, action: "approve" | "reject" | "flag") => {
    try {
      setBusyId(edgeId);
      const res = await api.reviewEdge(edgeId, { action });
      setKpisFromResponse(res.kpis);
      refreshGlobal();
      notify(
        action === "approve"
          ? "Claim approved & synced. Precision % recalculated."
          : action === "reject"
            ? "Claim rejected & removed from graph."
            : "Claim kept flagged for review.",
        action === "approve" ? "success" : "info"
      );
      await loadQueue();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action failed", "error");
    } finally {
      setBusyId(null);
    }
  };

  const handleMergeAction = async (mergeId: string, action: "confirm" | "reject") => {
    try {
      setBusyId(mergeId);
      const res = await api.reviewMerge(mergeId, action);
      setKpisFromResponse(res.kpis);
      refreshGlobal();
      notify(
        action === "confirm" ? "Entity merge confirmed." : "Entity merge rejected.",
        action === "confirm" ? "success" : "warning"
      );
      await loadQueue();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Merge update failed", "error");
    } finally {
      setBusyId(null);
    }
  };

  const tabs: { key: TabKey; label: string; count: number; icon: React.ReactNode }[] = [
    { key: "contradictions", label: "Contradictions", count: counts.contradictions, icon: <AlertTriangle className="w-3.5 h-3.5" /> },
    { key: "all_flagged", label: "All Flagged", count: counts.all_flagged, icon: <ShieldAlert className="w-3.5 h-3.5" /> },
    { key: "low_confidence", label: "Low Confidence", count: counts.low_confidence, icon: <XCircle className="w-3.5 h-3.5" /> },
    { key: "pending", label: "Pending", count: counts.pending, icon: <Clock className="w-3.5 h-3.5" /> },
    { key: "merges", label: "Merged Duplicates", count: counts.merges, icon: <GitMerge className="w-3.5 h-3.5" /> },
  ];

  const renderEdgeCard = (e: GraphEdge) => (
    <div key={e.id} className="card p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
            <span>{e.source_label || e.source_id}</span>
            <span
              className="font-mono text-[11px] px-2 py-0.5 rounded-md border"
              style={{ background: "var(--bg)", borderColor: "var(--border)", color: "var(--accent)" }}
            >
              —[{e.predicate}]→
            </span>
            <span>{e.target_label || e.target_id}</span>
            {e.metric_value && (
              <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded-md" style={{ background: "var(--bg-subtle)" }}>
                {e.metric_value}
                {e.metric_unit || ""}
              </span>
            )}
          </div>
          <div className="text-xs" style={{ color: "var(--text-muted)" }}>
            {e.paper_title} {e.paper_year ? `(${e.paper_year})` : ""}
            {e.dataset_context ? ` · Dataset: ${e.dataset_context}` : ""}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span
            className="font-mono text-[11px] px-2 py-0.5 rounded-full font-medium"
            style={{
              background: e.confidence < 0.72 ? "var(--flagged-soft)" : "var(--pending-soft)",
              color: e.confidence < 0.72 ? "var(--flagged)" : "var(--pending)",
            }}
          >
            {Math.round(e.confidence * 100)}% conf
          </span>
        </div>
      </div>

      {e.flag_reason && (
        <div
          className="text-xs p-2.5 rounded-lg border"
          style={{
            background: "var(--flagged-soft)",
            borderColor: "color-mix(in srgb, var(--flagged) 30%, transparent)",
            color: "var(--flagged)",
          }}
        >
          {e.flag_reason}
        </div>
      )}

      <blockquote
        className="font-serif italic text-[14px] leading-relaxed p-3 rounded-xl border-l-2"
        style={{ background: "var(--bg)", borderLeftColor: "var(--accent)" }}
      >
        “{e.source_snippet}”
      </blockquote>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <a
          href={e.paper_url}
          target="_blank"
          rel="noreferrer"
          className="text-xs inline-flex items-center gap-1 hover:underline"
          style={{ color: "var(--text-secondary)" }}
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Open Source Paper
        </a>
        <div className="flex items-center gap-2">
          <button
            disabled={busyId === e.id}
            onClick={() => handleEdgeAction(e.id, "reject")}
            className="btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5 cursor-pointer"
            style={{ color: "var(--flagged)" }}
          >
            <Trash2 className="w-3.5 h-3.5" />
            Reject
          </button>
          <button
            disabled={busyId === e.id}
            onClick={() => handleEdgeAction(e.id, "approve")}
            className="px-3.5 py-1.5 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 border cursor-pointer"
            style={{
              background: "var(--verified-soft)",
              borderColor: "color-mix(in srgb, var(--verified) 35%, transparent)",
              color: "var(--verified)",
            }}
          >
            <CheckCircle2 className="w-3.5 h-3.5" />
            Approve Fact
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="max-w-[1260px] mx-auto px-4 lg:px-8 py-8 space-y-6">
      <div className="space-y-1">
        <h1 className="font-serif text-[32px] font-normal tracking-tight">
          Verification Queue
        </h1>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          Human-in-the-loop audit of cross-paper contradictions, low-confidence extractions, and deduplicated entity aliases. Every decision syncs back to the graph and recalculates precision %.
        </p>
      </div>

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b pb-3" style={{ borderColor: "var(--border)" }}>
        {tabs.map((tab) => {
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className="px-3.5 py-2 rounded-xl text-xs font-medium inline-flex items-center gap-2 border cursor-pointer transition-all"
              style={{
                background: active ? "var(--surface)" : "transparent",
                borderColor: active ? "var(--border-strong)" : "transparent",
                color: active ? "var(--text-primary)" : "var(--text-secondary)",
                boxShadow: active ? "var(--shadow-sm)" : "none",
              }}
            >
              {tab.icon}
              <span>{tab.label}</span>
              <span
                className="font-mono text-[10px] px-1.5 py-0.5 rounded-full"
                style={{
                  background: active ? "var(--accent-soft)" : "var(--bg-subtle)",
                  color: active ? "var(--accent)" : "var(--text-muted)",
                }}
              >
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="py-16 text-center text-sm" style={{ color: "var(--text-muted)" }}>
          Loading verification queue…
        </div>
      ) : (
        <div className="space-y-4">
          {/* Side-by-side Contradiction Cards */}
          {activeTab === "contradictions" && (
            <>
              {contradictions.length === 0 ? (
                <div className="card p-12 text-center">
                  <CheckCircle2 className="w-8 h-8 mx-auto mb-2" style={{ color: "var(--verified)" }} />
                  <h3 className="font-serif text-lg">No unresolved contradictions</h3>
                  <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    All competing metric claims have been reviewed and resolved.
                  </p>
                </div>
              ) : (
                contradictions.map((pair) => (
                  <div key={pair.pair_id} className="card overflow-hidden">
                    <div
                      className="px-5 py-3 border-b flex flex-wrap items-center justify-between gap-2"
                      style={{
                        background: "var(--flagged-soft)",
                        borderColor: "color-mix(in srgb, var(--flagged) 25%, transparent)",
                      }}
                    >
                      <div className="flex items-center gap-2 text-xs font-semibold" style={{ color: "var(--flagged)" }}>
                        <AlertTriangle className="w-4 h-4" />
                        <span>
                          Conflicting {pair.metric} on {pair.method} / {pair.dataset}
                        </span>
                      </div>
                      <span className="font-mono text-[11px] font-semibold" style={{ color: "var(--flagged)" }}>
                        {pair.paper_a.metric_value}
                        {pair.paper_a.metric_unit} vs. {pair.paper_b.metric_value}
                        {pair.paper_b.metric_unit}
                      </span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-y-0 md:divide-x" style={{ borderColor: "var(--border)" }}>
                      {[
                        { label: "Paper A Claim", edge: pair.paper_a },
                        { label: "Paper B Claim", edge: pair.paper_b },
                      ].map(({ label, edge }) => (
                        <div key={edge.id} className="p-5 flex flex-col justify-between gap-3">
                          <div className="space-y-2.5">
                            <div className="flex items-center justify-between">
                              <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                                {label}
                              </span>
                              <span className="font-mono text-lg font-semibold" style={{ color: "var(--text-primary)" }}>
                                {edge.metric_value}
                                {edge.metric_unit}
                              </span>
                            </div>
                            <p className="text-sm font-medium leading-snug">{edge.paper_title}</p>
                            <blockquote
                              className="font-serif italic text-[13.5px] leading-relaxed p-3 rounded-xl border-l-2"
                              style={{ background: "var(--bg)", borderLeftColor: "var(--accent)" }}
                            >
                              <Quote className="w-3 h-3 inline mr-1 opacity-50" />
                              {edge.source_snippet}
                            </blockquote>
                          </div>

                          <div className="flex items-center justify-between gap-2 pt-2 border-t" style={{ borderColor: "var(--border)" }}>
                            <a
                              href={edge.paper_url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-xs inline-flex items-center gap-1 hover:underline"
                              style={{ color: "var(--text-secondary)" }}
                            >
                              <ExternalLink className="w-3 h-3" />
                              Source ({edge.paper_year})
                            </a>
                            <div className="flex items-center gap-1.5">
                              <button
                                disabled={busyId === edge.id}
                                onClick={() => handleEdgeAction(edge.id, "reject")}
                                className="btn-secondary px-2.5 py-1 text-[11px] cursor-pointer"
                                style={{ color: "var(--flagged)" }}
                              >
                                Reject
                              </button>
                              <button
                                disabled={busyId === edge.id}
                                onClick={() => handleEdgeAction(edge.id, "approve")}
                                className="px-2.5 py-1 rounded-lg text-[11px] font-medium border cursor-pointer"
                                style={{
                                  background: "var(--verified-soft)",
                                  borderColor: "color-mix(in srgb, var(--verified) 35%, transparent)",
                                  color: "var(--verified)",
                                }}
                              >
                                Trust This Claim
                              </button>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </>
          )}

          {activeTab === "all_flagged" &&
            (flaggedItems.length === 0 ? (
              <div className="card p-12 text-center text-sm" style={{ color: "var(--text-muted)" }}>
                Zero flagged triples remaining.
              </div>
            ) : (
              flaggedItems.map(renderEdgeCard)
            ))}

          {activeTab === "low_confidence" &&
            (lowConfItems.length === 0 ? (
              <div className="card p-12 text-center text-sm" style={{ color: "var(--text-muted)" }}>
                No low-confidence or snippet-mismatch extractions found.
              </div>
            ) : (
              lowConfItems.map(renderEdgeCard)
            ))}

          {activeTab === "pending" &&
            (pendingItems.length === 0 ? (
              <div className="card p-12 text-center text-sm" style={{ color: "var(--text-muted)" }}>
                No pending items awaiting review.
              </div>
            ) : (
              pendingItems.map(renderEdgeCard)
            ))}

          {activeTab === "merges" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {merges.length === 0 ? (
                <div className="md:col-span-2 card p-12 text-center text-sm" style={{ color: "var(--text-muted)" }}>
                  No entity duplicate merges recorded yet.
                </div>
              ) : (
                merges.map((m) => (
                  <div key={m.id} className="card p-4 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span
                          className="text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full"
                          style={{ background: "var(--bg-subtle)", color: "var(--text-secondary)" }}
                        >
                          {m.node_type}
                        </span>
                        <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                          <span className="line-through opacity-65">{m.alias_label}</span>
                          <span style={{ color: "var(--accent)" }}>→</span>
                          <strong className="font-serif text-[16px]">{m.canonical_label}</strong>
                        </div>
                      </div>
                      <span
                        className="font-mono text-xs font-semibold px-2 py-1 rounded-lg"
                        style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                      >
                        {Math.round(m.similarity_score * 100)}%
                      </span>
                    </div>

                    <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                      Method: <span className="font-mono">{m.method}</span> · Status:{" "}
                      <strong
                        style={{
                          color:
                            m.status === "confirmed"
                              ? "var(--verified)"
                              : m.status === "rejected"
                                ? "var(--flagged)"
                                : "var(--pending)",
                        }}
                      >
                        {m.status}
                      </strong>
                    </p>

                    <div className="flex items-center gap-2 pt-1">
                      <button
                        disabled={busyId === m.id}
                        onClick={() => handleMergeAction(m.id, "confirm")}
                        className="flex-1 py-1.5 rounded-lg text-xs font-medium border cursor-pointer"
                        style={{
                          background: "var(--verified-soft)",
                          borderColor: "color-mix(in srgb, var(--verified) 35%, transparent)",
                          color: "var(--verified)",
                        }}
                      >
                        Confirm Merge
                      </button>
                      <button
                        disabled={busyId === m.id}
                        onClick={() => handleMergeAction(m.id, "reject")}
                        className="flex-1 btn-secondary py-1.5 text-xs cursor-pointer"
                        style={{ color: "var(--flagged)" }}
                      >
                        Reject Merge
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
