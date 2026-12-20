"""Human-in-the-loop Verification Queue API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.db import repo
from app.schemas import MergeActionRequest, ReviewActionRequest

router = APIRouter(prefix="/api/review", tags=["review"])


@router.get("/queue")
def get_review_queue(
    filter_type: str = Query(default="all"),
) -> dict[str, Any]:
    all_nodes = {n.id: n for n in repo.sqlite.list_nodes()}
    all_edges = repo.sqlite.list_edges()
    edge_map = {e.id: e for e in all_edges}

    def enrich(e: Any) -> dict[str, Any]:
        d = e.model_dump()
        d["source_label"] = all_nodes[e.source_id].label if e.source_id in all_nodes else e.source_id
        d["source_type"] = all_nodes[e.source_id].node_type if e.source_id in all_nodes else "Paper"
        d["target_label"] = all_nodes[e.target_id].label if e.target_id in all_nodes else e.target_id
        d["target_type"] = all_nodes[e.target_id].node_type if e.target_id in all_nodes else "Method"
        return d

    # Build deduplicated contradiction side-by-side pairs
    contradiction_pairs: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for e in all_edges:
        if e.status not in ("flagged", "contradiction") or e.conflict_type != "metric_contradiction":
            continue
        if not e.conflict_with_edge_id or e.conflict_with_edge_id not in edge_map:
            continue
        pair_key = tuple(sorted((e.id, e.conflict_with_edge_id)))
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)  # type: ignore[arg-type]
        other = edge_map[e.conflict_with_edge_id]
        contradiction_pairs.append(
            {
                "pair_id": f"{pair_key[0]}__{pair_key[1]}",
                "method": all_nodes[e.source_id].label if e.source_id in all_nodes else e.source_id,
                "dataset": e.dataset_context or other.dataset_context or "—",
                "metric": all_nodes[e.target_id].label if e.target_id in all_nodes else e.target_id,
                "paper_a": enrich(e),
                "paper_b": enrich(other),
            }
        )

    flagged_items = [enrich(e) for e in all_edges if e.status in ("flagged", "contradiction")]
    pending_items = [enrich(e) for e in all_edges if e.status == "pending"]
    low_conf_items = [
        enrich(e)
        for e in all_edges
        if e.status == "flagged" and e.conflict_type in ("low_confidence", "snippet_mismatch")
    ]
    merges = [m.model_dump() for m in repo.sqlite.list_merges()]

    return {
        "filter": filter_type,
        "counts": {
            "all_flagged": len(flagged_items),
            "contradictions": len(contradiction_pairs),
            "low_confidence": len(low_conf_items),
            "pending": len(pending_items),
            "merges": len(merges),
        },
        "flagged_items": flagged_items,
        "contradiction_pairs": contradiction_pairs,
        "low_confidence_items": low_conf_items,
        "pending_items": pending_items,
        "merges": merges,
        "kpis": repo.get_kpis(),
    }


@router.post("/edges/{edge_id}")
def review_edge(edge_id: str, req: ReviewActionRequest) -> dict[str, Any]:
    edge = repo.sqlite.get_edge(edge_id)
    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found.")

    nodes = {n.id: n for n in repo.sqlite.list_nodes()}
    src_l = nodes[edge.source_id].label if edge.source_id in nodes else edge.source_id
    dst_l = nodes[edge.target_id].label if edge.target_id in nodes else edge.target_id

    if req.action == "approve":
        edge.status = "verified"
        edge.flag_reason = None
        edge.conflict_type = None
        edge.reviewed_by = "human_reviewer"
        repo.log_activity("review", f"Approved fact: {src_l} —[{edge.predicate}]→ {dst_l}", "success")
    elif req.action == "flag":
        edge.status = "flagged"
        edge.flag_reason = req.note or "Manually flagged for investigation."
        edge.conflict_type = edge.conflict_type or "competing_claim"
        edge.reviewed_by = "human_reviewer"
        repo.log_activity("review", f"Flagged for review: {src_l} —[{edge.predicate}]→ {dst_l}", "warning")
    elif req.action == "reject":
        edge.status = "rejected"
        edge.flag_reason = req.note or "Rejected by human reviewer."
        edge.reviewed_by = "human_reviewer"
        repo.log_activity("review", f"Rejected triple: {src_l} —[{edge.predicate}]→ {dst_l}", "error")
    elif req.action == "edit":
        if req.predicate is not None:
            edge.predicate = req.predicate
        if req.confidence is not None:
            edge.confidence = req.confidence
        if req.source_snippet is not None:
            edge.source_snippet = req.source_snippet
        if req.metric_value is not None:
            edge.metric_value = req.metric_value
        if req.metric_unit is not None:
            edge.metric_unit = req.metric_unit
        if req.status is not None:
            edge.status = req.status
            if req.status == "verified":
                edge.flag_reason = None
                edge.conflict_type = None
        edge.reviewed_by = "human_reviewer"
        repo.log_activity("review", f"Edited triple: {src_l} —[{edge.predicate}]→ {dst_l}", "info")

    updated = repo.update_edge(edge)
    return {"edge": updated.model_dump(), "kpis": repo.get_kpis()}


@router.post("/merges/{merge_id}")
def review_merge(merge_id: str, req: MergeActionRequest) -> dict[str, Any]:
    merge = repo.sqlite.get_merge(merge_id)
    if not merge:
        raise HTTPException(status_code=404, detail="Merge mapping not found.")
    new_status = "confirmed" if req.action == "confirm" else "rejected"
    repo.sqlite.update_merge_status(merge_id, new_status)
    repo.log_activity(
        "dedup",
        f"{'Confirmed' if new_status == 'confirmed' else 'Rejected'} merge: '{merge.alias_label}' → '{merge.canonical_label}'",
        "success" if new_status == "confirmed" else "warning",
    )
    return {"merge_id": merge_id, "status": new_status, "kpis": repo.get_kpis()}
