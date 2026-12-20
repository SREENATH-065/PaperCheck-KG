import React, { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw, Search } from "lucide-react";
import { api } from "../api/client";
import { ActivityTicker } from "../components/ActivityTicker";
import { GraphCanvas } from "../components/GraphCanvas";
import { InspectorPanel } from "../components/InspectorPanel";
import { useApp } from "../context/AppContext";
import {
  EDGE_TYPES,
  NODE_TYPE_COLORS,
  NODE_TYPES,
  type EdgeType,
  type GraphEdge,
  type GraphNode,
  type NodeType,
} from "../types";

export const GraphExplorerPage: React.FC = () => {
  const { setKpisFromResponse, refreshGlobal, notify } = useApp();

  const [search, setSearch] = useState("");
  const [activeNodeTypes, setActiveNodeTypes] = useState<NodeType[]>([...NODE_TYPES]);
  const [activePredicates, setActivePredicates] = useState<EdgeType[]>([...EDGE_TYPES]);
  const [activeStatuses, setActiveStatuses] = useState<string[]>([
    "verified",
    "pending",
    "flagged",
  ]);
  const [minConf, setMinConf] = useState(0.5);

  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [edges, setEdges] = useState<GraphEdge[]>([]);
  const [stats, setStats] = useState({ totalNodes: 0, totalEdges: 0, truncated: false });
  const [loading, setLoading] = useState(false);

  const [selectedEdge, setSelectedEdge] = useState<GraphEdge | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const fetchGraph = useCallback(async () => {
    try {
      setLoading(true);
      const res = await api.getGraph({
        search,
        node_types: activeNodeTypes,
        predicates: activePredicates,
        statuses: activeStatuses,
        min_confidence: minConf,
        limit_nodes: 140,
      });
      setNodes(res.nodes);
      setEdges(res.edges);
      setStats({
        totalNodes: res.total_matching_nodes,
        totalEdges: res.total_matching_edges,
        truncated: res.truncated,
      });
      setKpisFromResponse(res.kpis);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load graph", "error");
    } finally {
      setLoading(false);
    }
  }, [search, activeNodeTypes, activePredicates, activeStatuses, minConf, setKpisFromResponse, notify]);

  useEffect(() => {
    const t = setTimeout(fetchGraph, 200);
    return () => clearTimeout(t);
  }, [fetchGraph]);

  const toggleItem = <T,>(list: T[], item: T, setter: (v: T[]) => void) => {
    if (list.includes(item)) {
      setter(list.filter((x) => x !== item));
    } else {
      setter([...list, item]);
    }
  };

  const handleSelectEdge = async (edge: GraphEdge) => {
    setSelectedNode(null);
    setSelectedEdge(edge);
    try {
      const full = await api.getEdgeDetail(edge.id);
      setSelectedEdge(full);
    } catch {
      // keep shallow edge
    }
  };

  const handleSelectNode = (node: GraphNode) => {
    setSelectedEdge(null);
    setSelectedNode(node);
  };

  const handleInspectorAction = async (
    edgeId: string,
    payload: {
      action: "approve" | "flag" | "reject" | "edit";
      note?: string;
      source_snippet?: string;
      metric_value?: string;
      metric_unit?: string;
      confidence?: number;
    }
  ) => {
    try {
      setActionLoading(true);
      const res = await api.reviewEdge(edgeId, payload);
      setKpisFromResponse(res.kpis);
      refreshGlobal();
      if (payload.action === "reject") {
        setSelectedEdge(null);
        notify("Triple rejected and removed.", "info");
      } else {
        const refreshed = await api.getEdgeDetail(edgeId);
        setSelectedEdge(refreshed);
        notify(
          payload.action === "approve"
            ? "Fact marked verified & synced."
            : payload.action === "flag"
              ? "Fact flagged for verification queue."
              : "Triple updated & synced.",
          "success"
        );
      }
      fetchGraph();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-56px)]">
      {/* 3-Pane Explorer */}
      <div className="flex-1 flex flex-col lg:flex-row overflow-hidden">
        {/* Left Sidebar (~20%) */}
        <aside
          className="w-full lg:w-[270px] xl:w-[290px] shrink-0 border-b lg:border-b-0 lg:border-r overflow-y-auto p-4 space-y-5"
          style={{ background: "var(--surface)", borderColor: "var(--border)" }}
        >
          {/* Search */}
          <div className="space-y-1.5">
            <label className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              Search Entities & Quotes
            </label>
            <div className="relative">
              <Search
                className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2"
                style={{ color: "var(--text-muted)" }}
              />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="GraphRAG, HotpotQA, K. He…"
                className="input-editorial w-full pl-8 pr-3 py-1.5 text-xs"
              />
            </div>
          </div>

          {/* Entity Type Toggles */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                Node Types
              </span>
              <button
                onClick={() => setActiveNodeTypes([...NODE_TYPES])}
                className="text-[10px] cursor-pointer hover:underline"
                style={{ color: "var(--accent)" }}
              >
                All
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {NODE_TYPES.map((nt) => {
                const active = activeNodeTypes.includes(nt);
                return (
                  <button
                    key={nt}
                    onClick={() => toggleItem(activeNodeTypes, nt, setActiveNodeTypes)}
                    className="px-2.5 py-1 rounded-full text-[11px] font-medium flex items-center gap-1.5 border cursor-pointer transition-all"
                    style={{
                      background: active ? "var(--bg)" : "transparent",
                      borderColor: active ? NODE_TYPE_COLORS[nt] : "var(--border)",
                      color: active ? "var(--text-primary)" : "var(--text-muted)",
                      opacity: active ? 1 : 0.6,
                    }}
                  >
                    <span
                      className="w-2 h-2 rounded-full"
                      style={{ background: NODE_TYPE_COLORS[nt] }}
                    />
                    {nt}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Relationship Toggles */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                Relationships
              </span>
              <button
                onClick={() => setActivePredicates([...EDGE_TYPES])}
                className="text-[10px] cursor-pointer hover:underline"
                style={{ color: "var(--accent)" }}
              >
                All
              </button>
            </div>
            <div className="space-y-1">
              {EDGE_TYPES.map((pred) => {
                const active = activePredicates.includes(pred);
                return (
                  <label
                    key={pred}
                    className="flex items-center gap-2 text-xs py-1 px-1.5 rounded-lg cursor-pointer hover:opacity-90"
                    style={{ color: active ? "var(--text-primary)" : "var(--text-muted)" }}
                  >
                    <input
                      type="checkbox"
                      checked={active}
                      onChange={() => toggleItem(activePredicates, pred, setActivePredicates)}
                      className="accent-[var(--accent)]"
                    />
                    <span className="font-mono text-[11px]">{pred}</span>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Trust Status Filter */}
          <div className="space-y-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              Trust Status
            </span>
            <div className="space-y-1.5">
              {[
                { key: "verified", label: "Verified (solid green)", color: "var(--verified)", dash: false },
                { key: "pending", label: "Pending (dashed amber)", color: "var(--pending)", dash: true },
                { key: "flagged", label: "Flagged / Contradiction", color: "var(--flagged)", dash: true },
              ].map((s) => {
                const active = activeStatuses.includes(s.key);
                return (
                  <button
                    key={s.key}
                    onClick={() => toggleItem(activeStatuses, s.key, setActiveStatuses)}
                    className="w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-xs border cursor-pointer text-left transition-all"
                    style={{
                      background: active ? "var(--bg)" : "transparent",
                      borderColor: active ? s.color : "var(--border)",
                      color: active ? "var(--text-primary)" : "var(--text-muted)",
                    }}
                  >
                    <span
                      className="w-5 h-0 shrink-0"
                      style={{
                        borderTop: `2.5px ${s.dash ? "dashed" : "solid"} ${s.color}`,
                      }}
                    />
                    <span className="truncate">{s.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Confidence Slider */}
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                Min Confidence
              </span>
              <span className="font-mono font-medium">{Math.round(minConf * 100)}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={0.95}
              step={0.05}
              value={minConf}
              onChange={(e) => setMinConf(Number(e.target.value))}
              className="w-full"
            />
          </div>

          {/* Graph stats */}
          <div
            className="p-2.5 rounded-xl border text-[11px] space-y-0.5"
            style={{ background: "var(--bg)", borderColor: "var(--border)", color: "var(--text-secondary)" }}
          >
            <div className="flex justify-between">
              <span>Visible nodes</span>
              <strong className="font-mono">{nodes.length} / {stats.totalNodes}</strong>
            </div>
            <div className="flex justify-between">
              <span>Visible edges</span>
              <strong className="font-mono">{edges.length} / {stats.totalEdges}</strong>
            </div>
            {stats.truncated && (
              <p className="text-[10px] pt-1" style={{ color: "var(--text-muted)" }}>
                Showing top 140 connected nodes (contradictions always included). Use search to focus.
              </p>
            )}
          </div>
        </aside>

        {/* Center Canvas (~55%) */}
        <main className="flex-1 relative min-h-[380px]" style={{ background: "var(--bg)" }}>
          <div
            className="absolute top-3 left-3 z-10 flex items-center gap-2 px-3 py-1.5 rounded-full border text-[11px] shadow-sm"
            style={{
              background: "color-mix(in srgb, var(--surface) 92%, transparent)",
              borderColor: "var(--border)",
              color: "var(--text-secondary)",
            }}
          >
            {loading ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" style={{ color: "var(--accent)" }} />
            ) : (
              <span className="w-2 h-2 rounded-full" style={{ background: "var(--verified)" }} />
            )}
            <span>Click any edge to inspect provenance quote</span>
            <button
              onClick={fetchGraph}
              title="Refresh layout"
              className="ml-1 cursor-pointer hover:opacity-75"
              style={{ color: "var(--text-muted)" }}
            >
              <RefreshCw className="w-3 h-3" />
            </button>
          </div>

          <GraphCanvas
            nodes={nodes}
            edges={edges}
            selectedEdgeId={selectedEdge?.id}
            selectedNodeId={selectedNode?.id}
            onSelectEdge={handleSelectEdge}
            onSelectNode={handleSelectNode}
          />
        </main>

        {/* Right Inspector (~25%) */}
        <aside
          className="w-full lg:w-[320px] xl:w-[350px] shrink-0 border-t lg:border-t-0 lg:border-l overflow-hidden"
          style={{ background: "var(--surface)", borderColor: "var(--border)" }}
        >
          <InspectorPanel
            edge={selectedEdge}
            node={selectedNode}
            onAction={handleInspectorAction}
            loading={actionLoading}
          />
        </aside>
      </div>

      {/* Bottom Ticker */}
      <ActivityTicker />
    </div>
  );
};
