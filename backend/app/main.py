"""PaperCheck KG — FastAPI Application Entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import dashboard, export, graph, query, review, settings
from app.config import PROJECT_ROOT, current_settings
from app.db import repo
from app.services.pipeline import run_demo_dataset_pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Seed the cached 60-paper arXiv dataset automatically on first launch
    # so every screen is immediately populated for demos.
    try:
        if repo.sqlite.get_kpis()["papers"] == 0:
            logger.info("Empty database detected — seeding 60-paper cached arXiv dataset...")
            await run_demo_dataset_pipeline(reset_existing=False)
    except Exception as exc:
        logger.warning("Initial auto-seed skipped: %s", exc)
    yield
    repo.close()


app = FastAPI(
    title="PaperCheck KG API",
    description="Verified Research Paper Knowledge Graph Construction & Verification Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=current_settings.cors_origins + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(export.router)
app.include_router(graph.router)
app.include_router(review.router)
app.include_router(query.router)
app.include_router(settings.router)

FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


@app.get("/api")
def api_info():
    return {
        "name": "PaperCheck KG",
        "version": "1.0.0",
        "docs": "/docs",
        "storage": repo.connection_status(),
    }


if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"detail": "Not Found"}
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
else:
    @app.get("/")
    def root():
        return {
            "name": "PaperCheck KG",
            "version": "1.0.0",
            "docs": "/docs",
            "storage": repo.connection_status(),
        }
