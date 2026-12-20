"""5-stage ingestion pipeline with live progress tracking for SSE streaming."""

from __future__ import annotations

import asyncio
import json
import threading
import uuid
from pathlib import Path
from typing import Any

from app.config import PAPERS_JSON_PATH
from app.db import repo
from app.schemas import (
    GraphEdge,
    GraphNode,
    PaperRecord,
    canonical_key,
    make_edge_id,
    make_node_id,
    normalize_label,
)
from app.services.deduplicator import deduplicate_nodes
from app.services.extractor import extract_triples_for_paper
from app.services.pdf_parser import parse_pdf_to_paper_record
from app.services.verifier import verify_and_flag_edges

PIPELINE_STAGES = [
    ("parsing", "Reading Papers"),
    ("extracting", "Extracting Facts"),
    ("deduplicating", "Merging Duplicates"),
    ("verifying", "Checking Evidence"),
    ("saving", "Saving to Graph"),
]


class PipelineStatusManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state: dict[str, Any] = {
            "running": False,
            "job_id": None,
            "stage": "idle",
            "stage_index": -1,
            "progress_pct": 0,
            "message": "Ready to ingest arXiv dataset or PDF papers.",
            "stages": [
                {"key": k, "label": label, "status": "pending"}
                for k, label in PIPELINE_STAGES
            ],
            "summary": None,
            "error": None,
        }

    def start(self, message: str) -> str:
        job_id = uuid.uuid4().hex[:8]
        with self._lock:
            self.state = {
                "running": True,
                "job_id": job_id,
                "stage": "parsing",
                "stage_index": 0,
                "progress_pct": 4,
                "message": message,
                "stages": [
                    {"key": k, "label": label, "status": "active" if i == 0 else "pending"}
                    for i, (k, label) in enumerate(PIPELINE_STAGES)
                ],
                "summary": None,
                "error": None,
            }
        return job_id

    def update(self, stage_key: str, progress_pct: int, message: str) -> None:
        with self._lock:
            idx = next((i for i, (k, _) in enumerate(PIPELINE_STAGES) if k == stage_key), 0)
            self.state["stage"] = stage_key
            self.state["stage_index"] = idx
            self.state["progress_pct"] = progress_pct
            self.state["message"] = message
            for i, s in enumerate(self.state["stages"]):
                if i < idx:
                    s["status"] = "done"
                elif i == idx:
                    s["status"] = "active"
                else:
                    s["status"] = "pending"

    def finish(self, summary: dict[str, Any], message: str) -> None:
        with self._lock:
            self.state["running"] = False
            self.state["stage"] = "done"
            self.state["stage_index"] = len(PIPELINE_STAGES)
            self.state["progress_pct"] = 100
            self.state["message"] = message
            self.state["summary"] = summary
            for s in self.state["stages"]:
                s["status"] = "done"

    def fail(self, error: str) -> None:
        with self._lock:
            self.state["running"] = False
            self.state["error"] = error
            self.state["message"] = f"Pipeline error: {error}"

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self.state))


pipeline_status = PipelineStatusManager()


async def _run_core_pipeline(
    incoming_papers: list[tuple[PaperRecord, list[dict[str, Any]] | None]],
    reset_existing: bool = False,
) -> dict[str, Any]:
    try:
        if reset_existing:
            repo.clear_all()

        # Load existing graph to merge idempotently
        node_map: dict[str, GraphNode] = {n.id: n for n in repo.sqlite.list_nodes()}
        paper_map: dict[str, PaperRecord] = {p.id: p for p in repo.sqlite.list_papers()}
        edge_map: dict[str, GraphEdge] = {e.id: e for e in repo.sqlite.list_edges()}

        # Stage 1: Parsing
        pipeline_status.update(
            "parsing", 12, f"Parsed {len(incoming_papers)} research documents into normalized records."
        )
        await asyncio.sleep(0.25)

        for p, _ in incoming_papers:
            paper_map[p.id] = p
            node_map.setdefault(
                p.id,
                GraphNode(
                    id=p.id,
                    label=p.title,
                    node_type="Paper",
                    canonical_key=canonical_key("Paper", p.title),
                    aliases=[p.arxiv_id] if p.arxiv_id else [],
                    properties={
                        "arxiv_id": p.arxiv_id,
                        "year": p.year,
                        "venue": p.venue,
                        "category": p.category,
                        "url": p.url,
                        "abstract": p.abstract[:360],
                    },
                ),
            )

        # Stage 2: Extracting Triples (Pydantic validated)
        total = max(1, len(incoming_papers))
        extracted_count = 0
        engines_used: set[str] = set()
        raw_edges: list[tuple[GraphNode, GraphNode, dict[str, Any]]] = []

        for idx, (paper, cached_triples) in enumerate(incoming_papers):
            triples, engine = extract_triples_for_paper(paper, cached_triples)
            engines_used.add(engine)
            extracted_count += len(triples)

            for tr in triples:
                s_label = normalize_label(tr.subject_label)
                o_label = normalize_label(tr.object_label)
                # Guarantee strictly 1 Paper node per uploaded paper for non-citation subject triples
                if tr.subject_type == "Paper" and tr.predicate != "cites":
                    s_id = paper.id
                    s_label = paper.title
                else:
                    s_id = (
                        paper.id
                        if (tr.subject_type == "Paper" and s_label.lower() == paper.title.lower())
                        else make_node_id(tr.subject_type, s_label)
                    )
                if tr.object_type == "Paper" and o_label.lower() == paper.title.lower():
                    o_id = paper.id
                else:
                    o_id = make_node_id(tr.object_type, o_label)

                s_node = node_map.get(s_id)
                if not s_node:
                    s_node = GraphNode(
                        id=s_id,
                        label=s_label,
                        node_type=tr.subject_type,
                        canonical_key=canonical_key(tr.subject_type, s_label),
                    )
                    node_map[s_id] = s_node
                o_node = node_map.get(o_id)
                if not o_node:
                    o_node = GraphNode(
                        id=o_id,
                        label=o_label,
                        node_type=tr.object_type,
                        canonical_key=canonical_key(tr.object_type, o_label),
                    )
                    node_map[o_id] = o_node

                raw_edges.append(
                    (
                        s_node,
                        o_node,
                        {
                            "predicate": tr.predicate,
                            "confidence": tr.confidence,
                            "source_snippet": tr.source_snippet,
                            "paper_id": paper.id,
                            "paper_title": paper.title,
                            "paper_url": paper.url,
                            "paper_year": paper.year,
                            "metric_value": tr.metric_value,
                            "metric_unit": tr.metric_unit,
                            "dataset_context": tr.dataset_context,
                            "method_context": tr.method_context,
                        },
                    )
                )

            if idx % 10 == 0 or idx == total - 1:
                pct = 20 + int(((idx + 1) / total) * 28)
                pipeline_status.update(
                    "extracting",
                    pct,
                    f"Extracted {extracted_count} Pydantic-validated triples ({idx + 1}/{total} papers).",
                )
                await asyncio.sleep(0.05)

        # Stage 3: Deduplicating Entities
        pipeline_status.update(
            "deduplicating",
            56,
            "Computing entity similarity clusters and resolving aliases...",
        )
        await asyncio.sleep(0.25)

        deduped_nodes, redirects, merges, embed_engine = deduplicate_nodes(node_map)

        def resolve(nid: str) -> str:
            while nid in redirects:
                nid = redirects[nid]
            return nid

        # Rewrite existing edges + new edges to canonical node IDs
        for existing in list(edge_map.values()):
            existing.source_id = resolve(existing.source_id)
            existing.target_id = resolve(existing.target_id)

        for s_node, o_node, meta in raw_edges:
            src_id = resolve(s_node.id)
            dst_id = resolve(o_node.id)
            if src_id == dst_id:
                continue
            eid = make_edge_id(src_id, meta["predicate"], dst_id, meta["paper_id"], meta["metric_value"])
            if eid in edge_map:
                continue
            edge_map[eid] = GraphEdge(
                id=eid,
                source_id=src_id,
                target_id=dst_id,
                predicate=meta["predicate"],
                confidence=meta["confidence"],
                source_snippet=meta["source_snippet"],
                paper_id=meta["paper_id"],
                paper_title=meta["paper_title"],
                paper_url=meta["paper_url"],
                paper_year=meta["paper_year"],
                status="pending",
                metric_value=meta["metric_value"],
                metric_unit=meta["metric_unit"],
                dataset_context=meta["dataset_context"],
                method_context=meta["method_context"],
            )

        # Stage 4: Verifying & Flagging (snippet grounding, confidence, contradictions)
        pipeline_status.update(
            "verifying",
            76,
            "Running provenance grounding, confidence gating & cross-paper contradiction checks...",
        )
        await asyncio.sleep(0.25)

        all_edges = list(edge_map.values())
        verified_edges, contradictions, low_conf = verify_and_flag_edges(
            all_edges, deduped_nodes, paper_map
        )

        # Stage 5: Saving to Neo4j / SQLite
        pipeline_status.update(
            "saving",
            92,
            f"Persisting graph via idempotent MERGE ({repo.connection_status()['label']})...",
        )
        await asyncio.sleep(0.2)

        repo.save_bundle(
            papers=list(paper_map.values()),
            nodes=list(deduped_nodes.values()),
            edges=verified_edges,
            merges=merges,
        )

        # Log concise activity events for bottom ticker
        repo.log_activity(
            "ingest",
            f"Ingested {len(incoming_papers)} papers ({extracted_count} triples via {', '.join(sorted(engines_used))})",
            "success",
        )
        for m in merges[:6]:
            repo.log_activity(
                "dedup",
                f"Merged {m.node_type}: '{m.alias_label}' → '{m.canonical_label}' ({int(m.similarity_score * 100)}%)",
                "info",
            )
        if contradictions > 0:
            repo.log_activity(
                "contradiction",
                f"Flagged {contradictions} cross-paper metric contradiction pair(s) for human review",
                "warning",
            )
        if low_conf > 0:
            repo.log_activity(
                "verify",
                f"Flagged {low_conf} low-confidence or snippet-mismatch extraction(s)",
                "warning",
            )

        kpis = repo.get_kpis()
        summary = {
            "papers_processed": len(incoming_papers),
            "triples_extracted": extracted_count,
            "merges_found": len(merges),
            "contradictions_found": contradictions,
            "low_confidence_flagged": low_conf,
            "embedding_engine": embed_engine,
            "extraction_engines": sorted(engines_used),
            "storage_mode": repo.backend_mode,
            "kpis": kpis,
        }
        pipeline_status.finish(
            summary,
            f"Complete — {kpis['papers']} papers, {kpis['triples']} triples ({kpis['verified_pct']}% verified), {len(merges)} aliases merged.",
        )
        return summary
    except Exception as exc:
        pipeline_status.fail(str(exc))
        repo.log_activity("ingest", f"Pipeline failed: {exc}", "error")
        raise


async def run_demo_dataset_pipeline(reset_existing: bool = True) -> dict[str, Any]:
    pipeline_status.start("Loading cached arXiv dataset (papers.json)...")
    data = json.loads(PAPERS_JSON_PATH.read_text(encoding="utf-8"))
    items: list[tuple[PaperRecord, list[dict[str, Any]] | None]] = []
    for raw in data.get("papers", []):
        paper_id = make_node_id("Paper", raw["title"])
        paper = PaperRecord(
            id=paper_id,
            arxiv_id=raw.get("arxiv_id", ""),
            title=raw["title"],
            abstract=raw["abstract"],
            authors=raw.get("authors", []),
            year=raw.get("year", 2024),
            venue=raw.get("venue", "arXiv"),
            category=raw.get("category", "cs.CL"),
            url=raw.get("url", ""),
            source="arxiv_cache",
        )
        items.append((paper, raw.get("extracted_triples", [])))
    return await _run_core_pipeline(items, reset_existing=reset_existing)


async def run_pdf_upload_pipeline(saved_files: list[tuple[Path, str]]) -> dict[str, Any]:
    pipeline_status.start(f"Parsing {len(saved_files)} uploaded PDF file(s)...")
    items: list[tuple[PaperRecord, list[dict[str, Any]] | None]] = []
    for file_path, orig_name in saved_files:
        paper = parse_pdf_to_paper_record(file_path, orig_name)
        items.append((paper, None))
    return await _run_core_pipeline(items, reset_existing=False)


async def run_arxiv_import_pipeline(papers: list[PaperRecord]) -> dict[str, Any]:
    pipeline_status.start(f"Importing {len(papers)} live paper(s) from arXiv...")
    items: list[tuple[PaperRecord, list[dict[str, Any]] | None]] = [(p, None) for p in papers]
    return await _run_core_pipeline(items, reset_existing=False)
