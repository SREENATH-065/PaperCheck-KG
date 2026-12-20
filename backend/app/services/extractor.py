"""LLM structured-output extractor (Groq JSON mode) with offline heuristic fallback."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.config import current_settings
from app.schemas import ExtractedTriple, PaperExtractionResult, PaperRecord, normalize_label
from app.services.llm_client import groq_chat

logger = logging.getLogger(__name__)

EXTRACTION_SYSTEM_PROMPT = """You are PaperCheck KG, an expert scientific knowledge graph extraction engine.
Extract strictly grounded triples adhering to this ontology:
- Node types: Paper, Author, Method, Dataset, Metric
- Predicates (strict domain -> range):
  - authored_by: Paper -> Author
  - uses_method: Paper -> Method
  - evaluates_on: (Paper | Method) -> Dataset
  - reports_metric: (Paper | Method) -> Metric
  - cites: Paper -> Paper
  - improves_on: (Method | Paper) -> (Method | Paper)

Rules:
1. Every triple MUST include `source_snippet` copied VERBATIM from the provided text.
2. Assign calibrated `confidence` in [0.0, 1.0]. Lower confidence (<0.70) if the claim is tentative or implicit.
3. For `reports_metric`, populate `metric_value` (numeric string like "76.4"), `metric_unit` ("%", "F1", "BLEU", etc.), `dataset_context`, and `method_context` whenever mentioned.
4. For `improves_on`, set `dataset_context` if the comparison is tied to a specific benchmark.
5. Never invent facts, datasets, or numbers not explicitly in the text.
"""


def _extract_with_groq(paper: PaperRecord) -> tuple[list[ExtractedTriple], str]:
    """Use Groq (llama-3.3-70b-versatile) JSON mode validated strictly by Pydantic."""
    prompt = (
        f"Paper Title: {paper.title}\n"
        f"Authors: {', '.join(paper.authors)}\n"
        f"Year: {paper.year}\n"
        f"Text:\n{paper.abstract[:6000]}\n\n"
        "Return ONLY valid JSON matching this exact structure:\n"
        '{\n'
        '  "summary": "1-2 sentence synthesis",\n'
        '  "triples": [\n'
        '    {\n'
        '      "subject_label": "string",\n'
        '      "subject_type": "Paper | Author | Method | Dataset | Metric",\n'
        '      "predicate": "authored_by | uses_method | evaluates_on | reports_metric | cites | improves_on",\n'
        '      "object_label": "string",\n'
        '      "object_type": "Paper | Author | Method | Dataset | Metric",\n'
        '      "confidence": 0.92,\n'
        '      "source_snippet": "exact verbatim quote from the Text above",\n'
        '      "metric_value": "76.4 or null",\n'
        '      "metric_unit": "% or null",\n'
        '      "dataset_context": "HotpotQA or null",\n'
        '      "method_context": "GraphRAG or null"\n'
        '    }\n'
        '  ]\n'
        '}'
    )
    raw = groq_chat(
        prompt=prompt,
        system_instruction=EXTRACTION_SYSTEM_PROMPT,
        json_mode=True,
        temperature=0.1,
    )
    data = json.loads(raw)
    # Validate triple-by-triple so one slightly malformed item doesn't discard the whole paper
    validated: list[ExtractedTriple] = []
    for item in data.get("triples", []):
        try:
            if isinstance(item, dict):
                if item.get("subject_label"):
                    item["subject_label"] = normalize_label(str(item["subject_label"]))
                if item.get("object_label"):
                    item["object_label"] = normalize_label(str(item["object_label"]))
                if item.get("dataset_context"):
                    item["dataset_context"] = normalize_label(str(item["dataset_context"]))
                if item.get("method_context"):
                    item["method_context"] = normalize_label(str(item["method_context"]))
                # Skip LLM-emitted authored_by strings that clump multiple authors or boilerplate
                if item.get("predicate") == "authored_by":
                    obj_l = str(item.get("object_label", ""))
                    if "," in obj_l or ";" in obj_l or not obj_l or obj_l.lower() == "unknown author":
                        continue
            validated.append(ExtractedTriple.model_validate(item))
        except Exception as exc:
            logger.debug("Skipped invalid Groq triple in %s: %s", paper.arxiv_id, exc)
    return validated, "groq"


def _extract_offline_heuristic(paper: PaperRecord) -> tuple[list[ExtractedTriple], str]:
    """Deterministic pattern-based extractor when no GROQ_API_KEY is configured."""
    text = paper.abstract
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    triples: list[ExtractedTriple] = []

    known_datasets = [
        "HotpotQA", "ImageNet", "GLUE", "SuperGLUE", "SQuAD 2.0", "SQuAD",
        "Natural Questions", "PopQA", "GSM8K", "MMLU", "TriviaQA", "SciERC",
        "MultiHop-RAG", "2WikiMultiHopQA", "MS MARCO", "Cora", "PubHealth",
        "Anthropic HH", "WebQSP", "MTEB", "CWQ", "WikiBio", "WebNLG", "CIFAR-10",
    ]
    known_metrics = [
        "Top-1 Accuracy", "Exact Match", "Accuracy", "F1", "BLEU",
        "Win Rate", "NDCG@10", "MRR@10", "ROUGE-L", "AUC-PR", "AUC", "MAP",
    ]

    primary_method: str | None = None
    for s in sentences:
        # Match "we propose/introduce/present X"
        m = re.search(
            r"\b(?:we\s+(?:propose|introduce|present|develop)|our\s+(?:method|model|framework)\s+is)\s+(?:the\s+|a\s+|an\s+)?([A-Z][A-Za-z0-9\-+/ ]{1,36}?)(?=[,.;]|\s+(?:which|that|to|for|with|and|on|in|based)\b)",
            s,
        )
        if m:
            candidate = m.group(1).strip()
            if 2 <= len(candidate) <= 40:
                primary_method = candidate
                try:
                    triples.append(
                        ExtractedTriple(
                            subject_label=paper.title,
                            subject_type="Paper",
                            predicate="uses_method",
                            object_label=candidate,
                            object_type="Method",
                            confidence=0.84,
                            source_snippet=s[:400],
                            method_context=candidate,
                        )
                    )
                except ValueError:
                    pass
                break

    found_datasets: list[str] = []
    for ds in known_datasets:
        for s in sentences:
            if re.search(rf"\b{re.escape(ds)}\b", s, re.IGNORECASE):
                found_datasets.append(ds)
                try:
                    triples.append(
                        ExtractedTriple(
                            subject_label=primary_method or paper.title,
                            subject_type="Method" if primary_method else "Paper",
                            predicate="evaluates_on",
                            object_label=ds,
                            object_type="Dataset",
                            confidence=0.86 if primary_method else 0.78,
                            source_snippet=s[:400],
                            dataset_context=ds,
                            method_context=primary_method,
                        )
                    )
                except ValueError:
                    pass
                break

    # Extract numeric metric claims
    for s in sentences:
        for metric in known_metrics:
            pat = rf"(\d{{1,3}}(?:\.\d{{1,2}})?)\s*(%)?\s*{re.escape(metric)}"
            mm = re.search(pat, s, re.IGNORECASE)
            if mm:
                val, unit = mm.group(1), mm.group(2) or metric
                ds_ctx = next((d for d in found_datasets if d.lower() in s.lower()), found_datasets[0] if found_datasets else None)
                try:
                    triples.append(
                        ExtractedTriple(
                            subject_label=primary_method or paper.title,
                            subject_type="Method" if primary_method else "Paper",
                            predicate="reports_metric",
                            object_label=metric,
                            object_type="Metric",
                            confidence=0.82 if primary_method else 0.68,
                            source_snippet=s[:400],
                            metric_value=val,
                            metric_unit=unit,
                            dataset_context=ds_ctx,
                            method_context=primary_method,
                        )
                    )
                except ValueError:
                    pass

        # Extract "improves on / outperforms X"
        im = re.search(
            r"\b(?:improves?\s+on|outperforms?|surpasses?)\s+([A-Z][A-Za-z0-9\-+/ ]{1,28}?)(?=[,.;]|\s+(?:by|on|in|across|with|and|while)\b)",
            s,
        )
        if im and primary_method:
            baseline = im.group(1).strip()
            if baseline.lower() != primary_method.lower() and len(baseline) >= 2:
                ds_ctx = next((d for d in found_datasets if d.lower() in s.lower()), None)
                try:
                    triples.append(
                        ExtractedTriple(
                            subject_label=primary_method,
                            subject_type="Method",
                            predicate="improves_on",
                            object_label=baseline,
                            object_type="Method",
                            confidence=0.76,
                            source_snippet=s[:400],
                            dataset_context=ds_ctx,
                            method_context=primary_method,
                        )
                    )
                except ValueError:
                    pass

    return triples, "heuristic_offline"


def extract_triples_for_paper(
    paper: PaperRecord,
    cached_triples: list[dict[str, Any]] | None = None,
) -> tuple[list[ExtractedTriple], str]:
    """Validate cached triples via Pydantic, or run Groq / offline extraction."""
    validated: list[ExtractedTriple] = []

    if cached_triples is not None:
        for raw in cached_triples:
            try:
                validated.append(ExtractedTriple.model_validate(raw))
            except Exception as exc:
                logger.warning("Rejected invalid cached triple in %s: %s", paper.arxiv_id, exc)
        # Always add authored_by triples from paper metadata
        _append_author_triples(paper, validated)
        return validated, "arxiv_cache_pydantic"

    engine = "heuristic_offline"
    if current_settings.groq_api_key:
        try:
            validated, engine = _extract_with_groq(paper)
        except Exception as exc:
            logger.warning("Groq extraction failed (%s), falling back to heuristic extractor", exc)
    if not validated:
        validated, engine = _extract_offline_heuristic(paper)

    _append_author_triples(paper, validated)
    return validated, engine


def _append_author_triples(paper: PaperRecord, triples: list[ExtractedTriple]) -> None:
    existing_authors = {
        normalize_label(t.object_label).lower() for t in triples if t.predicate == "authored_by"
    }
    for author in paper.authors:
        clean = normalize_label(author)
        if not clean or clean.lower() == "unknown author" or clean.lower() in existing_authors:
            continue
        existing_authors.add(clean.lower())
        triples.append(
            ExtractedTriple(
                subject_label=paper.title,
                subject_type="Paper",
                predicate="authored_by",
                object_label=clean,
                object_type="Author",
                confidence=0.99,
                source_snippet=f"Authors listed in metadata: {', '.join(paper.authors)}",
            )
        )
