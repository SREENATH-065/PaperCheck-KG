"""Unified Dual-Mode GraphRepository (Neo4j Aura/Docker + local SQLite fallback)."""

from __future__ import annotations

import uuid
from typing import Any

from app.config import SQLITE_DB_PATH, current_settings
from app.db.neo4j_store import Neo4jStore
from app.db.sqlite_store import SQLiteGraphStore
from app.schemas import (
    ActivityEvent,
    EntityMergeRecord,
    GraphEdge,
    GraphNode,
    PaperRecord,
    utc_now_iso,
)


class GraphRepository:
    def __init__(self) -> None:
        self.sqlite = SQLiteGraphStore(SQLITE_DB_PATH)
        self.neo4j = Neo4jStore(
            uri=current_settings.neo4j_uri,
            username=current_settings.neo4j_username,
            password=current_settings.neo4j_password,
            database=current_settings.neo4j_database,
        )
        if current_settings.neo4j_uri and current_settings.neo4j_password:
            self.neo4j.connect()

    @property
    def backend_mode(self) -> str:
        return "neo4j" if self.neo4j.connected else "sqlite"

    def connection_status(self) -> dict[str, Any]:
        return {
            "mode": self.backend_mode,
            "neo4j_connected": self.neo4j.connected,
            "neo4j_uri": self.neo4j.uri or None,
            "neo4j_error": self.neo4j.last_error,
            "sqlite_path": str(SQLITE_DB_PATH.name),
            "label": "Neo4j Live" if self.neo4j.connected else "Local Graph (SQLite)",
        }

    def reconfigure_neo4j(
        self, uri: str, username: str, password: str, database: str = "neo4j"
    ) -> tuple[bool, str]:
        self.neo4j.close()
        self.neo4j = Neo4jStore(uri=uri, username=username, password=password, database=database)
        if not uri:
            return False, "Neo4j URI cleared — using local SQLite fallback."
        ok, msg = self.neo4j.connect()
        if ok:
            # Mirror existing local graph into Neo4j on first connect
            papers = self.sqlite.list_papers()
            nodes = self.sqlite.list_nodes()
            edges = self.sqlite.list_edges()
            if papers or nodes or edges:
                self.neo4j.upsert_papers_and_graph(papers, nodes, edges)
                msg += f" (synced {len(papers)} papers, {len(nodes)} nodes, {len(edges)} edges)"
        return ok, msg

    def clear_all(self) -> None:
        self.sqlite.clear_all()
        if self.neo4j.connected:
            self.neo4j.clear_all()

    def save_bundle(
        self,
        papers: list[PaperRecord],
        nodes: list[GraphNode],
        edges: list[GraphEdge],
        merges: list[EntityMergeRecord],
    ) -> None:
        self.sqlite.upsert_papers(papers)
        self.sqlite.upsert_nodes(nodes)
        self.sqlite.upsert_edges(edges)
        if merges:
            self.sqlite.upsert_merges(merges)
        if self.neo4j.connected:
            self.neo4j.upsert_papers_and_graph(papers, nodes, edges)

    def log_activity(
        self,
        category: str,
        message: str,
        severity: str = "info",
    ) -> ActivityEvent:
        event = ActivityEvent(
            id=f"act:{uuid.uuid4().hex[:10]}",
            category=category,
            message=message,
            severity=severity,  # type: ignore[arg-type]
            created_at=utc_now_iso(),
        )
        self.sqlite.add_activity(event)
        return event

    def update_edge(self, edge: GraphEdge) -> GraphEdge:
        edge.updated_at = utc_now_iso()
        self.sqlite.upsert_edges([edge])
        if self.neo4j.connected:
            self.neo4j.sync_edge(edge)
        return edge

    def get_kpis(self) -> dict[str, Any]:
        kpis = self.sqlite.get_kpis()
        kpis["storage"] = self.connection_status()
        return kpis

    def get_filtered_graph(
        self,
        search: str = "",
        node_types: list[str] | None = None,
        predicates: list[str] | None = None,
        statuses: list[str] | None = None,
        min_confidence: float = 0.0,
        limit_nodes: int = 180,
    ) -> dict[str, Any]:
        all_nodes = self.sqlite.list_nodes()
        all_edges = self.sqlite.list_edges()
        node_map = {n.id: n for n in all_nodes}

        allowed_nt = set(node_types) if node_types else None
        allowed_pred = set(predicates) if predicates else None
        allowed_status = set(statuses) if statuses else {"verified", "pending", "flagged", "contradiction"}
        if "flagged" in allowed_status:
            allowed_status.add("contradiction")
        q = search.strip().lower()

        filtered_edges: list[GraphEdge] = []
        for e in all_edges:
            if e.status == "rejected":
                continue
            if e.status not in allowed_status:
                continue
            if e.confidence < min_confidence:
                continue
            if allowed_pred and e.predicate not in allowed_pred:
                continue
            src = node_map.get(e.source_id)
            dst = node_map.get(e.target_id)
            if not src or not dst:
                continue
            if allowed_nt and (src.node_type not in allowed_nt or dst.node_type not in allowed_nt):
                continue
            filtered_edges.append(e)

        # If search query is provided, keep nodes matching query + 1-hop neighborhood
        if q:
            matched_ids = {
                n.id
                for n in all_nodes
                if (not allowed_nt or n.node_type in allowed_nt)
                and (
                    q in n.label.lower()
                    or any(q in a.lower() for a in n.aliases)
                    or q in str(n.properties.get("arxiv_id", "")).lower()
                )
            }
            neighbor_edges = [
                e
                for e in filtered_edges
                if e.source_id in matched_ids or e.target_id in matched_ids
            ]
            # Also match inside source snippets
            snippet_edges = [
                e for e in filtered_edges if q in e.source_snippet.lower() or q in e.paper_title.lower()
            ]
            seen_e = set()
            merged_e = []
            for e in neighbor_edges + snippet_edges:
                if e.id not in seen_e:
                    seen_e.add(e.id)
                    merged_e.append(e)
            filtered_edges = merged_e
            keep_ids = set(matched_ids)
            for e in filtered_edges:
                keep_ids.add(e.source_id)
                keep_ids.add(e.target_id)
        else:
            keep_ids = set()
            for e in filtered_edges:
                keep_ids.add(e.source_id)
                keep_ids.add(e.target_id)

        # Compute degree to prioritize most informative nodes when capping
        degree: dict[str, int] = {}
        for e in filtered_edges:
            degree[e.source_id] = degree.get(e.source_id, 0) + 1
            degree[e.target_id] = degree.get(e.target_id, 0) + 1

        ranked_node_ids = sorted(keep_ids, key=lambda nid: degree.get(nid, 0), reverse=True)
        # Prioritize flagged edges' endpoints so contradictions stay visible
        priority_ids = set()
        for e in filtered_edges:
            if e.status in ("flagged", "contradiction"):
                priority_ids.add(e.source_id)
                priority_ids.add(e.target_id)
        selected_ids = list(priority_ids)
        for nid in ranked_node_ids:
            if len(selected_ids) >= limit_nodes:
                break
            if nid not in priority_ids:
                selected_ids.append(nid)
        selected_set = set(selected_ids)

        final_edges = [
            e for e in filtered_edges if e.source_id in selected_set and e.target_id in selected_set
        ]
        final_nodes = []
        for nid in selected_set:
            n = node_map.get(nid)
            if not n:
                continue
            d = n.model_dump()
            d["degree"] = degree.get(nid, 0)
            final_nodes.append(d)

        enriched_edges = []
        for e in final_edges:
            ed = e.model_dump()
            src = node_map.get(e.source_id)
            dst = node_map.get(e.target_id)
            ed["source_label"] = src.label if src else e.source_id
            ed["source_type"] = src.node_type if src else "Paper"
            ed["target_label"] = dst.label if dst else e.target_id
            ed["target_type"] = dst.node_type if dst else "Method"
            enriched_edges.append(ed)

        return {
            "nodes": final_nodes,
            "edges": enriched_edges,
            "total_matching_nodes": len(keep_ids),
            "total_matching_edges": len(filtered_edges),
            "truncated": len(keep_ids) > len(selected_set),
        }

    def close(self) -> None:
        self.neo4j.close()


repo = GraphRepository()
