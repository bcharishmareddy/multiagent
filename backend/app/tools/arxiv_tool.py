"""
arXiv Atom API tool (`https://export.arxiv.org/api/query`).

Rate limit: strictly <= 1 request every 3 seconds (handled by `http_client.py`).
All arXiv papers are open-access and provide a direct PDF URL.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

from app.models.state import PaperRecord
from app.tools.http_client import cached_get

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def _clean_whitespace(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def _extract_year(published: str) -> int | None:
    match = re.match(r"(\d{4})", published or "")
    return int(match.group(1)) if match else None


def parse_arxiv_feed(xml_text: str) -> list[PaperRecord]:
    """Parse an arXiv Atom XML response into normalized `PaperRecord` objects."""
    root = ET.fromstring(xml_text)
    papers: list[PaperRecord] = []

    for entry in root.findall("atom:entry", ATOM_NS):
        title = _clean_whitespace(entry.findtext("atom:title", default="", namespaces=ATOM_NS))
        if not title:
            continue

        abstract = _clean_whitespace(entry.findtext("atom:summary", default="", namespaces=ATOM_NS))
        entry_id = _clean_whitespace(entry.findtext("atom:id", default="", namespaces=ATOM_NS))
        published = _clean_whitespace(entry.findtext("atom:published", default="", namespaces=ATOM_NS))
        doi_raw = _clean_whitespace(entry.findtext("arxiv:doi", default="", namespaces=ATOM_NS))
        journal_ref = _clean_whitespace(
            entry.findtext("arxiv:journal_ref", default="", namespaces=ATOM_NS)
        )

        authors = [
            _clean_whitespace(a.findtext("atom:name", default="", namespaces=ATOM_NS))
            for a in entry.findall("atom:author", ATOM_NS)
        ]
        authors = [a for a in authors if a]

        # Locate explicit PDF link if present; fallback to canonical /pdf/<id> URL.
        pdf_url: str | None = None
        for link in entry.findall("atom:link", ATOM_NS):
            if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
                pdf_url = link.attrib.get("href")
                break
        if not pdf_url and "/abs/" in entry_id:
            pdf_url = entry_id.replace("/abs/", "/pdf/")

        papers.append(
            PaperRecord(
                title=title,
                authors=authors,
                year=_extract_year(published),
                venue=journal_ref or "arXiv",
                doi=doi_raw or None,
                url=entry_id,
                pdf_url=pdf_url,
                abstract=abstract,
                source="arxiv",
                is_open_access=True,
            )
        )

    return papers


async def search_arxiv(
    query: str,
    max_results: int = 10,
    *,
    db_path: Path | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[PaperRecord]:
    """Search arXiv for papers matching `query`."""
    params = {
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": max_results,
        "sortBy": "relevance",
        "sortOrder": "descending",
    }
    xml_text = await cached_get(
        source="arxiv",
        url=ARXIV_API_URL,
        params=params,
        expect_json=False,
        db_path=db_path,
        transport=transport,
    )
    return parse_arxiv_feed(xml_text)
