"""
OpenAlex Works API tool (`https://api.openalex.org/works`).

OpenAlex returns abstracts as an `abstract_inverted_index` mapping each word
to its integer positions; we reconstruct plain text in pure Python below.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from app.config import get_settings
from app.models.state import PaperRecord
from app.tools.http_client import cached_get

OPENALEX_WORKS_URL = "https://api.openalex.org/works"


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    """Rebuild an abstract string from OpenAlex's word->positions inverted index."""
    if not inverted_index:
        return ""
    positioned_words: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for pos in positions:
            positioned_words.append((pos, word))
    positioned_words.sort(key=lambda pair: pair[0])
    return " ".join(word for _pos, word in positioned_words).strip()


def _strip_doi_prefix(raw_doi: str | None) -> str | None:
    if not raw_doi:
        return None
    cleaned = raw_doi.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
    return cleaned or None


def parse_openalex_response(payload: dict) -> list[PaperRecord]:
    """Convert OpenAlex `/works` JSON into normalized `PaperRecord` objects."""
    papers: list[PaperRecord] = []
    for item in payload.get("results") or []:
        title = (item.get("display_name") or item.get("title") or "").strip()
        if not title:
            continue

        doi = _strip_doi_prefix(item.get("doi"))
        oa_info = item.get("open_access") or {}
        best_oa = item.get("best_oa_location") or {}
        primary = item.get("primary_location") or {}
        source_obj = primary.get("source") or {}

        is_oa = bool(oa_info.get("is_oa"))
        pdf_url = best_oa.get("pdf_url") if is_oa else None
        landing_url = (
            primary.get("landing_page_url")
            or best_oa.get("landing_page_url")
            or (f"https://doi.org/{doi}" if doi else "")
            or (item.get("id") or "")
        )

        authors = [
            (a.get("author") or {}).get("display_name", "").strip()
            for a in (item.get("authorships") or [])
        ]
        authors = [a for a in authors if a]

        papers.append(
            PaperRecord(
                title=title,
                authors=authors,
                year=item.get("publication_year"),
                venue=(source_obj.get("display_name") or "").strip(),
                doi=doi,
                url=landing_url,
                pdf_url=pdf_url,
                abstract=reconstruct_abstract(item.get("abstract_inverted_index")),
                source="openalex",
                is_open_access=is_oa,
            )
        )
    return papers


async def search_openalex(
    query: str,
    max_results: int = 10,
    *,
    db_path: Path | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[PaperRecord]:
    """Search OpenAlex works for `query`."""
    settings = get_settings()
    params: dict[str, object] = {
        "search": query,
        "per-page": min(max_results, 50),
        "sort": "relevance_score:desc",
    }
    if settings.openalex_mailto.strip():
        params["mailto"] = settings.openalex_mailto.strip()
    if settings.openalex_api_key.strip():
        params["api_key"] = settings.openalex_api_key.strip()

    payload = await cached_get(
        source="openalex",
        url=OPENALEX_WORKS_URL,
        params=params,
        expect_json=True,
        db_path=db_path,
        transport=transport,
    )
    return parse_openalex_response(payload)
