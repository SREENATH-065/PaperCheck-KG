"""Graph exploration & provenance inspector API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.db import repo

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("")
def explore_graph(
    search: str = Query(default=""),
    node_types: str = Query(default=""),
    predicates: str = Query(default=""),
    statuses: str = Query(default="verified,pending,flagged"),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    limit_nodes: int = Query(default=160, ge=10, le=400),
) -> dict[str, Any]:
    nt_list = [x.strip() for x in node_types.split(",") if x.strip()] or None
    pred_list = [x.strip() for x in predicates.split(",") if x.strip()] or None
    st_list = [x.strip() for x in statuses.split(",") if x.strip()] or None
    data = repo.get_filtered_graph(
        search=search,
        node_types=nt_list,
        predicates=pred_list,
        statuses=st_list,
        min_confidence=min_confidence,
        limit_nodes=limit_nodes,
    )
    data["kpis"] = repo.get_kpis()
    return data


@router.get("/edges/{edge_id}")
def get_edge_detail(edge_id: str) -> dict[str, Any]:
    edge = repo.sqlite.get_edge(edge_id)
    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found.")
    node_map = {n.id: n for n in repo.sqlite.list_nodes()}
    src = node_map.get(edge.source_id)
    dst = node_map.get(edge.target_id)
    conflict_edge = (
        repo.sqlite.get_edge(edge.conflict_with_edge_id)
        if edge.conflict_with_edge_id
        else None
    )
    conflict_payload = None
    if conflict_edge:
        conflict_payload = conflict_edge.model_dump()
        conflict_payload["source_label"] = node_map[conflict_edge.source_id].label if conflict_edge.source_id in node_map else conflict_edge.source_id
        conflict_payload["target_label"] = node_map[conflict_edge.target_id].label if conflict_edge.target_id in node_map else conflict_edge.target_id

    payload = edge.model_dump()
    payload["source_label"] = src.label if src else edge.source_id
    payload["source_type"] = src.node_type if src else "Paper"
    payload["target_label"] = dst.label if dst else edge.target_id
    payload["target_type"] = dst.node_type if dst else "Method"
    payload["conflict_edge"] = conflict_payload
    return payload


@router.get("/nodes/{node_id}")
def get_node_detail(node_id: str) -> dict[str, Any]:
    nodes = {n.id: n for n in repo.sqlite.list_nodes()}
    node = nodes.get(node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found.")
    edges = [
        e
        for e in repo.sqlite.list_edges()
        if e.status != "rejected" and (e.source_id == node_id or e.target_id == node_id)
    ]
    enriched = []
    for e in edges[:40]:
        d = e.model_dump()
        d["source_label"] = nodes[e.source_id].label if e.source_id in nodes else e.source_id
        d["target_label"] = nodes[e.target_id].label if e.target_id in nodes else e.target_id
        enriched.append(d)
    return {"node": node.model_dump(), "edges": enriched}
