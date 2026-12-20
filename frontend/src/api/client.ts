import type {
  ActivityEvent,
  AppSettingsPublic,
  ArxivSearchResult,
  ContradictionPair,
  EntityMergeRecord,
  GraphEdge,
  GraphNode,
  KPIs,
  PaperRecord,
  PipelineState,
  PresetQuery,
  QueryResult,
  StorageStatus,
} from "../types";

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: options?.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    let msg = text;
    try {
      const parsed = JSON.parse(text);
      msg = parsed.detail || parsed.message || text;
    } catch {
      // keep text
    }
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getDashboardSummary: () =>
    request<{
      kpis: KPIs;
      pipeline: PipelineState;
      activity: ActivityEvent[];
      recent_papers: PaperRecord[];
    }>("/api/dashboard/summary"),

  getActivity: (limit = 30) =>
    request<{ items: ActivityEvent[] }>(`/api/activity?limit=${limit}`),

  loadDemoDataset: (reset = true) =>
    request<{ started: boolean; pipeline: PipelineState }>(`/api/ingest/demo?reset=${reset}`, {
      method: "POST",
    }),

  uploadPdfs: (files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ started: boolean; files: string[]; pipeline: PipelineState }>(
      "/api/ingest/upload",
      { method: "POST", body: form }
    );
  },

  searchArxiv: (q: string, limit = 6) =>
    request<{ query: string; results: ArxivSearchResult[] }>(
      `/api/arxiv/search?q=${encodeURIComponent(q)}&limit=${limit}`
    ),

  importArxivPapers: (papers: ArxivSearchResult[]) =>
    request<{ started: boolean; count: number; pipeline: PipelineState }>(
      "/api/ingest/arxiv",
      { method: "POST", body: JSON.stringify({ papers }) }
    ),

  getPipelineStatus: () => request<PipelineState>("/api/pipeline/status"),

  resetGraph: () => request<{ ok: boolean; kpis: KPIs }>("/api/graph/reset", { method: "DELETE" }),

  getGraph: (params: {
    search?: string;
    node_types?: string[];
    predicates?: string[];
    statuses?: string[];
    min_confidence?: number;
    limit_nodes?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.node_types?.length) qs.set("node_types", params.node_types.join(","));
    if (params.predicates?.length) qs.set("predicates", params.predicates.join(","));
    if (params.statuses) qs.set("statuses", params.statuses.join(","));
    if (params.min_confidence !== undefined) qs.set("min_confidence", String(params.min_confidence));
    if (params.limit_nodes) qs.set("limit_nodes", String(params.limit_nodes));
    return request<{
      nodes: GraphNode[];
      edges: GraphEdge[];
      total_matching_nodes: number;
      total_matching_edges: number;
      truncated: boolean;
      kpis: KPIs;
    }>(`/api/graph?${qs.toString()}`);
  },

  getEdgeDetail: (edgeId: string) => request<GraphEdge>(`/api/graph/edges/${encodeURIComponent(edgeId)}`),

  getNodeDetail: (nodeId: string) =>
    request<{ node: GraphNode; edges: GraphEdge[] }>(
      `/api/graph/nodes/${encodeURIComponent(nodeId)}`
    ),

  getReviewQueue: (filterType = "all") =>
    request<{
      filter: string;
      counts: {
        all_flagged: number;
        contradictions: number;
        low_confidence: number;
        pending: number;
        merges: number;
      };
      flagged_items: GraphEdge[];
      contradiction_pairs: ContradictionPair[];
      low_confidence_items: GraphEdge[];
      pending_items: GraphEdge[];
      merges: EntityMergeRecord[];
      kpis: KPIs;
    }>(`/api/review/queue?filter_type=${encodeURIComponent(filterType)}`),

  reviewEdge: (
    edgeId: string,
    payload: {
      action: "approve" | "flag" | "reject" | "edit";
      note?: string;
      predicate?: string;
      confidence?: number;
      source_snippet?: string;
      metric_value?: string;
      metric_unit?: string;
      status?: string;
    }
  ) =>
    request<{ edge: GraphEdge; kpis: KPIs }>(
      `/api/review/edges/${encodeURIComponent(edgeId)}`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  reviewMerge: (mergeId: string, action: "confirm" | "reject") =>
    request<{ merge_id: string; status: string; kpis: KPIs }>(
      `/api/review/merges/${encodeURIComponent(mergeId)}`,
      { method: "POST", body: JSON.stringify({ action }) }
    ),

  getPresets: () => request<{ presets: PresetQuery[] }>("/api/query/presets"),

  runQuery: (payload: {
    query: string;
    mode: "natural_language" | "cypher" | "preset";
    preset_id?: string;
  }) => request<QueryResult>("/api/query/run", { method: "POST", body: JSON.stringify(payload) }),

  getSettings: () =>
    request<{
      settings: AppSettingsPublic;
      storage: StorageStatus;
      embedding_engine: string;
      llm_mode: string;
      schema_cypher: string;
    }>("/api/settings"),

  updateSettings: (payload: Record<string, unknown>) =>
    request<{ settings: AppSettingsPublic; storage: StorageStatus; message: string }>(
      "/api/settings",
      { method: "PUT", body: JSON.stringify(payload) }
    ),

  testNeo4j: () =>
    request<{ connected: boolean; message: string; storage: StorageStatus }>(
      "/api/settings/test-neo4j",
      { method: "POST" }
    ),
};
