"""Settings & Neo4j / Groq configuration routes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter

from app.config import current_settings, save_settings
from app.db import repo
from app.schemas import SettingsUpdateRequest
from app.services.deduplicator import active_embedding_engine

router = APIRouter(prefix="/api/settings", tags=["settings"])

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "db" / "schema.cypher"


@router.get("")
def get_settings() -> dict[str, Any]:
    return {
        "settings": current_settings.public_dict(),
        "storage": repo.connection_status(),
        "embedding_engine": active_embedding_engine(),
        "llm_mode": current_settings.active_llm_label(),
        "schema_cypher": SCHEMA_PATH.read_text(encoding="utf-8") if SCHEMA_PATH.exists() else "",
    }


@router.put("")
def update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
    neo_changed = False
    for field in (
        "neo4j_uri",
        "neo4j_username",
        "neo4j_password",
        "neo4j_database",
        "groq_api_key",
        "groq_model",
        "dedup_similarity_threshold",
        "confidence_threshold",
        "embedding_model",
    ):
        val = getattr(req, field)
        if val is None:
            continue
        if field in ("neo4j_password", "groq_api_key") and val == "":
            # Keep existing secret if left blank in UI form
            continue
        setattr(current_settings, field, val)
        if field.startswith("neo4j_"):
            neo_changed = True

    save_settings(current_settings)

    neo_msg = None
    if neo_changed:
        _, neo_msg = repo.reconfigure_neo4j(
            current_settings.neo4j_uri,
            current_settings.neo4j_username,
            current_settings.neo4j_password,
            current_settings.neo4j_database,
        )
        repo.log_activity("verify", neo_msg, "success" if repo.neo4j.connected else "warning")

    return {
        "settings": current_settings.public_dict(),
        "storage": repo.connection_status(),
        "message": neo_msg or "Settings saved successfully.",
    }


@router.post("/test-neo4j")
def test_neo4j() -> dict[str, Any]:
    ok, msg = repo.reconfigure_neo4j(
        current_settings.neo4j_uri,
        current_settings.neo4j_username,
        current_settings.neo4j_password,
        current_settings.neo4j_database,
    )
    return {"connected": ok, "message": msg, "storage": repo.connection_status()}
