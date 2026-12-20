"""Dashboard, ingestion, PDF upload, papers list & SSE pipeline progress routes."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.config import UPLOADS_DIR
from app.db import repo
from app.services.arxiv_service import arxiv_items_to_paper_records, search_arxiv
from app.services.pipeline import (
    pipeline_status,
    run_arxiv_import_pipeline,
    run_demo_dataset_pipeline,
    run_pdf_upload_pipeline,
)


class ArxivImportRequest(BaseModel):
    papers: list[dict[str, Any]]

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "PaperCheck KG API",
        "storage": repo.connection_status(),
    }


@router.get("/dashboard/summary")
def get_dashboard_summary() -> dict[str, Any]:
    return {
        "kpis": repo.get_kpis(),
        "pipeline": pipeline_status.snapshot(),
        "activity": [a.model_dump() for a in repo.sqlite.list_activity(limit=25)],
        "recent_papers": [p.model_dump() for p in repo.sqlite.list_papers()[:12]],
    }


@router.get("/activity")
def get_activity(limit: int = 30) -> dict[str, Any]:
    return {"items": [a.model_dump() for a in repo.sqlite.list_activity(limit=limit)]}


@router.get("/papers")
def list_papers() -> dict[str, Any]:
    return {"papers": [p.model_dump() for p in repo.sqlite.list_papers()]}


@router.get("/papers/{paper_id}/source")
def get_paper_source(paper_id: str):
    papers = {p.id: p for p in repo.sqlite.list_papers()}
    paper = papers.get(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found.")
    if paper.pdf_filename:
        fp = UPLOADS_DIR / paper.pdf_filename
        if fp.exists():
            return FileResponse(fp, media_type="application/pdf", filename=paper.pdf_filename)
    return paper.model_dump()


@router.post("/ingest/demo")
async def ingest_demo_dataset(background_tasks: BackgroundTasks, reset: bool = True) -> dict[str, Any]:
    if pipeline_status.snapshot()["running"]:
        return {"started": False, "pipeline": pipeline_status.snapshot(), "message": "Pipeline already running."}

    async def _task() -> None:
        await run_demo_dataset_pipeline(reset_existing=reset)

    background_tasks.add_task(_task)
    # Give event loop a brief tick so initial state reflects running
    await asyncio.sleep(0.05)
    return {"started": True, "pipeline": pipeline_status.snapshot()}


@router.post("/ingest/upload")
async def upload_pdfs(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one PDF file.")
    if pipeline_status.snapshot()["running"]:
        raise HTTPException(status_code=409, detail="Another ingestion pipeline is currently running.")

    saved: list[tuple[Path, str]] = []
    for f in files:
        orig_name = f.filename or "paper.pdf"
        if not orig_name.lower().endswith((".pdf", ".txt", ".md")):
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {orig_name}. Upload PDF or TXT.")
        safe_name = f"{uuid.uuid4().hex[:8]}_{Path(orig_name).name}"
        dest = UPLOADS_DIR / safe_name
        content = await f.read()
        dest.write_bytes(content)
        saved.append((dest, orig_name))

    async def _task() -> None:
        await run_pdf_upload_pipeline(saved)

    background_tasks.add_task(_task)
    await asyncio.sleep(0.05)
    return {"started": True, "files": [n for _, n in saved], "pipeline": pipeline_status.snapshot()}


@router.get("/arxiv/search")
def arxiv_search_endpoint(q: str = Query(..., min_length=2), limit: int = Query(default=6, ge=1, le=12)) -> dict[str, Any]:
    try:
        results = search_arxiv(q, max_results=limit)
        return {"query": q, "results": results}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach arXiv right now: {exc}")


@router.post("/ingest/arxiv")
async def ingest_arxiv_papers(req: ArxivImportRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    if not req.papers:
        raise HTTPException(status_code=400, detail="Select at least one arXiv paper to import.")
    if pipeline_status.snapshot()["running"]:
        raise HTTPException(status_code=409, detail="Another ingestion pipeline is currently running.")
    records = arxiv_items_to_paper_records(req.papers)
    if not records:
        raise HTTPException(status_code=400, detail="No valid paper abstracts were provided.")

    async def _task() -> None:
        await run_arxiv_import_pipeline(records)

    background_tasks.add_task(_task)
    await asyncio.sleep(0.05)
    return {"started": True, "count": len(records), "pipeline": pipeline_status.snapshot()}


@router.get("/pipeline/status")
def get_pipeline_status() -> dict[str, Any]:
    return pipeline_status.snapshot()


@router.get("/pipeline/stream")
async def stream_pipeline_status():
    """Server-Sent Events endpoint streaming live 5-stage pipeline updates."""

    async def event_gen():
        last_payload = ""
        for _ in range(180):
            snap = pipeline_status.snapshot()
            payload = json.dumps(snap)
            if payload != last_payload:
                yield f"data: {payload}\n\n"
                last_payload = payload
            if not snap["running"] and snap["stage"] in ("done", "idle") and snap["progress_pct"] in (0, 100):
                await asyncio.sleep(0.4)
                break
            await asyncio.sleep(0.3)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.delete("/graph/reset")
def reset_graph() -> dict[str, Any]:
    repo.clear_all()
    repo.log_activity("ingest", "Knowledge Graph cleared by user.", "info")
    return {"ok": True, "kpis": repo.get_kpis()}
