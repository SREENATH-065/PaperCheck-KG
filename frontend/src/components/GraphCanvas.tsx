import React, { useCallback, useEffect, useRef, useState } from "react";
import cytoscape, { type Core, type LayoutOptions } from "cytoscape";
import { Maximize2, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { useApp } from "../context/AppContext";
import { NODE_TYPE_COLORS, type GraphEdge, type GraphNode } from "../types";

interface Props {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedEdgeId?: string | null;
  selectedNodeId?: string | null;
  onSelectEdge?: (edge: GraphEdge) => void;
  onSelectNode?: (node: GraphNode) => void;
  height?: string;
  compact?: boolean;
}

interface HoverTooltip {
  x: number;
  y: number;
  badge: string;
  title: string;
  subtitle?: string;
  badgeColor: string;
}

function buildLayoutOptions(nodeCount: number, compact: boolean): LayoutOptions {
  if (nodeCount === 0) return { name: "preset" };
  return {
    name: "cose",
    animate: false,
    randomize: true,
    nodeDimensionsIncludeLabels: true,
    idealEdgeLength: compact ? 115 : 175,
    nodeRepulsion: compact ? 9500 : 20000,
    edgeElasticity: compact ? 120 : 160,
    componentSpacing: compact ? 75 : 130,
    nodeOverlap: compact ? 28 : 48,
    gravity: compact ? 0.25 : 0.16,
    numIter: 1200,
    initialTemp: 260,
    coolingFactor: 0.96,
    padding: compact ? 36 : 56,
  } as unknown as LayoutOptions;
}

function truncateLabel(text: string, maxLen: number): string {
  const clean = text.trim();
  return clean.length > maxLen ? `${clean.slice(0, maxLen - 1).trim()}…` : clean;
}

export const GraphCanvas: React.FC<Props> = ({
  nodes,
  edges,
  selectedEdgeId,
  selectedNodeId,
  onSelectEdge,
  onSelectNode,
  height = "100%",
  compact = false,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<Core | null>(null);
  const { theme } = useApp();
  const [tooltip, setTooltip] = useState<HoverTooltip | null>(null);

  const edgeCbRef = useRef(onSelectEdge);
  const nodeCbRef = useRef(onSelectNode);
  edgeCbRef.current = onSelectEdge;
  nodeCbRef.current = onSelectNode;

  useEffect(() => {
    if (!containerRef.current) return;

    const isDark = theme === "dark";
    const textColor = isDark ? "#eceae3" : "#1f1e1d";
    const haloColor = isDark ? "#1f1e1b" : "#faf9f5";
    const verifiedColor = isDark ? "#5cb88a" : "#2b7a53";
    const pendingColor = isDark ? "#e0ad48" : "#b27814";
    const flaggedColor = isDark ? "#e36c6c" : "#b83a3a";
    const edgeLabelBg = isDark ? "#24221f" : "#ffffff";
    const edgeLabelBorder = isDark ? "#46423a" : "#d4cfc3";

    const maxLabelChars = compact ? 18 : 22;

    const elements = [
      ...nodes.map((n) => ({
        data: {
          id: n.id,
          label: truncateLabel(n.label, maxLabelChars),
          fullLabel: n.label,
          node_type: n.node_type,
          color: NODE_TYPE_COLORS[n.node_type] || "#7f7b72",
          size: Math.min(54, Math.max(26, 24 + (n.degree || 1) * (compact ? 1.8 : 2.1))),
          raw: n,
        },
      })),
      ...edges.map((e) => ({
        data: {
          id: e.id,
          source: e.source_id,
          target: e.target_id,
          label:
            e.predicate === "reports_metric" && e.metric_value
              ? `${e.metric_value}${e.metric_unit || ""}`
              : e.predicate.replace("_", " "),
          status: e.status,
          conflict:
            e.status === "contradiction" || e.conflict_type === "metric_contradiction"
              ? "yes"
              : "no",
          raw: e,
        },
      })),
    ];

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      minZoom: 0.15,
      maxZoom: 3.5,
      wheelSensitivity: 0.22,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            label: "data(label)",
            color: textColor,
            "font-family": "Inter, sans-serif",
            "font-size": compact ? "9.5px" : "10.5px",
            "font-weight": 500,
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-outline-width": 2.5,
            "text-outline-color": haloColor,
            width: "data(size)",
            height: "data(size)",
            "border-width": 2,
            "border-color": isDark ? "#2d2a26" : "#ffffff",
            "transition-property": "border-width, border-color, opacity",
            "transition-duration": 150,
          },
        },
        {
          selector: "node[node_type = 'Paper']",
          style: { shape: "round-rectangle" },
        },
        {
          selector: "node[node_type = 'Dataset']",
          style: { shape: "diamond" },
        },
        {
          selector: "node[node_type = 'Metric']",
          style: { shape: "hexagon" },
        },
        {
          selector: "node:selected, node.hovered",
          style: {
            "border-width": 4,
            "border-color": isDark ? "#eceae3" : "#1f1e1d",
            "z-index": 30,
          },
        },
        {
          selector: "edge",
          style: {
            width: compact ? 1.5 : 1.9,
            "curve-style": "bezier",
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.85,
            // Hide edge labels by default to prevent visual clutter
            label: "",
            "font-family": "JetBrains Mono, monospace",
            "font-size": "9px",
            color: textColor,
            "text-background-color": edgeLabelBg,
            "text-background-opacity": 0.96,
            "text-background-padding": "3px",
            "text-background-shape": "roundrectangle",
            "text-border-width": 1,
            "text-border-color": edgeLabelBorder,
            "text-border-opacity": 0.9,
            "line-color": verifiedColor,
            "target-arrow-color": verifiedColor,
            opacity: 0.72,
          },
        },
        {
          selector: "edge[status = 'pending']",
          style: {
            "line-color": pendingColor,
            "target-arrow-color": pendingColor,
            "line-style": "dashed",
            "line-dash-pattern": [6, 4],
            opacity: 0.86,
          },
        },
        {
          selector: "edge[status = 'flagged'], edge[status = 'contradiction']",
          style: {
            "line-color": flaggedColor,
            "target-arrow-color": flaggedColor,
            "line-style": "dashed",
            "line-dash-pattern": [7, 4],
            width: 2.7,
            opacity: 0.98,
          },
        },
        {
          selector: "edge:selected, edge.hovered",
          style: {
            label: "data(label)",
            width: 3.6,
            opacity: 1,
            "z-index": 25,
          },
        },
      ],
      layout: buildLayoutOptions(nodes.length, compact),
    });

    cy.on("tap", "edge", (evt) => {
      const raw = evt.target.data("raw") as GraphEdge;
      edgeCbRef.current?.(raw);
    });
    cy.on("tap", "node", (evt) => {
      const raw = evt.target.data("raw") as GraphNode;
      nodeCbRef.current?.(raw);
    });

    cy.on("mouseover", "node", (evt) => {
      evt.target.addClass("hovered");
      const raw = evt.target.data("raw") as GraphNode;
      const pos = evt.renderedPosition || { x: 20, y: 20 };
      setTooltip({
        x: pos.x,
        y: pos.y,
        badge: raw.node_type,
        badgeColor: NODE_TYPE_COLORS[raw.node_type] || "#7f7b72",
        title: raw.label,
        subtitle:
          raw.aliases && raw.aliases.length > 0
            ? `Aliases: ${raw.aliases.slice(0, 3).join(", ")}`
            : `${raw.degree ?? 0} connection(s)`,
      });
    });

    cy.on("mouseout", "node", (evt) => {
      evt.target.removeClass("hovered");
      setTooltip(null);
    });

    cy.on("mouseover", "edge", (evt) => {
      evt.target.addClass("hovered");
      const raw = evt.target.data("raw") as GraphEdge;
      const pos = evt.renderedPosition || { x: 20, y: 20 };
      const isConflict = raw.status === "contradiction" || raw.status === "flagged";
      setTooltip({
        x: pos.x,
        y: pos.y,
        badge:
          raw.status === "contradiction"
            ? "Contradiction"
            : raw.status === "flagged"
              ? "Flagged"
              : raw.status === "pending"
                ? "Pending"
                : "Verified",
        badgeColor: isConflict
          ? "#b83a3a"
          : raw.status === "pending"
            ? "#b27814"
            : "#2b7a53",
        title: `${raw.source_label || raw.source_id} —[${raw.predicate}]→ ${raw.target_label || raw.target_id}`,
        subtitle: raw.metric_value
          ? `Value: ${raw.metric_value}${raw.metric_unit || ""} · ${Math.round(raw.confidence * 100)}% conf`
          : `${Math.round(raw.confidence * 100)}% confidence`,
      });
    });

    cy.on("mouseout", "edge", (evt) => {
      evt.target.removeClass("hovered");
      setTooltip(null);
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [nodes, edges, theme, compact]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().unselect();
    if (selectedEdgeId) {
      const el = cy.getElementById(selectedEdgeId);
      if (el.length) el.select();
    } else if (selectedNodeId) {
      const el = cy.getElementById(selectedNodeId);
      if (el.length) el.select();
    }
  }, [selectedEdgeId, selectedNodeId]);

  const handleZoomIn = () => cyRef.current?.zoom(cyRef.current.zoom() * 1.25);
  const handleZoomOut = () => cyRef.current?.zoom(cyRef.current.zoom() * 0.8);
  const handleFit = useCallback(() => {
    cyRef.current?.fit(undefined, compact ? 30 : 48);
  }, [compact]);
  const handleResetLayout = useCallback(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const layout = cy.layout(buildLayoutOptions(cy.nodes().length, compact));
    layout.run();
    cy.fit(undefined, compact ? 30 : 48);
  }, [compact]);

  return (
    <div className="relative w-full overflow-hidden" style={{ height }}>
      <div ref={containerRef} className="w-full h-full" />

      {/* Full-label Hover Tooltip */}
      {tooltip && (
        <div
          className="absolute z-20 pointer-events-none px-3 py-2 rounded-xl border shadow-md max-w-[280px]"
          style={{
            left: Math.min(tooltip.x + 14, (containerRef.current?.clientWidth || 600) - 295),
            top: Math.max(12, tooltip.y - 12),
            background: "var(--surface)",
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          <span
            className="inline-block text-[9.5px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded text-white mb-1"
            style={{ background: tooltip.badgeColor }}
          >
            {tooltip.badge}
          </span>
          <div className="text-xs font-medium leading-snug break-words">{tooltip.title}</div>
          {tooltip.subtitle && (
            <div className="text-[10.5px] mt-0.5" style={{ color: "var(--text-muted)" }}>
              {tooltip.subtitle}
            </div>
          )}
        </div>
      )}

      {nodes.length === 0 && (
        <div
          className="absolute inset-0 flex flex-col items-center justify-center text-center p-6 pointer-events-none"
          style={{ color: "var(--text-muted)" }}
        >
          <p className="font-serif text-lg mb-1" style={{ color: "var(--text-secondary)" }}>
            No matching graph elements
          </p>
          <p className="text-xs max-w-xs">
            Adjust filters, lower the confidence threshold, or load papers from Import Papers.
          </p>
        </div>
      )}

      {/* Floating Canvas Toolbar: Zoom, Fit to Screen, Reset Layout */}
      <div
        className="absolute bottom-3 right-3 flex items-center gap-1 p-1 rounded-xl border shadow-sm"
        style={{
          background: "color-mix(in srgb, var(--surface) 94%, transparent)",
          borderColor: "var(--border)",
        }}
      >
        <button
          type="button"
          onClick={handleZoomOut}
          title="Zoom out"
          className="w-7 h-7 rounded-lg flex items-center justify-center cursor-pointer hover:opacity-80"
          style={{ color: "var(--text-secondary)" }}
        >
          <ZoomOut className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          onClick={handleZoomIn}
          title="Zoom in"
          className="w-7 h-7 rounded-lg flex items-center justify-center cursor-pointer hover:opacity-80"
          style={{ color: "var(--text-secondary)" }}
        >
          <ZoomIn className="w-3.5 h-3.5" />
        </button>
        <div className="w-px h-4 mx-0.5" style={{ background: "var(--border)" }} />
        <button
          type="button"
          onClick={handleFit}
          title="Fit to screen"
          className="px-2 h-7 rounded-lg flex items-center gap-1 text-[11px] font-medium cursor-pointer hover:opacity-80"
          style={{ color: "var(--text-secondary)" }}
        >
          <Maximize2 className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Fit</span>
        </button>
        <button
          type="button"
          onClick={handleResetLayout}
          title="Reset layout"
          className="px-2 h-7 rounded-lg flex items-center gap-1 text-[11px] font-medium cursor-pointer hover:opacity-80"
          style={{ color: "var(--text-secondary)" }}
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Reset Layout</span>
        </button>
      </div>
    </div>
  );
};
