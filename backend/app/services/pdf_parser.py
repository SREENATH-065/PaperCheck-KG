"""PDF / TXT parsing service using PyMuPDF (fitz) with boilerplate cleanup."""

from __future__ import annotations

import re
from pathlib import Path

from app.schemas import PaperRecord, make_node_id, normalize_label, strip_boilerplate_prefix

_HEADER_LINE_RE = re.compile(
    r"^\s*(title|authors?|abstract|summary|year|venue|arxiv(?:\s*id)?|url)\s*[:\-–—]\s*(.+)$",
    re.IGNORECASE,
)
_AUTHOR_SPLIT_RE = re.compile(r"\s*(?:,|;|\band\b|&)\s*", re.IGNORECASE)
_AFFILIATION_RE = re.compile(r"\b(university|institute|department|college|lab|laboratory|inc\.|corp\.|@)\b", re.IGNORECASE)


def extract_text_from_pdf(file_path: Path) -> str:
    """Extract text from a PDF file using PyMuPDF; fallback to UTF-8 text."""
    if file_path.suffix.lower() in (".txt", ".md"):
        return file_path.read_text(encoding="utf-8", errors="ignore").strip()
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(str(file_path))
        chunks = [page.get_text("text") for page in doc]
        doc.close()
        text = "\n".join(chunks).strip()
        if text:
            return text
    except ImportError:
        pass
    except Exception:
        pass

    raw = file_path.read_bytes()
    return raw.decode("utf-8", errors="ignore").strip()


def _clean_authors(raw_authors: str) -> list[str]:
    """Split comma/semicolon/'and'-separated author strings into clean individual names."""
    cleaned = strip_boilerplate_prefix(raw_authors)
    # Remove bracketed superscripts or affiliation footnotes like [1], *
    cleaned = re.sub(r"\[[^\]]*\]|\*+", "", cleaned)
    parts = [normalize_label(p) for p in _AUTHOR_SPLIT_RE.split(cleaned)]
    authors: list[str] = []
    seen: set[str] = set()
    for p in parts:
        p = p.strip(" ,;.")
        # Restore trailing period only for single-letter middle/last initials? Keep clean!
        if len(p) < 2 or len(p) > 64:
            continue
        if _AFFILIATION_RE.search(p):
            continue
        key = p.lower()
        if key not in seen:
            seen.add(key)
            authors.append(p)
    return authors[:12]


def parse_pdf_to_paper_record(file_path: Path, original_filename: str) -> PaperRecord:
    """Convert an uploaded PDF/TXT/MD into a single clean, normalized PaperRecord."""
    text = extract_text_from_pdf(file_path)
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    explicit_title: str | None = None
    explicit_authors: list[str] = []
    explicit_abstract_parts: list[str] = []
    in_abstract = False
    explicit_year: int | None = None
    explicit_arxiv: str | None = None

    # First pass: parse explicit metadata headers (Title:, Authors:, Abstract:, etc.)
    for line in lines:
        match = _HEADER_LINE_RE.match(line)
        if match:
            key = match.group(1).lower()
            val = match.group(2).strip()
            if key == "title" and not explicit_title:
                explicit_title = normalize_label(val)[:200]
                in_abstract = False
            elif key in ("author", "authors"):
                explicit_authors.extend(_clean_authors(val))
                in_abstract = False
            elif key in ("abstract", "summary"):
                explicit_abstract_parts.append(strip_boilerplate_prefix(val))
                in_abstract = True
            elif key == "year" and re.search(r"(19|20)\d{2}", val):
                explicit_year = int(re.search(r"(19|20)\d{2}", val).group(0))  # type: ignore[union-attr]
                in_abstract = False
            elif "arxiv" in key:
                aid = re.search(r"\d{4}\.\d{4,5}", val)
                if aid:
                    explicit_arxiv = aid.group(0)
                in_abstract = False
            continue
        if in_abstract:
            if re.match(r"^(?:1\.?\s*)?(?:introduction|keywords|index terms|references)\b", line, re.IGNORECASE):
                in_abstract = False
            else:
                explicit_abstract_parts.append(line)

    # Title fallback (strip boilerplate prefixes)
    if explicit_title:
        title = explicit_title
    else:
        title = Path(original_filename).stem.replace("_", " ").replace("-", " ").title()
        for line in lines[:8]:
            stripped = normalize_label(line)
            if (
                len(stripped) >= 12
                and not stripped.lower().startswith(("arxiv:", "http", "page ", "proceedings"))
                and not re.match(r"^(authors?|abstract|keywords?)\b", line, re.IGNORECASE)
            ):
                title = stripped[:200]
                break

    # Abstract fallback
    if explicit_abstract_parts:
        abstract = re.sub(r"\s+", " ", " ".join(explicit_abstract_parts)).strip(" :.-—\n")
    else:
        abstract = ""
        lower_text = text.lower()
        abs_idx = lower_text.find("abstract")
        if abs_idx != -1:
            snippet = text[abs_idx + len("abstract") : abs_idx + 3000]
            for stop in ("\n1 introduction", "\n1. introduction", "\nintroduction", "\nkeywords", "\nindex terms"):
                stop_idx = snippet.lower().find(stop)
                if stop_idx != -1:
                    snippet = snippet[:stop_idx]
                    break
            abstract = re.sub(r"\s+", " ", snippet).strip(" :.-—\n")
        if len(abstract) < 40:
            body_lines = [
                strip_boilerplate_prefix(l)
                for l in lines
                if not re.match(r"^(title|authors?)\s*:", l, re.IGNORECASE)
            ]
            abstract = re.sub(r"\s+", " ", " ".join(body_lines))[:2400].strip()

    # Author fallback (between title and abstract)
    authors = list(dict.fromkeys(explicit_authors))
    if not authors and len(lines) >= 2:
        abs_idx = text.lower().find("abstract")
        header_lines = (
            [l.strip() for l in text[:abs_idx].splitlines() if l.strip()]
            if abs_idx != -1
            else lines[:4]
        )
        for cand in header_lines[1:4]:
            if re.match(r"^authors?\s*:", cand, re.IGNORECASE):
                authors = _clean_authors(cand)
                break
            if "," in cand and not _AFFILIATION_RE.search(cand) and len(cand) < 220:
                authors = _clean_authors(cand)
                if authors:
                    break
    if not authors:
        authors = ["Unknown Author"]

    # Detect arXiv ID if embedded
    arxiv_id = explicit_arxiv
    if not arxiv_id:
        arxiv_match = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})", text, re.IGNORECASE)
        arxiv_id = arxiv_match.group(1) if arxiv_match else f"upload-{file_path.stem[:12]}"

    # Detect year
    year = explicit_year
    if not year:
        year_match = re.search(r"\b(201\d|202\d)\b", text[:1500])
        year = int(year_match.group(1)) if year_match else 2025

    paper_id = make_node_id("Paper", title)
    return PaperRecord(
        id=paper_id,
        arxiv_id=arxiv_id,
        title=title,
        abstract=abstract or f"Uploaded document: {original_filename}",
        authors=authors,
        year=year,
        venue="Uploaded Paper",
        category="Uploaded",
        url=f"/api/papers/{paper_id}/source",
        source="pdf_upload",
        pdf_filename=file_path.name,
    )
