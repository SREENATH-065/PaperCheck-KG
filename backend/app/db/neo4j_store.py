"""Real Neo4j Aura / Docker store using uniqueness constraints and idempotent MERGE."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.schemas import GraphEdge, GraphNode, PaperRecord

logger = logging.getLogger(__name__)

SCHEMA_CYPHER_PATH = Path(__file__).with_name("schema.cypher")


class Neo4jStore:
    def __init__(self, uri: str, username: str, password: str, database: str = "neo4j"):
        self.uri = uri
        self.username = username
        self.password = password
        self.database = database or "neo4j"
        self._driver: Any = None
        self.connected = False
        self.last_error: str | None = None

    def connect(self) -> tuple[bool, str]:
        if not self.uri or not self.password:
            self.connected = False
            self.last_error = "Neo4j URI or password not configured."
            return False, self.last_error
        try:
            import os
            try:
                import certifi
                os.environ.setdefault("SSL_CERT_FILE", certifi.where())
            except ImportError:
                pass
            from neo4j import GraphDatabase

            if self._driver is not None:
                try:
                    self._driver.close()
                except Exception:
                    pass

            self._driver = GraphDatabase.driver(
                self.uri,
                auth=(self.username, self.password),
                connection_timeout=6.0,
            )
            self._driver.verify_connectivity()
            self.ensure_schema()
            self.connected = True
            self.last_error = None
            return True, f"Connected to Neo4j ({self.uri})"
        except ImportError:
            self.connected = False
            self.last_error = "Python package 'neo4j' is not installed."
            return False, self.last_error
        except Exception as exc:
            self.connected = False
            self.last_error = str(exc)
            logger.warning("Neo4j connection failed: %s", exc)
            return False, self.last_error

    def close(self) -> None:
        if self._driver is not None:
            try:
                self._driver.close()
            except Exception:
                pass
            self._driver = None
        self.connected = False

    def ensure_schema(self) -> None:
        if not self._driver:
            return
        cypher_text = SCHEMA_CYPHER_PATH.read_text(encoding="utf-8")
        statements = [
            stmt.strip()
            for stmt in cypher_text.split(";")
            if stmt.strip() and not all(
                line.strip().startswith("//") or not line.strip()
                for line in stmt.strip().splitlines()
            )
        ]
        with self._driver.session(database=self.database) as session:
            for stmt in statements:
                session.run(stmt)

    def clear_all(self) -> None:
        if not self.connected or not self._driver:
            return
        with self._driver.session(database=self.database) as session:
            session.run("MATCH (n) DETACH DELETE n")

    def upsert_papers_and_graph(
        self,
        papers: list[PaperRecord],
        nodes: list[GraphNode],
        edges: list[GraphEdge],
    ) -> None:
        if not self.connected or not self._driver:
            return

        from collections import defaultdict

        with self._driver.session(database=self.database) as session:
            # Batch upsert Papers
            if papers:
                session.run(
                    """
                    UNWIND $rows AS row
                    MERGE (n:Paper {id: row.id})
                    SET n.label = row.title,
                        n.arxiv_id = row.arxiv_id,
                        n.abstract = row.abstract,
                        n.year = row.year,
                        n.venue = row.venue,
                        n.category = row.category,
                        n.url = row.url,
                        n.source = row.source
                    """,
                    rows=[p.model_dump() for p in papers],
                )

            # Batch upsert typed nodes grouped by label (safe whitelist)
            nodes_by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for node in nodes:
                if node.node_type in ("Paper", "Author", "Method", "Dataset", "Metric"):
                    nodes_by_type[node.node_type].append(
                        {
                            "id": node.id,
                            "label": node.label,
                            "canonical_key": node.canonical_key,
                            "aliases": node.aliases,
                            "node_type": node.node_type,
                        }
                    )
            for label, rows in nodes_by_type.items():
                session.run(
                    f"""
                    UNWIND $rows AS row
                    MERGE (n:{label} {{id: row.id}})
                    SET n.label = row.label,
                        n.canonical_key = row.canonical_key,
                        n.aliases = row.aliases,
                        n.node_type = row.node_type
                    """,
                    rows=rows,
                )

            # Batch upsert edges grouped by predicate (safe whitelist)
            allowed_rels = {
                "AUTHORED_BY",
                "USES_METHOD",
                "EVALUATES_ON",
                "REPORTS_METRIC",
                "CITES",
                "IMPROVES_ON",
            }
            edges_by_rel: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for edge in edges:
                rel_type = edge.predicate.upper()
                if rel_type in allowed_rels:
                    edges_by_rel[rel_type].append(edge.model_dump())

            for rel_type, rows in edges_by_rel.items():
                session.run(
                    f"""
                    UNWIND $rows AS row
                    MATCH (s {{id: row.source_id}})
                    MATCH (t {{id: row.target_id}})
                    MERGE (s)-[r:{rel_type} {{id: row.id}}]->(t)
                    SET r.predicate = row.predicate,
                        r.confidence = row.confidence,
                        r.source_snippet = row.source_snippet,
                        r.paper_id = row.paper_id,
                        r.paper_title = row.paper_title,
                        r.paper_url = row.paper_url,
                        r.paper_year = row.paper_year,
                        r.status = row.status,
                        r.metric_value = row.metric_value,
                        r.metric_unit = row.metric_unit,
                        r.dataset_context = row.dataset_context,
                        r.method_context = row.method_context,
                        r.flag_reason = row.flag_reason,
                        r.conflict_type = row.conflict_type,
                        r.conflict_with_edge_id = row.conflict_with_edge_id,
                        r.updated_at = row.updated_at
                    """,
                    rows=rows,
                )

    def sync_edge(self, edge: GraphEdge) -> None:
        if not self.connected or not self._driver:
            return
        with self._driver.session(database=self.database) as session:
            session.run(
                """
                MATCH ()-[r {id: $id}]->()
                SET r.confidence = $confidence,
                    r.source_snippet = $source_snippet,
                    r.status = $status,
                    r.metric_value = $metric_value,
                    r.metric_unit = $metric_unit,
                    r.flag_reason = $flag_reason,
                    r.conflict_type = $conflict_type,
                    r.updated_at = $updated_at
                """,
                id=edge.id,
                confidence=edge.confidence,
                source_snippet=edge.source_snippet,
                status=edge.status,
                metric_value=edge.metric_value,
                metric_unit=edge.metric_unit,
                flag_reason=edge.flag_reason,
                conflict_type=edge.conflict_type,
                updated_at=edge.updated_at,
            )

    def run_cypher(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        if not self.connected or not self._driver:
            raise RuntimeError("Neo4j is not connected.")
        with self._driver.session(database=self.database) as session:
            result = session.run(cypher, params or {})
            return [record.data() for record in result]
