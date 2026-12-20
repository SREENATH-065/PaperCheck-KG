import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  FileUp,
  GitMerge,
  Loader2,
  Network,
  Plus,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import { PipelineProgress } from "../components/PipelineProgress";
import { useApp } from "../context/AppContext";
import {
  NODE_TYPE_COLORS,
  NODE_TYPES,
  type ArxivSearchResult,
  type PaperRecord,
  type PipelineState,
} from "../types";

const INITIAL_PIPELINE: PipelineState = {
  running: false,
  job_id: null,
  stage: "idle",
  stage_index: -1,
  progress_pct: 0,
  message: "Ready to import papers from PDF, arXiv search, or the demo collection.",
  stages: [
    { key: "parsing", label: "Reading Papers", status: "pending" },
    { key: "extracting", label: "Extracting Facts", status: "pending" },
    { key: "deduplicating", label: "Merging Duplicates", status: "pending" },
    { key: "verifying", label: "Checking Evidence", status: "pending" },
    { key: "saving", label: "Saving to Graph", status: "pending" },
  ],
  summary: null,
  error: null,
};

export const UploadPage: React.FC = () => {
  const { kpis, refreshGlobal, setKpisFromResponse, notify } = useApp();
  const [pipeline, setPipeline] = useState<PipelineState>(INITIAL_PIPELINE);
  const [recentPapers, setRecentPapers] = useState<PaperRecord[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [arxivQuery, setArxivQuery] = useState("");
  const [arxivSearching, setArxivSearching] = useState(false);
  const [arxivResults, setArxivResults] = useState<ArxivSearchResult[]>([]);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const streamRef = useRef<EventSource | null>(null);

  const loadSummary = useCallback(async () => {
    try {
      const data = await api.getDashboardSummary();
      setKpisFromResponse(data.kpis);
      setPipeline(data.pipeline);
      setRecentPapers(data.recent_papers);
    } catch {
      // handled by context
    }
  }, [setKpisFromResponse]);

  useEffect(() => {
    loadSummary();
    return () => {
      streamRef.current?.close();
    };
  }, [loadSummary]);

  const subscribeStream = () => {
    streamRef.current?.close();
    const es = new EventSource("/api/pipeline/stream");
    es.onmessage = (evt) => {
      try {
        const next = JSON.parse(evt.data) as PipelineState;
        setPipeline(next);
        if (!next.running && next.progress_pct === 100) {
          es.close();
          loadSummary();
          refreshGlobal();
          notify("Knowledge Graph pipeline completed successfully.", "success");
        }
        if (next.error) {
          es.close();
          notify(next.error, "error");
        }
      } catch {
        // ignore parse glitch
      }
    };
    es.onerror = () => {
      es.close();
      setTimeout(loadSummary, 500);
    };
    streamRef.current = es;
  };

  const handleLoadDemo = async () => {
    try {
      setUploading(true);
      const res = await api.loadDemoDataset(true);
      setPipeline(res.pipeline);
      subscribeStream();
      notify("Started loading 60 cached arXiv abstracts…", "info");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to start demo pipeline", "error");
    } finally {
      setUploading(false);
    }
  };

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);
    try {
      setUploading(true);
      const res = await api.uploadPdfs(files);
      setPipeline(res.pipeline);
      subscribeStream();
      notify(`Processing ${files.length} uploaded file(s)…`, "info");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Upload failed", "error");
    } finally {
      setUploading(false);
    }
  };

  const handleArxivSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (arxivQuery.trim().length < 2) return;
    try {
      setArxivSearching(true);
      const res = await api.searchArxiv(arxivQuery.trim(), 6);
      setArxivResults(res.results);
      if (res.results.length === 0) {
        notify("No matching papers found on arXiv.", "info");
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : "arXiv search failed", "error");
    } finally {
      setArxivSearching(false);
    }
  };

  const handleImportArxiv = async (papers: ArxivSearchResult[]) => {
    try {
      setUploading(true);
      const res = await api.importArxivPapers(papers);
      setPipeline(res.pipeline);
      subscribeStream();
      notify(`Importing ${papers.length} paper(s) from arXiv…`, "info");
      setArxivResults((prev) => prev.filter((p) => !papers.some((imp) => imp.arxiv_id === p.arxiv_id)));
    } catch (err) {
      notify(err instanceof Error ? err.message : "Import failed", "error");
    } finally {
      setUploading(false);
    }
  };

  const handleReset = async () => {
    if (!window.confirm("Clear all papers, nodes, edges, and merge logs from the Knowledge Graph?")) return;
    try {
      const res = await api.resetGraph();
      setKpisFromResponse(res.kpis);
      setRecentPapers([]);
      setPipeline(INITIAL_PIPELINE);
      refreshGlobal();
      notify("Knowledge Graph cleared.", "info");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Reset failed", "error");
    }
  };

  return (
    <div className="max-w-[1320px] mx-auto px-4 lg:px-8 py-8 space-y-7">
      {/* Editorial Hero */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div className="space-y-1.5 max-w-2xl">
          <p
            className="text-[11px] font-semibold uppercase tracking-[0.14em]"
            style={{ color: "var(--accent)" }}
          >
            Research Knowledge Graph Construction & Verification
          </p>
          <h1 className="font-serif text-[34px] lg:text-[40px] leading-[1.12] font-normal tracking-tight">
            Turn research papers into a <em>verified</em> graph of facts.
          </h1>
          <p className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            Upload PDFs, search arXiv live, or load our 60-paper demo collection. Every extracted claim is schema-verified, deduplicated automatically, grounded to an exact quote, and checked for cross-paper disagreements.
          </p>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <Link to="/graph" className="btn-secondary px-4 py-2.5 text-sm inline-flex items-center gap-2">
            <Network className="w-4 h-4" />
            Explore Graph
          </Link>
          <Link to="/review" className="btn-primary px-4 py-2.5 text-sm inline-flex items-center gap-2">
            Review Flagged ({kpis.flagged})
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </div>

      {/* Upload Dropzone + Quick Demo Card */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            handleFiles(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          className="lg:col-span-2 card p-8 flex flex-col items-center justify-center text-center cursor-pointer transition-all"
          style={{
            borderStyle: "dashed",
            borderWidth: "1.5px",
            borderColor: dragging ? "var(--accent)" : "var(--border-strong)",
            background: dragging ? "var(--accent-soft)" : "var(--surface)",
          }}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.txt,.md"
            className="hidden"
            onChange={(e) => handleFiles(e.target.files)}
          />
          <div
            className="w-12 h-12 rounded-2xl flex items-center justify-center mb-3.5"
            style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
          >
            <FileUp className="w-6 h-6" />
          </div>
          <h2 className="font-serif text-[21px] font-medium mb-1">
            Drop research paper PDFs here
          </h2>
          <p className="text-xs max-w-md mb-4" style={{ color: "var(--text-secondary)" }}>
            Automatically extracts methods, datasets, benchmark scores, and authors — each linked to its exact verbatim quote. Supports PDF, TXT, and MD.
          </p>
          <span className="btn-secondary px-4 py-2 text-xs font-medium">
            {uploading ? "Starting pipeline…" : "Browse local files"}
          </span>
        </div>

        {/* One-Click Cached Dataset Card */}
        <div className="card p-6 flex flex-col justify-between gap-5">
          <div className="space-y-2.5">
            <div
              className="w-10 h-10 rounded-xl flex items-center justify-center"
              style={{ background: "var(--verified-soft)", color: "var(--verified)" }}
            >
              <Sparkles className="w-5 h-5" />
            </div>
            <h2 className="font-serif text-[21px] font-medium">Quick-Start Demo Dataset</h2>
            <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              Load <strong>60 cached arXiv abstracts</strong> spanning GraphRAG, RAG, LLMs, Reasoning, LoRA, DPO, and Vision — pre-seeded with entity aliases and real cross-paper metric contradictions for instant verification demos.
            </p>
          </div>
          <div className="space-y-2">
            <button
              onClick={handleLoadDemo}
              disabled={pipeline.running || uploading}
              className="btn-primary w-full py-2.5 text-sm inline-flex items-center justify-center gap-2 cursor-pointer"
            >
              <Sparkles className="w-4 h-4" />
              {pipeline.running ? "Running Pipeline…" : "Load 60 arXiv Abstracts"}
            </button>
            <button
              onClick={handleReset}
              disabled={pipeline.running}
              className="w-full py-1.5 text-[11px] flex items-center justify-center gap-1 cursor-pointer opacity-70 hover:opacity-100"
              style={{ color: "var(--text-muted)" }}
            >
              <Trash2 className="w-3 h-3" />
              Clear current graph
            </button>
          </div>
        </div>
      </div>

      {/* Live arXiv Search & URL Import */}
      <div className="card p-5 lg:p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="font-serif text-[20px] font-medium">Search or Paste an arXiv Paper</h2>
            <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Type any topic (e.g. <em>GraphRAG</em>, <em>speculative decoding</em>) or paste an arXiv URL/ID to import papers in one click.
            </p>
          </div>
          {arxivResults.length > 1 && (
            <button
              onClick={() => handleImportArxiv(arxivResults)}
              disabled={pipeline.running || uploading}
              className="btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5 cursor-pointer shrink-0"
            >
              <Plus className="w-3.5 h-3.5" />
              Import all ({arxivResults.length})
            </button>
          )}
        </div>

        <form onSubmit={handleArxivSearch} className="flex flex-col sm:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search
              className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--text-muted)" }}
            />
            <input
              value={arxivQuery}
              onChange={(e) => setArxivQuery(e.target.value)}
              placeholder="Search arXiv topic or paste https://arxiv.org/abs/2404.16130"
              className="input-editorial w-full pl-9 pr-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={arxivSearching || arxivQuery.trim().length < 2}
            className="btn-primary px-5 py-2 text-sm inline-flex items-center justify-center gap-2 shrink-0 cursor-pointer"
          >
            {arxivSearching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
            Search arXiv
          </button>
        </form>

        {arxivResults.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
            {arxivResults.map((p) => (
              <div
                key={p.arxiv_id}
                className="p-3.5 rounded-xl border flex flex-col justify-between gap-2.5"
                style={{ background: "var(--bg)", borderColor: "var(--border)" }}
              >
                <div className="space-y-1">
                  <div className="flex items-start justify-between gap-2">
                    <a
                      href={p.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-sm font-medium leading-snug hover:underline line-clamp-2"
                    >
                      {p.title}
                    </a>
                    <span className="font-mono text-[10px] px-1.5 py-0.5 rounded border shrink-0" style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
                      {p.year}
                    </span>
                  </div>
                  <p className="text-[11px] truncate" style={{ color: "var(--text-muted)" }}>
                    {p.authors.slice(0, 3).join(", ")}
                    {p.authors.length > 3 ? " et al." : ""}
                  </p>
                  <p className="text-xs line-clamp-2 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                    {p.abstract}
                  </p>
                </div>
                <button
                  onClick={() => handleImportArxiv([p])}
                  disabled={pipeline.running || uploading}
                  className="btn-secondary w-full py-1.5 text-xs inline-flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" style={{ color: "var(--accent)" }} />
                  Add to Knowledge Graph
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Live 5-Stage Progress Bar */}
      <PipelineProgress pipeline={pipeline} />

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>Papers Indexed</span>
            <BookOpen className="w-4 h-4" style={{ color: "var(--node-paper)" }} />
          </div>
          <div className="font-serif text-[32px] leading-none font-medium">{kpis.papers}</div>
          <p className="text-[11px] mt-1.5" style={{ color: "var(--text-secondary)" }}>
            {kpis.nodes} canonical graph nodes
          </p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>Verified Precision</span>
            <CheckCircle2 className="w-4 h-4" style={{ color: "var(--verified)" }} />
          </div>
          <div className="font-serif text-[32px] leading-none font-medium" style={{ color: "var(--verified)" }}>
            {kpis.verified_pct}%
          </div>
          <p className="text-[11px] mt-1.5" style={{ color: "var(--text-secondary)" }}>
            {kpis.verified} verified of {kpis.triples} triples
          </p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>Flagged / Conflicts</span>
            <AlertTriangle className="w-4 h-4" style={{ color: "var(--flagged)" }} />
          </div>
          <div className="font-serif text-[32px] leading-none font-medium" style={{ color: "var(--flagged)" }}>
            {kpis.flagged}
          </div>
          <p className="text-[11px] mt-1.5" style={{ color: "var(--text-secondary)" }}>
            {kpis.contradictions} contradictions · {kpis.low_confidence} low-conf
          </p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>Aliases Merged</span>
            <GitMerge className="w-4 h-4" style={{ color: "var(--accent)" }} />
          </div>
          <div className="font-serif text-[32px] leading-none font-medium">{kpis.merges}</div>
          <p className="text-[11px] mt-1.5" style={{ color: "var(--text-secondary)" }}>
            {kpis.confirmed_merges} auto-confirmed deduplications
          </p>
        </div>
      </div>

      {/* Ontology Distribution & Recent Papers */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="card p-5 space-y-4">
          <h3 className="font-serif text-[18px] font-medium">Ontology Distribution</h3>
          <div className="space-y-3">
            {NODE_TYPES.map((nt) => {
              const cnt = kpis.node_breakdown[nt] || 0;
              const pct = kpis.nodes > 0 ? Math.round((cnt / kpis.nodes) * 100) : 0;
              return (
                <div key={nt} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-2 font-medium">
                      <span
                        className="w-2.5 h-2.5 rounded-full"
                        style={{ background: NODE_TYPE_COLORS[nt] }}
                      />
                      {nt}
                    </span>
                    <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {cnt} ({pct}%)
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "var(--bg-subtle)" }}>
                    <div
                      className="h-full rounded-full transition-all"
                      style={{ width: `${pct}%`, background: NODE_TYPE_COLORS[nt] }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="lg:col-span-2 card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-serif text-[18px] font-medium">Recently Indexed Papers</h3>
            <span className="text-xs font-mono" style={{ color: "var(--text-muted)" }}>
              Showing {recentPapers.length} of {kpis.papers}
            </span>
          </div>

          {recentPapers.length === 0 ? (
            <p className="text-xs py-8 text-center" style={{ color: "var(--text-muted)" }}>
              No papers indexed yet. Load the 60-paper demo dataset or drop PDFs above.
            </p>
          ) : (
            <div className="divide-y" style={{ borderColor: "var(--border)" }}>
              {recentPapers.slice(0, 8).map((p) => (
                <div
                  key={p.id}
                  className="py-2.5 flex items-start justify-between gap-4"
                  style={{ borderColor: "var(--border)" }}
                >
                  <div className="min-w-0">
                    <a
                      href={p.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-sm font-medium hover:underline line-clamp-1"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {p.title}
                    </a>
                    <p className="text-[11px] truncate mt-0.5" style={{ color: "var(--text-muted)" }}>
                      {p.authors.slice(0, 3).join(", ")}
                      {p.authors.length > 3 ? " et al." : ""} · {p.venue} ({p.year})
                    </p>
                  </div>
                  <span
                    className="font-mono text-[10px] px-2 py-0.5 rounded-md border shrink-0"
                    style={{
                      background: "var(--bg)",
                      borderColor: "var(--border)",
                      color: "var(--text-secondary)",
                    }}
                  >
                    {p.arxiv_id}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
