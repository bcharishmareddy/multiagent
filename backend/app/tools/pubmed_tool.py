"""
PubMed / NCBI E-utilities API tool (`esearch.fcgi` -> `efetch.fcgi`).

Rate limits:
- Without API key: <= 3 requests / second per IP
- With free NCBI_API_KEY: <= 10 requests / second
Always sends `tool` and `email` parameters when configured per NCBI guidelines.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

from app.config import get_settings
from app.models.state import PaperRecord
from app.tools.http_client import cached_get

NCBI_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
NCBI_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def _inner_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return re.sub(r"\s+", " ", "".join(element.itertext())).strip()


def parse_pubmed_xml(xml_text: str) -> list[PaperRecord]:
    """Parse PubMed `efetch` XML into normalized `PaperRecord` objects."""
    root = ET.fromstring(xml_text)
    papers: list[PaperRecord] = []

    for article in root.findall(".//PubmedArticle"):
        title = _inner_text(article.find(".//ArticleTitle"))
        if not title:
            continue

        pmid = _inner_text(article.find(".//MedlineCitation/PMID"))
        abstract_parts = [_inner_text(a) for a in article.findall(".//Abstract/AbstractText")]
        abstract = " ".join(p for p in abstract_parts if p)

        journal = _inner_text(article.find(".//Journal/Title"))
        year_text = (
            _inner_text(article.find(".//Journal/JournalIssue/PubDate/Year"))
            or _inner_text(article.find(".//Journal/JournalIssue/PubDate/MedlineDate"))
        )
        year_match = re.search(r"(\d{4})", year_text)
        year = int(year_match.group(1)) if year_match else None

        authors: list[str] = []
        for author in article.findall(".//AuthorList/Author"):
            fore = _inner_text(author.find("ForeName"))
            last = _inner_text(author.find("LastName"))
            collective = _inner_text(author.find("CollectiveName"))
            full = " ".join(p for p in (fore, last) if p) or collective
            if full:
                authors.append(full)

        doi: str | None = None
        pmc_id: str | None = None
        for aid in article.findall(".//PubmedData/ArticleIdList/ArticleId"):
            id_type = aid.attrib.get("IdType", "").lower()
            val = _inner_text(aid)
            if id_type == "doi" and val:
                doi = val
            elif id_type == "pmc" and val:
                pmc_id = val

        # PubMed links to PMC only for open-access/free full-text articles.
        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else (f"https://doi.org/{doi}" if doi else "")
        pdf_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc_id}/pdf/" if pmc_id else None

        papers.append(
            PaperRecord(
                title=title,
                authors=authors,
                year=year,
                venue=journal,
                doi=doi,
                url=url,
                pdf_url=pdf_url,
                abstract=abstract,
                source="pubmed",
                is_open_access=bool(pmc_id),
            )
        )

    return papers


async def search_pubmed(
    query: str,
    max_results: int = 10,
    *,
    db_path: Path | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[PaperRecord]:
    """Search PubMed using E-utilities `esearch` followed by `efetch`."""
    settings = get_settings()
    common_params: dict[str, object] = {
        "db": "pubmed",
        "tool": settings.ncbi_tool or "ai-research-platform",
    }
    if settings.ncbi_email.strip():
        common_params["email"] = settings.ncbi_email.strip()
    if settings.ncbi_api_key.strip():
        common_params["api_key"] = settings.ncbi_api_key.strip()

    min_interval = 0.12 if settings.ncbi_api_key.strip() else 0.4

    esearch_params = {
        **common_params,
        "term": query,
        "retmax": max_results,
        "retmode": "json",
        "sort": "relevance",
    }
    esearch_data = await cached_get(
        source="pubmed",
        url=NCBI_ESEARCH_URL,
        params=esearch_params,
        expect_json=True,
        min_interval=min_interval,
        db_path=db_path,
        transport=transport,
    )
    id_list = (esearch_data.get("esearchresult") or {}).get("idlist") or []
    if not id_list:
        return []

    efetch_params = {
        **common_params,
        "id": ",".join(id_list),
        "retmode": "xml",
    }
    xml_text = await cached_get(
        source="pubmed",
        url=NCBI_EFETCH_URL,
        params=efetch_params,
        expect_json=False,
        min_interval=min_interval,
        db_path=db_path,
        transport=transport,
    )
    return parse_pubmed_xml(xml_text)
