"""Local SQLite graph store fallback for instant zero-setup demos."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from app.schemas import (
    ActivityEvent,
    EntityMergeRecord,
    GraphEdge,
    GraphNode,
    PaperRecord,
)


class SQLiteGraphStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS papers (
                    id TEXT PRIMARY KEY,
                    arxiv_id TEXT,
                    title TEXT NOT NULL,
                    abstract TEXT NOT NULL,
                    authors_json TEXT NOT NULL,
                    year INTEGER,
                    venue TEXT,
                    category TEXT,
                    url TEXT NOT NULL,
                    source TEXT NOT NULL,
                    pdf_filename TEXT,
                    ingested_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS nodes (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    node_type TEXT NOT NULL,
                    canonical_key TEXT NOT NULL,
                    aliases_json TEXT NOT NULL,
                    properties_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS edges (
                    id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    predicate TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source_snippet TEXT NOT NULL,
                    paper_id TEXT NOT NULL,
                    paper_title TEXT,
                    paper_url TEXT NOT NULL,
                    paper_year INTEGER,
                    status TEXT NOT NULL,
                    metric_value TEXT,
                    metric_unit TEXT,
                    dataset_context TEXT,
                    method_context TEXT,
                    flag_reason TEXT,
                    conflict_type TEXT,
                    conflict_with_edge_id TEXT,
                    reviewed_by TEXT,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (source_id) REFERENCES nodes(id),
                    FOREIGN KEY (target_id) REFERENCES nodes(id)
                );

                CREATE TABLE IF NOT EXISTS merges (
                    id TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    alias_label TEXT NOT NULL,
                    canonical_label TEXT NOT NULL,
                    alias_node_id TEXT NOT NULL,
                    canonical_node_id TEXT NOT NULL,
                    similarity_score REAL NOT NULL,
                    method TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_log (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(node_type);
                CREATE INDEX IF NOT EXISTS idx_edges_status ON edges(status);
                CREATE INDEX IF NOT EXISTS idx_edges_predicate ON edges(predicate);
                CREATE INDEX IF NOT EXISTS idx_edges_paper ON edges(paper_id);
                """
            )

    def clear_all(self) -> None:
        with self._lock, self._conn() as conn:
            conn.executescript(
                """
                DELETE FROM edges;
                DELETE FROM nodes;
                DELETE FROM papers;
                DELETE FROM merges;
                DELETE FROM activity_log;
                """
            )

    def upsert_papers(self, papers: list[PaperRecord]) -> None:
        with self._lock, self._conn() as conn:
            conn.executemany(
                """
                INSERT INTO papers (
                    id, arxiv_id, title, abstract, authors_json, year, venue,
                    category, url, source, pdf_filename, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    abstract = excluded.abstract,
                    authors_json = excluded.authors_json,
                    year = excluded.year,
                    venue = excluded.venue,
                    category = excluded.category,
                    url = excluded.url,
                    source = excluded.source,
                    pdf_filename = excluded.pdf_filename
                """,
                [
                    (
                        p.id,
                        p.arxiv_id,
                        p.title,
                        p.abstract,
                        json.dumps(p.authors),
                        p.year,
                        p.venue,
                        p.category,
                        p.url,
                        p.source,
                        p.pdf_filename,
                        p.ingested_at,
                    )
                    for p in papers
                ],
            )

    def upsert_nodes(self, nodes: list[GraphNode]) -> None:
        with self._lock, self._conn() as conn:
            for n in nodes:
                existing = conn.execute(
                    "SELECT aliases_json, properties_json FROM nodes WHERE id = ?", (n.id,)
                ).fetchone()
                aliases = set(n.aliases)
                props = dict(n.properties)
                if existing:
                    aliases.update(json.loads(existing["aliases_json"]))
                    old_props = json.loads(existing["properties_json"])
                    old_props.update(props)
                    props = old_props
                conn.execute(
                    """
                    INSERT INTO nodes (id, label, node_type, canonical_key, aliases_json, properties_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        label = excluded.label,
                        node_type = excluded.node_type,
                        canonical_key = excluded.canonical_key,
                        aliases_json = excluded.aliases_json,
                        properties_json = excluded.properties_json
                    """,
                    (
                        n.id,
                        n.label,
                        n.node_type,
                        n.canonical_key,
                        json.dumps(sorted(a for a in aliases if a)),
                        json.dumps(props),
                    ),
                )

    def upsert_edges(self, edges: list[GraphEdge]) -> None:
        with self._lock, self._conn() as conn:
            conn.executemany(
                """
                INSERT INTO edges (
                    id, source_id, target_id, predicate, confidence, source_snippet,
                    paper_id, paper_title, paper_url, paper_year, status,
                    metric_value, metric_unit, dataset_context, method_context,
                    flag_reason, conflict_type, conflict_with_edge_id, reviewed_by, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    confidence = excluded.confidence,
                    source_snippet = excluded.source_snippet,
                    status = excluded.status,
                    metric_value = excluded.metric_value,
                    metric_unit = excluded.metric_unit,
                    dataset_context = excluded.dataset_context,
                    method_context = excluded.method_context,
                    flag_reason = excluded.flag_reason,
                    conflict_type = excluded.conflict_type,
                    conflict_with_edge_id = excluded.conflict_with_edge_id,
                    reviewed_by = excluded.reviewed_by,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        e.id,
                        e.source_id,
                        e.target_id,
                        e.predicate,
                        e.confidence,
                        e.source_snippet,
                        e.paper_id,
                        e.paper_title,
                        e.paper_url,
                        e.paper_year,
                        e.status,
                        e.metric_value,
                        e.metric_unit,
                        e.dataset_context,
                        e.method_context,
                        e.flag_reason,
                        e.conflict_type,
                        e.conflict_with_edge_id,
                        e.reviewed_by,
                        e.updated_at,
                    )
                    for e in edges
                ],
            )

    def upsert_merges(self, merges: list[EntityMergeRecord]) -> None:
        with self._lock, self._conn() as conn:
            conn.executemany(
                """
                INSERT INTO merges (
                    id, node_type, alias_label, canonical_label, alias_node_id,
                    canonical_node_id, similarity_score, method, status, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    similarity_score = excluded.similarity_score,
                    reason = excluded.reason
                """,
                [
                    (
                        m.id,
                        m.node_type,
                        m.alias_label,
                        m.canonical_label,
                        m.alias_node_id,
                        m.canonical_node_id,
                        m.similarity_score,
                        m.method,
                        m.status,
                        m.reason,
                        m.created_at,
                    )
                    for m in merges
                ],
            )

    def add_activity(self, event: ActivityEvent) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO activity_log (id, category, message, severity, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (event.id, event.category, event.message, event.severity, event.created_at),
            )

    def list_papers(self) -> list[PaperRecord]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM papers ORDER BY year DESC, title ASC").fetchall()
            return [
                PaperRecord(
                    id=r["id"],
                    arxiv_id=r["arxiv_id"],
                    title=r["title"],
                    abstract=r["abstract"],
                    authors=json.loads(r["authors_json"]),
                    year=r["year"],
                    venue=r["venue"],
                    category=r["category"],
                    url=r["url"],
                    source=r["source"],
                    pdf_filename=r["pdf_filename"],
                    ingested_at=r["ingested_at"],
                )
                for r in rows
            ]

    def list_nodes(self) -> list[GraphNode]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM nodes ORDER BY node_type, label").fetchall()
            return [
                GraphNode(
                    id=r["id"],
                    label=r["label"],
                    node_type=r["node_type"],
                    canonical_key=r["canonical_key"],
                    aliases=json.loads(r["aliases_json"]),
                    properties=json.loads(r["properties_json"]),
                )
                for r in rows
            ]

    def list_edges(self) -> list[GraphEdge]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM edges ORDER BY updated_at DESC").fetchall()
            return [
                GraphEdge(
                    id=r["id"],
                    source_id=r["source_id"],
                    target_id=r["target_id"],
                    predicate=r["predicate"],
                    confidence=r["confidence"],
                    source_snippet=r["source_snippet"],
                    paper_id=r["paper_id"],
                    paper_title=r["paper_title"] or "",
                    paper_url=r["paper_url"],
                    paper_year=r["paper_year"],
                    status=r["status"],
                    metric_value=r["metric_value"],
                    metric_unit=r["metric_unit"],
                    dataset_context=r["dataset_context"],
                    method_context=r["method_context"],
                    flag_reason=r["flag_reason"],
                    conflict_type=r["conflict_type"],
                    conflict_with_edge_id=r["conflict_with_edge_id"],
                    reviewed_by=r["reviewed_by"],
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]

    def get_edge(self, edge_id: str) -> GraphEdge | None:
        with self._lock, self._conn() as conn:
            r = conn.execute("SELECT * FROM edges WHERE id = ?", (edge_id,)).fetchone()
            if not r:
                return None
            return GraphEdge(
                id=r["id"],
                source_id=r["source_id"],
                target_id=r["target_id"],
                predicate=r["predicate"],
                confidence=r["confidence"],
                source_snippet=r["source_snippet"],
                paper_id=r["paper_id"],
                paper_title=r["paper_title"] or "",
                paper_url=r["paper_url"],
                paper_year=r["paper_year"],
                status=r["status"],
                metric_value=r["metric_value"],
                metric_unit=r["metric_unit"],
                dataset_context=r["dataset_context"],
                method_context=r["method_context"],
                flag_reason=r["flag_reason"],
                conflict_type=r["conflict_type"],
                conflict_with_edge_id=r["conflict_with_edge_id"],
                reviewed_by=r["reviewed_by"],
                updated_at=r["updated_at"],
            )

    def delete_edge(self, edge_id: str) -> None:
        with self._lock, self._conn() as conn:
            conn.execute("DELETE FROM edges WHERE id = ?", (edge_id,))

    def list_merges(self) -> list[EntityMergeRecord]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM merges ORDER BY similarity_score DESC, created_at DESC").fetchall()
            return [
                EntityMergeRecord(
                    id=r["id"],
                    node_type=r["node_type"],
                    alias_label=r["alias_label"],
                    canonical_label=r["canonical_label"],
                    alias_node_id=r["alias_node_id"],
                    canonical_node_id=r["canonical_node_id"],
                    similarity_score=r["similarity_score"],
                    method=r["method"],
                    status=r["status"],
                    reason=r["reason"] or "",
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def get_merge(self, merge_id: str) -> EntityMergeRecord | None:
        with self._lock, self._conn() as conn:
            r = conn.execute("SELECT * FROM merges WHERE id = ?", (merge_id,)).fetchone()
            if not r:
                return None
            return EntityMergeRecord(
                id=r["id"],
                node_type=r["node_type"],
                alias_label=r["alias_label"],
                canonical_label=r["canonical_label"],
                alias_node_id=r["alias_node_id"],
                canonical_node_id=r["canonical_node_id"],
                similarity_score=r["similarity_score"],
                method=r["method"],
                status=r["status"],
                reason=r["reason"] or "",
                created_at=r["created_at"],
            )

    def update_merge_status(self, merge_id: str, status: str) -> None:
        with self._lock, self._conn() as conn:
            conn.execute("UPDATE merges SET status = ? WHERE id = ?", (status, merge_id))

    def list_activity(self, limit: int = 30) -> list[ActivityEvent]:
        with self._lock, self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM activity_log ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [
                ActivityEvent(
                    id=r["id"],
                    category=r["category"],
                    message=r["message"],
                    severity=r["severity"],
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def get_kpis(self) -> dict[str, Any]:
        with self._lock, self._conn() as conn:
            paper_count = conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
            node_count = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
            edge_count = conn.execute("SELECT COUNT(*) FROM edges WHERE status != 'rejected'").fetchone()[0]
            verified_count = conn.execute("SELECT COUNT(*) FROM edges WHERE status = 'verified'").fetchone()[0]
            pending_count = conn.execute("SELECT COUNT(*) FROM edges WHERE status = 'pending'").fetchone()[0]
            flagged_count = conn.execute(
                "SELECT COUNT(*) FROM edges WHERE status IN ('flagged', 'contradiction')"
            ).fetchone()[0]
            contradiction_count = conn.execute(
                "SELECT COUNT(*) FROM edges WHERE status = 'contradiction' OR (status = 'flagged' AND conflict_type IN ('metric_contradiction', 'competing_claim'))"
            ).fetchone()[0]
            low_conf_count = conn.execute(
                "SELECT COUNT(*) FROM edges WHERE status = 'flagged' AND conflict_type = 'low_confidence'"
            ).fetchone()[0]
            merge_count = conn.execute("SELECT COUNT(*) FROM merges").fetchone()[0]
            confirmed_merges = conn.execute(
                "SELECT COUNT(*) FROM merges WHERE status = 'confirmed'"
            ).fetchone()[0]

            node_type_rows = conn.execute(
                "SELECT node_type, COUNT(*) as cnt FROM nodes GROUP BY node_type"
            ).fetchall()
            edge_type_rows = conn.execute(
                "SELECT predicate, COUNT(*) as cnt FROM edges WHERE status != 'rejected' GROUP BY predicate"
            ).fetchall()

            precision = round((verified_count / edge_count) * 100, 1) if edge_count > 0 else 0.0
            return {
                "papers": paper_count,
                "nodes": node_count,
                "triples": edge_count,
                "verified": verified_count,
                "pending": pending_count,
                "flagged": flagged_count,
                "contradictions": contradiction_count,
                "low_confidence": low_conf_count,
                "merges": merge_count,
                "confirmed_merges": confirmed_merges,
                "verified_pct": precision,
                "node_breakdown": {r["node_type"]: r["cnt"] for r in node_type_rows},
                "edge_breakdown": {r["predicate"]: r["cnt"] for r in edge_type_rows},
            }
