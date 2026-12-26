"""
Semantic Scholar Academic Graph API tool.

Optional free API key (`SEMANTIC_SCHOLAR_API_KEY`) is sent via `x-api-key`.
Only open-access PDF URLs returned by `openAccessPdf.url` are kept.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from app.config import get_settings
from app.models.state import PaperRecord
from app.tools.http_client import cached_get

S2_SEARCH_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_FIELDS = "title,authors,year,venue,externalIds,url,abstract,isOpenAccess,openAccessPdf"


def parse_semantic_scholar_response(payload: dict) -> list[PaperRecord]:
    """Convert Semantic Scholar search JSON into normalized `PaperRecord` objects."""
    papers: list[PaperRecord] = []
    for item in payload.get("data") or []:
        title = (item.get("title") or "").strip()
        if not title:
            continue

        ext_ids = item.get("externalIds") or {}
        doi = ext_ids.get("DOI") or ext_ids.get("doi")
        oa_pdf = (item.get("openAccessPdf") or {}).get("url")
        # Trust PDF URL only when Semantic Scholar explicitly marks the paper open access.
        is_oa = item.get("isOpenAccess") is True

        authors = [a.get("name", "").strip() for a in (item.get("authors") or []) if a.get("name")]

        papers.append(
            PaperRecord(
                title=title,
                authors=authors,
                year=item.get("year"),
                venue=(item.get("venue") or "").strip(),
                doi=doi.strip() if isinstance(doi, str) and doi.strip() else None,
                url=(item.get("url") or "").strip(),
                pdf_url=oa_pdf.strip() if is_oa and isinstance(oa_pdf, str) and oa_pdf.strip() else None,
                abstract=(item.get("abstract") or "").strip(),
                source="semantic_scholar",
                is_open_access=is_oa,
            )
        )
    return papers


async def search_semantic_scholar(
    query: str,
    max_results: int = 10,
    *,
    db_path: Path | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[PaperRecord]:
    """Search Semantic Scholar papers for `query`."""
    settings = get_settings()
    headers: dict[str, str] = {}
    has_key = bool(settings.semantic_scholar_api_key.strip())
    if has_key:
        headers["x-api-key"] = settings.semantic_scholar_api_key.strip()

    params = {
        "query": query,
        "limit": min(max_results, 50),
        "fields": S2_FIELDS,
    }
    payload = await cached_get(
        source="semantic_scholar",
        url=S2_SEARCH_URL,
        params=params,
        headers=headers,
        expect_json=True,
        # Fail fast without an API key so shared-pool 429s don't stall the whole demo.
        max_retries=3 if has_key else 1,
        db_path=db_path,
        transport=transport,
    )
    return parse_semantic_scholar_response(payload)
