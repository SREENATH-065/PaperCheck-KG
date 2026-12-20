export type NodeType = "Paper" | "Author" | "Method" | "Dataset" | "Metric";

export type EdgeType =
  | "authored_by"
  | "uses_method"
  | "evaluates_on"
  | "reports_metric"
  | "cites"
  | "improves_on";

export type TrustStatus = "verified" | "pending" | "flagged" | "contradiction" | "rejected";

export interface StorageStatus {
  mode: "neo4j" | "sqlite";
  neo4j_connected: boolean;
  neo4j_uri: string | null;
  neo4j_error: string | null;
  sqlite_path: string;
  label: string;
}

export interface KPIs {
  papers: number;
  nodes: number;
  triples: number;
  verified: number;
  pending: number;
  flagged: number;
  contradictions: number;
  low_confidence: number;
  merges: number;
  confirmed_merges: number;
  verified_pct: number;
  node_breakdown: Record<string, number>;
  edge_breakdown: Record<string, number>;
  storage?: StorageStatus;
}

export interface PaperRecord {
  id: string;
  arxiv_id: string;
  title: string;
  abstract: string;
  authors: string[];
  year: number;
  venue: string;
  category: string;
  url: string;
  source: string;
  pdf_filename?: string | null;
  ingested_at: string;
}

export interface GraphNode {
  id: string;
  label: string;
  node_type: NodeType;
  canonical_key: string;
  aliases: string[];
  properties: Record<string, unknown>;
  degree?: number;
}

export interface GraphEdge {
  id: string;
  source_id: string;
  target_id: string;
  source_label?: string;
  source_type?: NodeType;
  target_label?: string;
  target_type?: NodeType;
  predicate: EdgeType;
  confidence: number;
  source_snippet: string;
  paper_id: string;
  paper_title: string;
  paper_url: string;
  paper_year?: number | null;
  status: TrustStatus;
  metric_value?: string | null;
  metric_unit?: string | null;
  dataset_context?: string | null;
  method_context?: string | null;
  flag_reason?: string | null;
  conflict_type?: string | null;
  conflict_with_edge_id?: string | null;
  reviewed_by?: string | null;
  updated_at: string;
  conflict_edge?: GraphEdge | null;
}

export interface EntityMergeRecord {
  id: string;
  node_type: NodeType;
  alias_label: string;
  canonical_label: string;
  alias_node_id: string;
  canonical_node_id: string;
  similarity_score: number;
  method: string;
  status: "proposed" | "confirmed" | "rejected";
  reason: string;
  created_at: string;
}

export interface ContradictionPair {
  pair_id: string;
  method: string;
  dataset: string;
  metric: string;
  paper_a: GraphEdge;
  paper_b: GraphEdge;
}

export interface ActivityEvent {
  id: string;
  category: string;
  message: string;
  severity: "info" | "success" | "warning" | "error";
  created_at: string;
}

export interface PipelineStage {
  key: string;
  label: string;
  status: "pending" | "active" | "done";
}

export interface PipelineState {
  running: boolean;
  job_id: string | null;
  stage: string;
  stage_index: number;
  progress_pct: number;
  message: string;
  stages: PipelineStage[];
  summary: Record<string, unknown> | null;
  error: string | null;
}

export interface PresetQuery {
  id: string;
  title: string;
  description: string;
  cypher: string;
}

export interface QueryResult {
  cypher: string;
  rows: Record<string, unknown>[];
  nodes: GraphNode[];
  edges: GraphEdge[];
  execution_mode: string;
  summary: string;
  answer?: string;
}

export interface ArxivSearchResult {
  arxiv_id: string;
  title: string;
  abstract: string;
  authors: string[];
  year: number;
  venue: string;
  category: string;
  url: string;
}

export interface AppSettingsPublic {
  neo4j_uri: string;
  neo4j_username: string;
  neo4j_password_set: boolean;
  neo4j_database: string;
  groq_api_key_set: boolean;
  groq_model: string;
  dedup_similarity_threshold: number;
  confidence_threshold: number;
  embedding_model: string;
}

export const NODE_TYPE_COLORS: Record<NodeType, string> = {
  Paper: "#5c6f82",
  Author: "#8b6a94",
  Method: "#c15f3c",
  Dataset: "#2b7a53",
  Metric: "#b27814",
};

export const NODE_TYPES: NodeType[] = [
  "Paper",
  "Author",
  "Method",
  "Dataset",
  "Metric",
];

export const EDGE_TYPES: EdgeType[] = [
  "authored_by",
  "uses_method",
  "evaluates_on",
  "reports_metric",
  "cites",
  "improves_on",
];
