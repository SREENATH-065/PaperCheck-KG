"""Live arXiv Atom API search & URL/ID lookup (free, no API key required)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

import requests

from app.schemas import PaperRecord, make_node_id

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def extract_arxiv_id(raw: str) -> str | None:
    """Extract an arXiv ID from a URL or bare ID string."""
    match = re.search(r"(\d{4}\.\d{4,5})(?:v\d+)?", raw.strip())
    return match.group(1) if match else None


def _parse_atom_feed(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    results: list[dict[str, Any]] = []

    for entry in root.findall("atom:entry", ATOM_NS):
        id_url = (entry.findtext("atom:id", default="", namespaces=ATOM_NS) or "").strip()
        arxiv_id = extract_arxiv_id(id_url) or id_url.rsplit("/", 1)[-1]
        title = re.sub(r"\s+", " ", (entry.findtext("atom:title", default="", namespaces=ATOM_NS) or "")).strip()
        abstract = re.sub(r"\s+", " ", (entry.findtext("atom:summary", default="", namespaces=ATOM_NS) or "")).strip()
        if not title or title.lower() == "error" or not abstract:
            continue

        published = (entry.findtext("atom:published", default="", namespaces=ATOM_NS) or "").strip()
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else 2025

        authors = [
            (a.findtext("atom:name", default="", namespaces=ATOM_NS) or "").strip()
            for a in entry.findall("atom:author", ATOM_NS)
        ]
        authors = [a for a in authors if a] or ["Unknown Author"]

        cat_el = entry.find("arxiv:primary_category", ATOM_NS)
        category = cat_el.attrib.get("term", "cs.CL") if cat_el is not None else "cs.CL"

        url = f"https://arxiv.org/abs/{arxiv_id}" if extract_arxiv_id(arxiv_id) else id_url
        results.append(
            {
                "arxiv_id": arxiv_id,
                "title": title,
                "abstract": abstract,
                "authors": authors,
                "year": year,
                "venue": "arXiv",
                "category": category,
                "url": url,
            }
        )
    return results


def search_arxiv(query: str, max_results: int = 8) -> list[dict[str, Any]]:
    """Search arXiv by topic keyword OR fetch directly when given an arXiv URL/ID."""
    clean = query.strip()
    if not clean:
        return []

    direct_id = extract_arxiv_id(clean) if ("arxiv.org" in clean.lower() or re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", clean)) else None
    if direct_id:
        params: dict[str, Any] = {"id_list": direct_id, "max_results": 1}
    else:
        params = {
            "search_query": f"all:{clean}",
            "start": 0,
            "max_results": min(max(1, max_results), 15),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }

    resp = requests.get(
        ARXIV_API_URL,
        params=params,
        headers={"User-Agent": "PaperCheckKG/1.0 (Academic Research Platform)"},
        timeout=15.0,
    )
    resp.raise_for_status()
    return _parse_atom_feed(resp.text)


def arxiv_items_to_paper_records(items: list[dict[str, Any]]) -> list[PaperRecord]:
    papers: list[PaperRecord] = []
    for raw in items:
        title = str(raw.get("title", "")).strip()
        abstract = str(raw.get("abstract", "")).strip()
        if not title or not abstract:
            continue
        arxiv_id = str(raw.get("arxiv_id", "")).strip()
        papers.append(
            PaperRecord(
                id=make_node_id("Paper", title),
                arxiv_id=arxiv_id or f"arxiv-{len(papers)}",
                title=title,
                abstract=abstract,
                authors=[str(a).strip() for a in raw.get("authors", []) if str(a).strip()] or ["Unknown Author"],
                year=int(raw.get("year") or 2025),
                venue=str(raw.get("venue") or "arXiv"),
                category=str(raw.get("category") or "cs.CL"),
                url=str(raw.get("url") or f"https://arxiv.org/abs/{arxiv_id}"),
                source="arxiv_live",
            )
        )
    return papers
