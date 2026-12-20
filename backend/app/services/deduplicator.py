"""Entity deduplication using sentence-transformers embeddings (with fast local fallback)."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from collections import Counter
from typing import Any

from app.config import current_settings
from app.schemas import (
    EntityMergeRecord,
    GraphNode,
    NodeType,
    normalize_label,
    utc_now_iso,
)

logger = logging.getLogger(__name__)

# Curated scientific alias hints that boost semantic similarity when models aren't loaded
KNOWN_ALIAS_GROUPS: list[set[str]] = [
    {"graphrag", "graph-based rag", "graph rag"},
    {"lora", "low-rank adaptation", "low rank adaptation"},
    {"dpo", "direct preference optimization"},
    {"cot", "cot prompting", "chain-of-thought", "chain of thought", "chain-of-thought prompting"},
    {"vit", "vision transformer"},
    {"resnet-50", "resnet50", "resnet 50"},
    {"rag", "retrieval-augmented generation", "naive rag"},
    {"bert-large", "bert large"},
    {"imagenet", "imagenet-1k", "imagenet 1k"},
]

_ST_MODEL: Any = None
_ST_ATTEMPTED = False


def _get_sentence_transformer() -> Any:
    global _ST_MODEL, _ST_ATTEMPTED
    if _ST_ATTEMPTED:
        return _ST_MODEL
    _ST_ATTEMPTED = True
    try:
        from sentence_transformers import SentenceTransformer

        _ST_MODEL = SentenceTransformer(current_settings.embedding_model)
        logger.info("Loaded sentence-transformers model: %s", current_settings.embedding_model)
    except Exception as exc:
        logger.info("sentence-transformers unavailable (%s); using hybrid local cosine matcher.", exc)
        _ST_MODEL = None
    return _ST_MODEL


def active_embedding_engine() -> str:
    if _ST_MODEL is not None:
        return f"sentence-transformers ({current_settings.embedding_model})"
    return "hybrid-tfidf-cosine (local fast mode)"


def _char_ngram_vector(text: str, n: int = 3) -> Counter[str]:
    clean = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    clean = re.sub(r"\s+", " ", clean).strip()
    padded = f" {clean} "
    grams = [padded[i : i + n] for i in range(max(0, len(padded) - n + 1))]
    tokens = clean.split()
    return Counter(grams + [f"tok:{t}" for t in tokens])


def _cosine_counter(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    num = sum(a[k] * b[k] for k in common)
    den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return (num / den) if den > 0 else 0.0


def _is_initial_author_match(a: str, b: str) -> tuple[bool, float]:
    """Detect pairs like 'K. He' <-> 'Kaiming He' or 'A. Sharma' <-> 'Arjun Sharma'."""
    na = normalize_label(a).lower()
    nb = normalize_label(b).lower()
    ta = re.sub(r"[.]", "", na).split()
    tb = re.sub(r"[.]", "", nb).split()
    if len(ta) < 2 or len(tb) < 2:
        return False, 0.0
    if ta[-1] != tb[-1]:
        return False, 0.0
    f1, f2 = ta[0], tb[0]
    if f1 == f2:
        return True, 0.96
    if (len(f1) == 1 and f2.startswith(f1)) or (len(f2) == 1 and f1.startswith(f2)):
        return True, 0.92
    return False, 0.0


def _is_acronym_or_alias_match(a: str, b: str) -> tuple[bool, float]:
    la = normalize_label(a).lower()
    lb = normalize_label(b).lower()
    if la == lb:
        return True, 1.0

    # Check alphanumeric collapse ("ResNet-50" vs "ResNet50")
    ca = re.sub(r"[^a-z0-9]", "", la)
    cb = re.sub(r"[^a-z0-9]", "", lb)
    if ca and ca == cb:
        return True, 0.97

    # Check curated domain alias clusters
    for group in KNOWN_ALIAS_GROUPS:
        if la in group and lb in group:
            # Keep "Naive RAG" separate from "RAG" when comparing baseline claims
            if {la, lb} == {"naive rag", "rag"}:
                continue
            return True, 0.93

    # Check acronym expansion (e.g., "ViT" vs "Vision Transformer")
    short, long_ = (la, lb) if len(la) <= len(lb) else (lb, la)
    if 2 <= len(short) <= 6 and " " not in short:
        words = [w for w in re.split(r"[\s\-]+", long_) if w]
        if len(words) >= 2:
            acronym = "".join(w[0] for w in words)
            if short == acronym:
                return True, 0.90

    return False, 0.0


def _compute_pairwise_similarity(
    nodes: list[GraphNode],
) -> tuple[list[tuple[int, int, float, str]], str]:
    """Return candidate pairs (i, j, score, reason) above similarity threshold."""
    threshold = current_settings.dedup_similarity_threshold
    pairs: list[tuple[int, int, float, str]] = []
    if len(nodes) < 2:
        return pairs, active_embedding_engine()

    st_model = _get_sentence_transformer()
    if st_model is not None:
        texts = [f"{n.node_type}: {n.label}" for n in nodes]
        vecs = st_model.encode(texts, normalize_embeddings=True)
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                sim = float((vecs[i] * vecs[j]).sum())
                reason = "embedding_cosine"
                # Boost exact author-initial / acronym cases
                if nodes[i].node_type == "Author":
                    ok, score = _is_initial_author_match(nodes[i].label, nodes[j].label)
                    if ok and score > sim:
                        sim, reason = score, "author_initial_match"
                else:
                    ok, score = _is_acronym_or_alias_match(nodes[i].label, nodes[j].label)
                    if ok and score > sim:
                        sim, reason = score, "acronym_alias_match"
                if sim >= threshold:
                    pairs.append((i, j, round(min(0.99, sim), 3), reason))
        return pairs, active_embedding_engine()

    # Fast local fallback: char n-gram cosine + domain/author alias matching
    norm_labels = [normalize_label(n.label) for n in nodes]
    vectors = [_char_ngram_vector(lbl) for lbl in norm_labels]
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            a, b = nodes[i], nodes[j]
            la, lb = norm_labels[i], norm_labels[j]
            sim = _cosine_counter(vectors[i], vectors[j])
            reason = "tfidf_char_cosine"
            if a.node_type == "Author":
                ok, score = _is_initial_author_match(la, lb)
                if ok and score > sim:
                    sim, reason = score, "author_initial_match"
            else:
                ok, score = _is_acronym_or_alias_match(la, lb)
                if ok and score > sim:
                    sim, reason = score, "alias_or_acronym"
            # Avoid false positives between distinct numbered variants (e.g. "LLaMA-2 7B" vs "LLaMA-2 70B", "T5-11B")
            if a.node_type == "Method":
                nums_a = set(re.findall(r"\d+", a.label))
                nums_b = set(re.findall(r"\d+", b.label))
                if nums_a and nums_b and nums_a != nums_b and re.sub(r"[^a-z0-9]", "", a.label.lower()) != re.sub(r"[^a-z0-9]", "", b.label.lower()):
                    continue
            if sim >= threshold:
                pairs.append((i, j, round(min(0.99, sim), 3), reason))
    return pairs, active_embedding_engine()


def _choose_canonical(a: GraphNode, b: GraphNode) -> tuple[GraphNode, GraphNode]:
    """Pick the richer, more standard label as canonical (e.g., 'Kaiming He' over 'K. He')."""
    def score(n: GraphNode) -> tuple[int, int, int]:
        has_dot = -1 if "." in n.label and len(n.label.split()[0]) <= 2 else 1
        # Prefer capitalized/shorter acronym only when comparing e.g. GraphRAG vs graph-based RAG
        is_known_canonical = 1 if n.label in ("GraphRAG", "LoRA", "DPO", "Chain-of-Thought", "Vision Transformer", "ResNet-50", "ImageNet", "BERT-Large") else 0
        return (is_known_canonical, has_dot, len(n.label))

    return (a, b) if score(a) >= score(b) else (b, a)


def deduplicate_nodes(
    nodes: dict[str, GraphNode],
) -> tuple[dict[str, GraphNode], dict[str, str], list[EntityMergeRecord], str]:
    """Cluster similar nodes of the same type and return merge redirects & logs."""
    by_type: dict[NodeType, list[GraphNode]] = {}
    for n in nodes.values():
        if n.node_type in ("Author", "Method", "Dataset", "Metric"):
            by_type.setdefault(n.node_type, []).append(n)

    redirects: dict[str, str] = {}
    merges: list[EntityMergeRecord] = []
    engine_name = active_embedding_engine()

    for ntype, group in by_type.items():
        if len(group) < 2:
            continue
        pairs, engine_name = _compute_pairwise_similarity(group)
        # Union-find / greedy merge ordered by highest similarity
        pairs.sort(key=lambda x: x[2], reverse=True)
        for i, j, sim, reason in pairs:
            na, nb = group[i], group[j]
            # Resolve already redirected ids
            root_a = na.id
            while root_a in redirects:
                root_a = redirects[root_a]
            root_b = nb.id
            while root_b in redirects:
                root_b = redirects[root_b]
            if root_a == root_b:
                continue

            canonical, alias = _choose_canonical(nodes[root_a], nodes[root_b])
            if canonical.id == alias.id:
                continue

            # Redirect alias -> canonical
            redirects[alias.id] = canonical.id
            new_aliases = set(canonical.aliases) | set(alias.aliases) | {alias.label}
            new_aliases.discard(canonical.label)
            canonical.aliases = sorted(new_aliases)

            merge_id = f"merge:{hashlib.sha1(f'{alias.id}->{canonical.id}'.encode()).hexdigest()[:12]}"
            merges.append(
                EntityMergeRecord(
                    id=merge_id,
                    node_type=ntype,
                    alias_label=alias.label,
                    canonical_label=canonical.label,
                    alias_node_id=alias.id,
                    canonical_node_id=canonical.id,
                    similarity_score=sim,
                    method=reason,
                    status="confirmed" if sim >= 0.90 else "proposed",
                    reason=f"Merged '{alias.label}' → '{canonical.label}' ({int(sim * 100)}% similarity via {reason})",
                    created_at=utc_now_iso(),
                )
            )

    # Remove redirected alias nodes from active node dict
    deduped = {nid: n for nid, n in nodes.items() if nid not in redirects}
    return deduped, redirects, merges, engine_name
