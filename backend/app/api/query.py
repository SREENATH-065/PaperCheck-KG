"""Query Lab API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.schemas import QueryRequest
from app.services.query_service import PRESET_QUERIES, execute_query

router = APIRouter(prefix="/api/query", tags=["query"])


@router.get("/presets")
def list_presets() -> dict[str, Any]:
    return {"presets": PRESET_QUERIES}


@router.post("/run")
def run_query(req: QueryRequest) -> dict[str, Any]:
    return execute_query(req.query, mode=req.mode, preset_id=req.preset_id)
