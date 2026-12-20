"""Pydantic ontology & schema validation for PaperCheck KG."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

NodeType = Literal["Paper", "Author", "Method", "Dataset", "Metric"]
EdgeType = Literal[
    "authored_by",
    "uses_method",
    "evaluates_on",
    "reports_metric",
    "cites",
    "improves_on",
]
TrustStatus = Literal["verified", "pending", "flagged", "contradiction", "rejected"]
MergeStatus = Literal["proposed", "confirmed", "rejected"]

ALLOWED_NODE_TYPES: tuple[NodeType, ...] = (
    "Paper",
    "Author",
    "Method",
    "Dataset",
    "Metric",
)
ALLOWED_EDGE_TYPES: tuple[EdgeType, ...] = (
    "authored_by",
    "uses_method",
    "evaluates_on",
    "reports_metric",
    "cites",
    "improves_on",
)

# Domain / range ontology constraints enforced at extraction & validation time.
VALID_EDGE_RULES: dict[EdgeType, tuple[set[NodeType], set[NodeType]]] = {
    "authored_by": ({"Paper"}, {"Author"}),
    "uses_method": ({"Paper"}, {"Method"}),
    "evaluates_on": ({"Paper", "Method"}, {"Dataset"}),
    "reports_metric": ({"Paper", "Method"}, {"Metric"}),
    "cites": ({"Paper"}, {"Paper"}),
    "improves_on": ({"Method", "Paper"}, {"Method", "Paper"}),
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


BOILERPLATE_PREFIX_RE = re.compile(
    r"^\s*(?:paper\s+)?(?:title|authors?|abstract|summary|keywords?|index\s+terms|venue)\s*[:\-–—]\s*",
    re.IGNORECASE,
)


def strip_boilerplate_prefix(label: str) -> str:
    """Repeatedly strip leading metadata prefixes like 'Title:', 'Authors:', 'Abstract:'."""
    text = label.strip()
    while True:
        cleaned = BOILERPLATE_PREFIX_RE.sub("", text, count=1).strip()
        if cleaned == text:
            break
        text = cleaned
    return text


def normalize_label(label: str) -> str:
    """Normalize an entity label for canonical matching."""
    text = strip_boilerplate_prefix(label)
    text = re.sub(r"\s+", " ", text)
    text = text.replace("–", "-").replace("—", "-")
    return text.strip(" \t\r\n\"'")


def canonical_key(node_type: str, label: str) -> str:
    text = normalize_label(label).lower()
    text = re.sub(r"[^a-z0-9\s\-+./]", "", text)
    text = re.sub(r"[-_/]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return f"{node_type.lower()}::{text}"


def make_node_id(node_type: str, label: str) -> str:
    key = canonical_key(node_type, label)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", key.split("::", 1)[-1]).strip("-")[:28] or "entity"
    return f"{node_type.lower()}:{slug}-{digest}"


def make_edge_id(
    source_id: str,
    predicate: str,
    target_id: str,
    paper_id: str,
    metric_value: str | None = None,
) -> str:
    raw = f"{source_id}|{predicate}|{target_id}|{paper_id}|{metric_value or ''}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:14]
    return f"edge:{digest}"


# ---------------------------------------------------------------------------
# LLM Structured Output Schemas (for Groq JSON mode validated by Pydantic)
# ---------------------------------------------------------------------------


class ExtractedTriple(BaseModel):
    subject_label: str = Field(..., min_length=1, max_length=200)
    subject_type: NodeType
    predicate: EdgeType
    object_label: str = Field(..., min_length=1, max_length=200)
    object_type: NodeType
    confidence: float = Field(..., ge=0.0, le=1.0)
    source_snippet: str = Field(
        ...,
        min_length=5,
        max_length=1200,
        description="Exact verbatim quote from the paper supporting this claim.",
    )
    metric_value: str | None = Field(
        default=None,
        description="Numeric score/value if this triple reports or compares a metric (e.g. '91.4').",
    )
    metric_unit: str | None = Field(
        default=None,
        description="Unit for metric_value if applicable (e.g. '%', 'F1', 'BLEU', 'EM', 'ms').",
    )
    dataset_context: str | None = Field(
        default=None,
        description="Dataset on which this metric or improvement claim was measured.",
    )
    method_context: str | None = Field(
        default=None,
        description="Method to which this metric belongs, if predicate is on Paper->Metric.",
    )

    @field_validator("subject_label", "object_label", "source_snippet")
    @classmethod
    def strip_text(cls, v: str) -> str:
        return v.strip()

    @model_validator(mode="after")
    def validate_ontology_rule(self) -> "ExtractedTriple":
        allowed_src, allowed_dst = VALID_EDGE_RULES[self.predicate]
        if self.subject_type not in allowed_src or self.object_type not in allowed_dst:
            raise ValueError(
                f"Invalid ontology triple: ({self.subject_type})-[:{self.predicate}]->({self.object_type}). "
                f"Allowed: {sorted(allowed_src)} -> {sorted(allowed_dst)}"
            )
        return self


class PaperExtractionResult(BaseModel):
    """Structured extraction bundle returned by LLM for a single paper."""

    triples: list[ExtractedTriple] = Field(default_factory=list)
    summary: str = Field(default="", description="1-2 sentence synthesis of the paper.")


# ---------------------------------------------------------------------------
# Stored Graph Entities
# ---------------------------------------------------------------------------


class PaperRecord(BaseModel):
    id: str
    arxiv_id: str
    title: str
    abstract: str
    authors: list[str] = Field(default_factory=list)
    year: int = 2024
    venue: str = "arXiv"
    category: str = "cs.CL"
    url: str
    source: str = "arxiv_cache"  # "arxiv_cache" | "pdf_upload"
    pdf_filename: str | None = None
    ingested_at: str = Field(default_factory=utc_now_iso)


class GraphNode(BaseModel):
    id: str
    label: str
    node_type: NodeType
    canonical_key: str
    aliases: list[str] = Field(default_factory=list)
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source_id: str
    target_id: str
    predicate: EdgeType
    confidence: float = Field(..., ge=0.0, le=1.0)
    source_snippet: str
    paper_id: str
    paper_title: str = ""
    paper_url: str
    paper_year: int | None = None
    status: TrustStatus = "pending"
    metric_value: str | None = None
    metric_unit: str | None = None
    dataset_context: str | None = None
    method_context: str | None = None
    flag_reason: str | None = None
    conflict_type: str | None = None  # "metric_contradiction" | "low_confidence" | "snippet_mismatch" | "competing_claim"
    conflict_with_edge_id: str | None = None
    reviewed_by: str | None = None
    updated_at: str = Field(default_factory=utc_now_iso)


class EntityMergeRecord(BaseModel):
    id: str
    node_type: NodeType
    alias_label: str
    canonical_label: str
    alias_node_id: str
    canonical_node_id: str
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    method: str = "embedding_cosine"
    status: MergeStatus = "confirmed"
    reason: str = ""
    created_at: str = Field(default_factory=utc_now_iso)


class ActivityEvent(BaseModel):
    id: str
    category: str  # "ingest" | "dedup" | "verify" | "contradiction" | "review" | "query"
    message: str
    severity: Literal["info", "success", "warning", "error"] = "info"
    created_at: str = Field(default_factory=utc_now_iso)


# ---------------------------------------------------------------------------
# API Request / Response Models
# ---------------------------------------------------------------------------


class ReviewActionRequest(BaseModel):
    action: Literal["approve", "flag", "reject", "edit"]
    note: str | None = None
    # Optional fields for inline edit
    predicate: EdgeType | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    source_snippet: str | None = None
    metric_value: str | None = None
    metric_unit: str | None = None
    status: TrustStatus | None = None


class MergeActionRequest(BaseModel):
    action: Literal["confirm", "reject"]


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1)
    mode: Literal["natural_language", "cypher", "preset"] = "natural_language"
    preset_id: str | None = None


class SettingsUpdateRequest(BaseModel):
    neo4j_uri: str | None = None
    neo4j_username: str | None = None
    neo4j_password: str | None = None
    neo4j_database: str | None = None
    groq_api_key: str | None = None
    groq_model: str | None = None
    dedup_similarity_threshold: float | None = Field(default=None, ge=0.5, le=0.99)
    confidence_threshold: float | None = Field(default=None, ge=0.1, le=0.99)
    embedding_model: str | None = None
