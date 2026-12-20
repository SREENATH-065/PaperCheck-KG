"""Runtime configuration for PaperCheck KG."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")

RUNTIME_CONFIG_PATH = DATA_DIR / "runtime_settings.json"
SQLITE_DB_PATH = DATA_DIR / "papercheck.db"
PAPERS_JSON_PATH = DATA_DIR / "papers.json"
UPLOADS_DIR = DATA_DIR / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


class AppSettings(BaseModel):
    neo4j_uri: str = Field(default_factory=lambda: os.getenv("NEO4J_URI", ""))
    neo4j_username: str = Field(default_factory=lambda: os.getenv("NEO4J_USERNAME", "neo4j"))
    neo4j_password: str = Field(default_factory=lambda: os.getenv("NEO4J_PASSWORD", ""))
    neo4j_database: str = Field(default_factory=lambda: os.getenv("NEO4J_DATABASE", "neo4j"))

    groq_api_key: str = Field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    groq_model: str = Field(default_factory=lambda: os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"))

    dedup_similarity_threshold: float = Field(
        default_factory=lambda: float(os.getenv("DEDUP_SIMILARITY_THRESHOLD", "0.85")),
        ge=0.5,
        le=0.99,
    )
    confidence_threshold: float = Field(
        default_factory=lambda: float(os.getenv("CONFIDENCE_THRESHOLD", "0.72")),
        ge=0.1,
        le=0.99,
    )
    contradiction_diff_threshold: float = Field(
        default_factory=lambda: float(os.getenv("CONTRADICTION_DIFF_THRESHOLD", "5.0")),
        ge=0.1,
        le=100.0,
    )
    embedding_model: str = Field(
        default_factory=lambda: os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
            ).split(",")
            if o.strip()
        ]
    )

    def public_dict(self) -> dict[str, Any]:
        return {
            "neo4j_uri": self.neo4j_uri,
            "neo4j_username": self.neo4j_username,
            "neo4j_password_set": bool(self.neo4j_password),
            "neo4j_database": self.neo4j_database,
            "groq_api_key_set": bool(self.groq_api_key),
            "groq_model": self.groq_model,
            "dedup_similarity_threshold": self.dedup_similarity_threshold,
            "confidence_threshold": self.confidence_threshold,
            "embedding_model": self.embedding_model,
        }

    def active_llm_label(self) -> str:
        if self.groq_api_key:
            return f"Groq ({self.groq_model})"
        return "Offline Pydantic / Heuristic Mode"


def load_settings() -> AppSettings:
    settings = AppSettings()
    if RUNTIME_CONFIG_PATH.exists():
        try:
            saved = json.loads(RUNTIME_CONFIG_PATH.read_text(encoding="utf-8"))
            for key, value in saved.items():
                if hasattr(settings, key) and value is not None:
                    # Keep env secrets if saved secret is empty string explicitly omitted
                    if key in ("neo4j_password", "groq_api_key") and value == "__UNCHANGED__":
                        continue
                    setattr(settings, key, value)
        except Exception:
            pass
    return settings


def save_settings(settings: AppSettings) -> None:
    data = settings.model_dump()
    RUNTIME_CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


current_settings = load_settings()
