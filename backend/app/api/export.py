"""Export endpoints for verified claims CSV, contradictions CSV, and graph JSON."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from fastapi import APIRouter
from fastapi.responses import Response, StreamingResponse

from app.db import repo

router = APIRouter(prefix="/api/export", tags=["export"])


def _csv_response(rows: list[list[Any]], headers: list[str], filename: str) -> StreamingResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/claims.csv")
def export_claims_csv():
    node_map = {n.id: n for n in repo.sqlite.list_nodes()}
    edges = [e for e in repo.sqlite.list_edges() if e.status != "rejected"]
    rows = [
        [
            node_map[e.source_id].label if e.source_id in node_map else e.source_id,
            e.predicate,
            node_map[e.target_id].label if e.target_id in node_map else e.target_id,
            e.metric_value or "",
            e.metric_unit or "",
            e.dataset_context or "",
            f"{e.confidence:.2f}",
            e.status,
            e.paper_title,
            e.paper_year or "",
            e.paper_url,
            e.source_snippet,
        ]
        for e in edges
    ]
    headers = [
        "Subject",
        "Relationship",
        "Object",
        "Metric Value",
        "Unit",
        "Dataset",
        "Confidence",
        "Status",
        "Paper Title",
        "Year",
        "Source URL",
        "Evidence Quote",
    ]
    return _csv_response(rows, headers, "papercheck_claims.csv")


@router.get("/contradictions.csv")
def export_contradictions_csv():
    node_map = {n.id: n for n in repo.sqlite.list_nodes()}
    edges = [
        e
        for e in repo.sqlite.list_edges()
        if e.status in ("flagged", "contradiction") and e.conflict_type == "metric_contradiction"
    ]
    rows = [
        [
            node_map[e.source_id].label if e.source_id in node_map else e.source_id,
            e.dataset_context or "",
            node_map[e.target_id].label if e.target_id in node_map else e.target_id,
            f"{e.metric_value or ''}{e.metric_unit or ''}",
            e.flag_reason or "",
            e.paper_title,
            e.paper_year or "",
            e.paper_url,
            e.source_snippet,
        ]
        for e in edges
    ]
    headers = [
        "Method",
        "Dataset",
        "Metric",
        "Reported Value",
        "Conflict Summary",
        "Paper Title",
        "Year",
        "Source URL",
        "Evidence Quote",
    ]
    return _csv_response(rows, headers, "papercheck_contradictions.csv")


@router.get("/graph.json")
def export_graph_json():
    payload = {
        "kpis": repo.get_kpis(),
        "papers": [p.model_dump() for p in repo.sqlite.list_papers()],
        "nodes": [n.model_dump() for n in repo.sqlite.list_nodes()],
        "edges": [e.model_dump() for e in repo.sqlite.list_edges() if e.status != "rejected"],
        "merges": [m.model_dump() for m in repo.sqlite.list_merges()],
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="papercheck_graph.json"'},
    )
