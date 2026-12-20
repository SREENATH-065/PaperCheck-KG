"""Query Lab service: 5 preset multi-hop queries, Groq NL-to-Cypher & dual execution."""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any

from app.config import current_settings
from app.db import repo
from app.services.llm_client import groq_chat

logger = logging.getLogger(__name__)

PRESET_QUERIES: list[dict[str, str]] = [
    {
        "id": "methods_improving_baselines",
        "title": "Methods improving on baselines",
        "description": "Multi-hop traversal linking newer methods, the baselines they surpass, and shared evaluation datasets.",
        "cypher": """MATCH (m1:Method)-[r:IMPROVES_ON]->(m2:Method)
OPTIONAL MATCH (m1)-[:EVALUATES_ON]->(d:Dataset)
RETURN m1.label AS Method, m2.label AS Baseline, coalesce(r.dataset_context, d.label, '—') AS Dataset,
       r.confidence AS Confidence, r.status AS Status, r.paper_title AS Paper, r.paper_url AS URL
ORDER BY r.confidence DESC LIMIT 40""",
    },
    {
        "id": "contradictory_metrics",
        "title": "Conflicting benchmark claims",
        "description": "All flagged metric contradictions where two papers report divergent scores on the same Method–Dataset pair.",
        "cypher": """MATCH (m:Method)-[r:REPORTS_METRIC]->(met:Metric)
WHERE r.status IN ('flagged', 'contradiction') AND r.conflict_type = 'metric_contradiction'
RETURN m.label AS Method, r.dataset_context AS Dataset, met.label AS Metric,
       r.metric_value + coalesce(r.metric_unit, '') AS Value, r.confidence AS Confidence,
       r.paper_title AS Paper, r.paper_url AS URL
ORDER BY m.label, r.dataset_context""",
    },
    {
        "id": "prolific_authors_methods",
        "title": "Authors publishing across multiple papers",
        "description": "2-hop query finding authors with 2+ papers and the methods they worked on.",
        "cypher": """MATCH (p:Paper)-[:AUTHORED_BY]->(a:Author)
OPTIONAL MATCH (p)-[:USES_METHOD]->(m:Method)
WITH a, collect(DISTINCT p.label) AS papers, collect(DISTINCT m.label) AS methods
WHERE size(papers) >= 2
RETURN a.label AS Author, size(papers) AS PaperCount, methods AS Methods, papers AS Papers
ORDER BY PaperCount DESC LIMIT 25""",
    },
    {
        "id": "hotpotqa_leaderboard",
        "title": "HotpotQA method leaderboard",
        "description": "Compare all methods evaluated on HotpotQA with reported metrics, verification status & citations.",
        "cypher": """MATCH (m:Method)-[r:REPORTS_METRIC]->(met:Metric)
WHERE toLower(r.dataset_context) CONTAINS 'hotpotqa'
RETURN m.label AS Method, met.label AS Metric,
       r.metric_value + coalesce(r.metric_unit, '') AS Score,
       r.status AS Status, r.confidence AS Confidence, r.paper_title AS Paper, r.paper_url AS URL
ORDER BY toFloat(r.metric_value) DESC""",
    },
    {
        "id": "citation_lineage",
        "title": "Paper citation lineage & upgrades",
        "description": "Papers that cite foundational work and introduce methods improving on prior baselines.",
        "cypher": """MATCH (p1:Paper)-[c:CITES]->(p2:Paper)
OPTIONAL MATCH (p1)-[:USES_METHOD]->(m:Method)
RETURN p1.label AS CitingPaper, p2.label AS CitedPaper, m.label AS Method,
       c.confidence AS Confidence, c.status AS Status, p1.url AS URL
ORDER BY p1.year DESC LIMIT 35""",
    },
]


def _translate_nl_to_cypher(question: str) -> str:
    schema_prompt = (
        "Convert this natural-language question into a read-only Neo4j Cypher query for PaperCheck KG.\n"
        "Schema:\n"
        "Nodes: (:Paper {label, arxiv_id, year, url}), (:Author {label}), (:Method {label}), (:Dataset {label}), (:Metric {label})\n"
        "Edges: AUTHORED_BY, USES_METHOD, EVALUATES_ON, REPORTS_METRIC, CITES, IMPROVES_ON\n"
        "Edge properties: confidence, source_snippet, paper_title, paper_url, status ('verified'|'pending'|'flagged'), metric_value, metric_unit, dataset_context, conflict_type\n"
        f"Question: {question}\n"
        "Return ONLY the Cypher query without markdown fences or explanations."
    )

    if current_settings.groq_api_key:
        try:
            text = groq_chat(
                prompt=schema_prompt,
                system_instruction="You translate questions into clean read-only Neo4j Cypher queries. Output Cypher only.",
                temperature=0.0,
            )
            return text.replace("```cypher", "").replace("```", "").strip()
        except Exception as exc:
            logger.warning("NL-to-Cypher Groq failed: %s", exc)

    first_word = question.split()[0] if question.split() else "GraphRAG"
    return (
        "// Offline NL-to-Cypher translation (configure GROQ_API_KEY in .env)\n"
        f"// Question: {question}\n"
        "MATCH (s)-[r]->(t)\n"
        f"WHERE toLower(s.label) CONTAINS toLower('{first_word}') "
        f"OR toLower(t.label) CONTAINS toLower('{first_word}')\n"
        "RETURN s.label AS Subject, type(r) AS Relation, t.label AS Object, r.confidence AS Confidence, r.status AS Status\n"
        "LIMIT 30"
    )


def _build_subgraph(selected_edges: list[Any], node_map: dict[str, Any]) -> tuple[list[dict], list[dict]]:
    nids = set()
    enriched_edges = []
    for e in selected_edges[:60]:
        nids.add(e.source_id)
        nids.add(e.target_id)
        src = node_map.get(e.source_id)
        dst = node_map.get(e.target_id)
        ed = e.model_dump()
        ed["source_label"] = src.label if src else e.source_id
        ed["target_label"] = dst.label if dst else e.target_id
        enriched_edges.append(ed)
    nodes = [node_map[nid].model_dump() for nid in nids if nid in node_map]
    return nodes, enriched_edges


def _execute_preset_locally(preset_id: str) -> dict[str, Any]:
    all_nodes = repo.sqlite.list_nodes()
    all_edges = [e for e in repo.sqlite.list_edges() if e.status != "rejected"]
    node_map = {n.id: n for n in all_nodes}

    rows: list[dict[str, Any]] = []
    sub_edges: list[Any] = []

    if preset_id == "methods_improving_baselines":
        sub_edges = [e for e in all_edges if e.predicate == "improves_on"]
        sub_edges.sort(key=lambda e: e.confidence, reverse=True)
        for e in sub_edges[:40]:
            rows.append(
                {
                    "Method": node_map[e.source_id].label if e.source_id in node_map else e.source_id,
                    "Baseline": node_map[e.target_id].label if e.target_id in node_map else e.target_id,
                    "Dataset": e.dataset_context or "—",
                    "Confidence": round(e.confidence, 2),
                    "Status": e.status,
                    "Paper": e.paper_title,
                    "URL": e.paper_url,
                }
            )
    elif preset_id == "contradictory_metrics":
        sub_edges = [
            e for e in all_edges if e.status in ("flagged", "contradiction") and e.conflict_type == "metric_contradiction"
        ]
        sub_edges.sort(key=lambda e: (node_map[e.source_id].label if e.source_id in node_map else "", e.dataset_context or ""))
        for e in sub_edges:
            rows.append(
                {
                    "Method": node_map[e.source_id].label if e.source_id in node_map else e.source_id,
                    "Dataset": e.dataset_context or "—",
                    "Metric": node_map[e.target_id].label if e.target_id in node_map else e.target_id,
                    "Value": f"{e.metric_value or ''}{e.metric_unit or ''}",
                    "Confidence": round(e.confidence, 2),
                    "Status": e.status,
                    "Paper": e.paper_title,
                    "URL": e.paper_url,
                }
            )
    elif preset_id == "prolific_authors_methods":
        author_papers: dict[str, set[str]] = defaultdict(set)
        author_edges: dict[str, list[Any]] = defaultdict(list)
        paper_methods: dict[str, set[str]] = defaultdict(set)
        for e in all_edges:
            if e.predicate == "uses_method":
                paper_methods[e.source_id].add(node_map[e.target_id].label if e.target_id in node_map else "")
        for e in all_edges:
            if e.predicate == "authored_by":
                author_papers[e.target_id].add(e.source_id)
                author_edges[e.target_id].append(e)
        ranked = sorted(
            [(aid, pids) for aid, pids in author_papers.items() if len(pids) >= 2],
            key=lambda x: len(x[1]),
            reverse=True,
        )
        for aid, pids in ranked[:25]:
            aname = node_map[aid].label if aid in node_map else aid
            methods = sorted({m for pid in pids for m in paper_methods.get(pid, set()) if m})
            paper_titles = [node_map[pid].label for pid in sorted(pids) if pid in node_map]
            rows.append(
                {
                    "Author": aname,
                    "PaperCount": len(pids),
                    "Methods": ", ".join(methods) or "—",
                    "Papers": "; ".join(t[:48] + ("…" if len(t) > 48 else "") for t in paper_titles),
                }
            )
            sub_edges.extend(author_edges[aid])
    elif preset_id == "hotpotqa_leaderboard":
        sub_edges = [
            e
            for e in all_edges
            if e.predicate == "reports_metric" and "hotpotqa" in (e.dataset_context or "").lower()
        ]
        sub_edges.sort(key=lambda e: float(e.metric_value or 0), reverse=True)
        for e in sub_edges:
            rows.append(
                {
                    "Method": node_map[e.source_id].label if e.source_id in node_map else e.source_id,
                    "Metric": node_map[e.target_id].label if e.target_id in node_map else e.target_id,
                    "Score": f"{e.metric_value or ''}{e.metric_unit or ''}",
                    "Status": e.status,
                    "Confidence": round(e.confidence, 2),
                    "Paper": e.paper_title,
                    "URL": e.paper_url,
                }
            )
    else:  # citation_lineage
        sub_edges = [e for e in all_edges if e.predicate == "cites"]
        sub_edges.sort(key=lambda e: e.paper_year or 0, reverse=True)
        for e in sub_edges[:35]:
            rows.append(
                {
                    "CitingPaper": node_map[e.source_id].label if e.source_id in node_map else e.source_id,
                    "CitedPaper": node_map[e.target_id].label if e.target_id in node_map else e.target_id,
                    "Confidence": round(e.confidence, 2),
                    "Status": e.status,
                    "URL": e.paper_url,
                }
            )

    nodes, edges = _build_subgraph(sub_edges, node_map)
    return {"rows": rows, "nodes": nodes, "edges": edges}


def _synthesize_answer(question: str, rows: list[dict[str, Any]]) -> str:
    """Create a concise plain-English cited summary from query rows."""
    if not rows:
        return "No verified or flagged facts matched this question yet. Try broadening your terms or importing more papers from arXiv."
    sample = rows[:14]
    if current_settings.groq_api_key:
        try:
            prompt = (
                f"User question: {question}\n"
                f"Matching knowledge graph rows (JSON): {sample}\n\n"
                "Write a clear, concise 2-3 sentence research answer citing specific methods, datasets, "
                "metrics, and disagreements found in the rows. Mention if any facts are flagged/conflicting. "
                "Do not mention Cypher or databases."
            )
            return groq_chat(
                prompt=prompt,
                system_instruction="You are a concise, accurate scientific literature assistant. Only cite facts present in the provided rows.",
                temperature=0.2,
                timeout=20.0,
            )
        except Exception as exc:
            logger.debug("Answer synthesis fallback: %s", exc)
    return f"Found {len(rows)} matching record(s) across the indexed papers. Review the table and graph below for exact scores, verification statuses, and source links."


def execute_query(query: str, mode: str = "natural_language", preset_id: str | None = None) -> dict[str, Any]:
    all_nodes = repo.sqlite.list_nodes()
    all_edges = [e for e in repo.sqlite.list_edges() if e.status != "rejected"]
    node_map = {n.id: n for n in all_nodes}

    if mode == "preset" and preset_id:
        preset = next((p for p in PRESET_QUERIES if p["id"] == preset_id), None)
        cypher = preset["cypher"] if preset else query
        local_res = _execute_preset_locally(preset_id)
        exec_mode = "local_graph"
        # If Neo4j is live, execute actual Cypher for rows while keeping typed subgraph
        if repo.neo4j.connected:
            try:
                neo_rows = repo.neo4j.run_cypher(cypher)
                if neo_rows:
                    local_res["rows"] = neo_rows
                    exec_mode = "neo4j_live"
            except Exception as exc:
                logger.warning("Neo4j preset query fallback: %s", exc)
        repo.log_activity("query", f"Ran preset query: {preset['title'] if preset else preset_id}", "info")
        q_title = preset["title"] if preset else preset_id
        return {
            "cypher": cypher,
            "rows": local_res["rows"],
            "nodes": local_res["nodes"],
            "edges": local_res["edges"],
            "execution_mode": exec_mode,
            "summary": f"Returned {len(local_res['rows'])} result(s) across {len(local_res['nodes'])} nodes.",
            "answer": _synthesize_answer(q_title, local_res["rows"]),
        }

    cypher = query if mode == "cypher" else _translate_nl_to_cypher(query)

    # If live Neo4j and user passed Cypher (or NL translated), execute directly
    if repo.neo4j.connected and not cypher.lstrip().startswith("//"):
        try:
            neo_rows = repo.neo4j.run_cypher(cypher)
            repo.log_activity("query", f"Executed live Neo4j Cypher ({len(neo_rows)} rows)", "success")
            # Build matching subgraph best-effort from labels in rows
            terms = {str(v).lower() for row in neo_rows[:30] for v in row.values() if isinstance(v, str)}
            sub_edges = [
                e for e in all_edges
                if (e.source_id in node_map and node_map[e.source_id].label.lower() in terms)
                or (e.target_id in node_map and node_map[e.target_id].label.lower() in terms)
            ]
            nodes, edges = _build_subgraph(sub_edges, node_map)
            return {
                "cypher": cypher,
                "rows": neo_rows,
                "nodes": nodes,
                "edges": edges,
                "execution_mode": "neo4j_live",
                "summary": f"Executed live against Neo4j: {len(neo_rows)} row(s).",
                "answer": _synthesize_answer(query, neo_rows),
            }
        except Exception as exc:
            return {
                "cypher": cypher,
                "rows": [],
                "nodes": [],
                "edges": [],
                "execution_mode": "neo4j_error",
                "summary": f"Neo4j Cypher error: {exc}",
            }

    # Local semantic keyword graph search fallback for NL or offline Cypher
    q_lower = query.lower()
    keywords = [w for w in q_lower.replace(",", " ").replace("?", "").split() if len(w) >= 3 and w not in {"the", "and", "for", "with", "that", "from", "show", "find", "list", "all", "which", "what", "match", "return", "where", "limit"}]
    if not keywords:
        keywords = [q_lower.strip()]

    matched_edges = []
    for e in all_edges:
        src_l = node_map[e.source_id].label.lower() if e.source_id in node_map else ""
        dst_l = node_map[e.target_id].label.lower() if e.target_id in node_map else ""
        blob = f"{src_l} {e.predicate} {dst_l} {e.dataset_context or ''} {e.paper_title} {e.status} {e.conflict_type or ''}".lower()
        score = sum(1 for kw in keywords if kw in blob)
        if score > 0:
            matched_edges.append((score, e))
    matched_edges.sort(key=lambda x: (x[0], x[1].confidence), reverse=True)
    top_edges = [e for _, e in matched_edges[:40]]

    rows = [
        {
            "Subject": node_map[e.source_id].label if e.source_id in node_map else e.source_id,
            "Predicate": e.predicate,
            "Object": node_map[e.target_id].label if e.target_id in node_map else e.target_id,
            "Value": f"{e.metric_value}{e.metric_unit or ''}" if e.metric_value else "—",
            "Dataset": e.dataset_context or "—",
            "Confidence": round(e.confidence, 2),
            "Status": e.status,
            "Paper": e.paper_title,
            "URL": e.paper_url,
        }
        for e in top_edges
    ]
    nodes, edges = _build_subgraph(top_edges, node_map)
    repo.log_activity("query", f"Queried '{query[:48]}' ({len(rows)} matches)", "info")
    return {
        "cypher": cypher,
        "rows": rows,
        "nodes": nodes,
        "edges": edges,
        "execution_mode": "local_graph",
        "summary": f"Matched {len(rows)} triple(s) across {len(nodes)} nodes (local graph mode).",
        "answer": _synthesize_answer(query, rows),
    }
