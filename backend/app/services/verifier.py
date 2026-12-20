"""Verification layer: snippet grounding, confidence gating & contradiction detection."""

from __future__ import annotations

import re
from collections import defaultdict

from app.config import current_settings
from app.schemas import GraphEdge, GraphNode, PaperRecord, normalize_label

_PERCENT_RE = re.compile(r"(-?\d{1,3}(?:\.\d{1,2})?)\s*%")
_NUMBER_RE = re.compile(r"(-?\d+(?:\.\d+)?)")


def _parse_float(value: str | None) -> float | None:
    if not value:
        return None
    m = _NUMBER_RE.search(str(value))
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def _extract_numeric_score(edge: GraphEdge) -> tuple[float | None, str]:
    """Extract numeric score from edge.metric_value or fallback to source_snippet."""
    if edge.metric_value:
        val = _parse_float(edge.metric_value)
        if val is not None:
            return val, edge.metric_unit or ("%" if "%" in str(edge.metric_value) else "")
    snippet = edge.source_snippet or ""
    pm = _PERCENT_RE.search(snippet)
    if pm:
        val = _parse_float(pm.group(1))
        if val is not None:
            edge.metric_value = pm.group(1)
            edge.metric_unit = "%"
            return val, "%"
    nm = re.search(r"\b(\d{1,3}\.\d{1,2})\b", snippet)
    if nm:
        val = _parse_float(nm.group(1))
        if val is not None:
            edge.metric_value = nm.group(1)
            return val, edge.metric_unit or ""
    return None, edge.metric_unit or ""


def _snippet_grounded(edge: GraphEdge, paper: PaperRecord | None) -> bool:
    """Check whether source_snippet actually appears in the paper abstract/metadata."""
    if not paper:
        return True
    if edge.predicate == "authored_by":
        return True
    snippet = re.sub(r"\s+", " ", edge.source_snippet.lower()).strip()
    if len(snippet) < 8:
        return False
    haystack = re.sub(r"\s+", " ", (paper.title + " " + paper.abstract).lower())
    if snippet in haystack:
        return True
    # Allow minor punctuation/whitespace difference via word anchor overlap
    words = [w for w in re.findall(r"[a-z0-9]+", snippet) if len(w) > 2]
    if len(words) < 4:
        return False
    hits = sum(1 for w in words if w in haystack)
    return (hits / len(words)) >= 0.78


def verify_and_flag_edges(
    edges: list[GraphEdge],
    nodes: dict[str, GraphNode],
    papers: dict[str, PaperRecord],
) -> tuple[list[GraphEdge], int, int]:
    """
    Apply trust verification rules to all edges:
    1. Snippet grounding check (flag mismatches)
    2. Confidence thresholding (flag < threshold, pending threshold–0.84, verified >= 0.85)
    3. Cross-paper contradiction detection on same (canonical_method, canonical_dataset, metric_name)
       when two distinct papers report numeric values differing by more than contradiction_diff_threshold (default 5.0).
    Returns (edges, contradiction_pairs, low_conf_count).
    """
    conf_thresh = current_settings.confidence_threshold
    diff_thresh = current_settings.contradiction_diff_threshold
    low_conf_count = 0

    # Build alias -> canonical label lookup so method_context / dataset_context also canonicalize!
    alias_to_canonical: dict[tuple[str, str], str] = {}
    for n in nodes.values():
        if n.node_type in ("Method", "Dataset", "Metric"):
            canon_clean = normalize_label(n.label)
            alias_to_canonical[(n.node_type, canon_clean.lower())] = canon_clean
            for al in n.aliases:
                al_clean = normalize_label(al).lower()
                if al_clean:
                    alias_to_canonical[(n.node_type, al_clean)] = canon_clean

    def _canonicalize_name(node_type: str, raw: str) -> str:
        clean = normalize_label(raw)
        if not clean:
            return ""
        return alias_to_canonical.get((node_type, clean.lower()), clean)

    # Index each paper's canonical methods and datasets as fallback context
    paper_methods: dict[str, list[str]] = defaultdict(list)
    paper_datasets: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        if e.predicate == "uses_method" and e.target_id in nodes:
            paper_methods[e.paper_id].append(normalize_label(nodes[e.target_id].label))
        elif e.predicate == "evaluates_on" and e.target_id in nodes:
            paper_datasets[e.paper_id].append(normalize_label(nodes[e.target_id].label))

    for edge in edges:
        paper = papers.get(edge.paper_id)
        grounded = _snippet_grounded(edge, paper)

        # Preserve manually reviewed statuses on re-runs
        if edge.reviewed_by:
            continue

        if not grounded:
            edge.status = "flagged"
            edge.conflict_type = "snippet_mismatch"
            edge.flag_reason = "Source snippet could not be matched verbatim against the paper text."
            low_conf_count += 1
        elif edge.confidence < conf_thresh:
            edge.status = "flagged"
            edge.conflict_type = "low_confidence"
            edge.flag_reason = (
                f"Extraction confidence ({edge.confidence:.2f}) is below threshold ({conf_thresh:.2f})."
            )
            low_conf_count += 1
        elif edge.confidence < 0.85:
            edge.status = "pending"
            edge.conflict_type = None
            edge.flag_reason = None
        else:
            edge.status = "verified"
            edge.conflict_type = None
            edge.flag_reason = None

    # Contradiction Detection: group reports_metric by (canonical_method, canonical_dataset, metric_name)
    groups: dict[tuple[str, str, str], list[tuple[GraphEdge, float, str]]] = defaultdict(list)
    for edge in edges:
        if edge.predicate != "reports_metric":
            continue
        val, unit = _extract_numeric_score(edge)
        if val is None:
            continue

        src_node = nodes.get(edge.source_id)
        dst_node = nodes.get(edge.target_id)

        # Resolve canonical method (prefer Method source node, else method_context, else paper's uses_method)
        if src_node and src_node.node_type == "Method":
            method_label = _canonicalize_name("Method", src_node.label)
        elif edge.method_context:
            method_label = _canonicalize_name("Method", edge.method_context)
        elif paper_methods.get(edge.paper_id):
            method_label = _canonicalize_name("Method", paper_methods[edge.paper_id][0])
        else:
            method_label = ""

        # Resolve canonical dataset (prefer dataset_context, else paper's evaluates_on)
        if edge.dataset_context:
            dataset_label = _canonicalize_name("Dataset", edge.dataset_context)
        elif paper_datasets.get(edge.paper_id):
            dataset_label = _canonicalize_name("Dataset", paper_datasets[edge.paper_id][0])
        else:
            dataset_label = "unspecified"

        metric_label = _canonicalize_name("Metric", dst_node.label if dst_node else "")
        if not method_label or not metric_label:
            continue

        # Backfill canonical context onto the edge for clean UI display
        edge.method_context = method_label
        if dataset_label != "unspecified":
            edge.dataset_context = dataset_label

        method_key = re.sub(r"[^a-z0-9]+", "", method_label.lower())
        dataset_key = re.sub(r"[^a-z0-9]+", "", dataset_label.lower())
        metric_key = re.sub(r"[^a-z0-9]+", "", metric_label.lower())
        groups[(method_key, dataset_key, metric_key)].append((edge, val, unit))

    contradiction_pairs = 0
    for (method_k, dataset_k, metric_k), grp in groups.items():
        if len(grp) < 2:
            continue
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                e1, v1, u1 = grp[i]
                e2, v2, u2 = grp[j]
                if e1.paper_id == e2.paper_id:
                    continue
                diff = abs(v1 - v2)
                if diff > diff_thresh:
                    contradiction_pairs += 1
                    src_label = e1.method_context or (nodes[e1.source_id].label if e1.source_id in nodes else method_k)
                    metric_label = nodes[e1.target_id].label if e1.target_id in nodes else metric_k
                    ds_label = e1.dataset_context or dataset_k
                    unit1 = u1 or ""
                    unit2 = u2 or ""

                    if not e1.reviewed_by:
                        e1.status = "contradiction"
                        e1.conflict_type = "metric_contradiction"
                        e1.conflict_with_edge_id = e2.id
                        e1.flag_reason = (
                            f"Metric conflict on {src_label} / {ds_label}: reports {e1.metric_value}{unit1} "
                            f"{metric_label} vs. {e2.metric_value}{unit2} in another paper (Δ = {diff:.1f})."
                        )
                    if not e2.reviewed_by:
                        e2.status = "contradiction"
                        e2.conflict_type = "metric_contradiction"
                        e2.conflict_with_edge_id = e1.id
                        e2.flag_reason = (
                            f"Metric conflict on {src_label} / {ds_label}: reports {e2.metric_value}{unit2} "
                            f"{metric_label} vs. {e1.metric_value}{unit1} in another paper (Δ = {diff:.1f})."
                        )

    return edges, contradiction_pairs, low_conf_count
