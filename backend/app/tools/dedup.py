"""
Paper deduplication, relevance ranking, and multi-source search orchestration.

Rules:
- Deduplicate by normalized DOI first, then normalized title (exact & near match).
- When merging duplicates, keep the richest metadata (abstract, OA PDF URL, DOI, venue).
- Never invent papers. If fewer than 10 papers are found, emit a clear warning.
- If one paper source fails, continue with the others and report the failure.
"""

from __future__ import annotations

import asyncio
import difflib
import re
from pathlib import Path
from typing import Callable

import httpx

from app.models.state import PaperRecord
from app.tools.arxiv_tool import search_arxiv
from app.tools.openalex_tool import search_openalex
from app.tools.pubmed_tool import search_pubmed
from app.tools.semantic_scholar_tool import search_semantic_scholar

STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "for", "to", "with", "and", "or",
    "by", "from", "using", "via", "based", "toward", "towards", "is", "are",
    "at", "as", "into", "over", "under", "between", "study", "analysis",
}


def normalize_doi(doi: str | None) -> str:
    """Lowercase DOI and strip resolver URL prefixes (`https://doi.org/`, `doi:`)."""
    if not doi:
        return ""
    cleaned = doi.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
    return cleaned


def normalize_title(title: str) -> str:
    """Normalize a paper title for duplicate matching (lowercase, alphanumeric tokens)."""
    lowered = title.lower()
    alnum = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return re.sub(r"\s+", " ", alnum).strip()


def _merge_paper_records(primary: PaperRecord, secondary: PaperRecord) -> PaperRecord:
    """Merge metadata from a duplicate record into `primary` without losing useful fields."""
    merged = primary.model_copy(deep=True)
    if not merged.abstract and secondary.abstract:
        merged.abstract = secondary.abstract
    elif len(secondary.abstract) > len(merged.abstract) + 80:
        merged.abstract = secondary.abstract

    if not merged.doi and secondary.doi:
        merged.doi = secondary.doi
    if not merged.pdf_url and secondary.pdf_url:
        merged.pdf_url = secondary.pdf_url
        merged.is_open_access = merged.is_open_access or secondary.is_open_access
    if not merged.venue and secondary.venue:
        merged.venue = secondary.venue
    if not merged.year and secondary.year:
        merged.year = secondary.year
    if not merged.url and secondary.url:
        merged.url = secondary.url
    if len(secondary.authors) > len(merged.authors):
        merged.authors = secondary.authors
    return merged


def deduplicate_papers(papers: list[PaperRecord], similarity_threshold: float = 0.92) -> list[PaperRecord]:
    """Remove duplicate papers by normalized DOI and normalized title."""
    unique: list[PaperRecord] = []
    doi_index: dict[str, int] = {}
    title_index: dict[str, int] = {}

    for paper in papers:
        norm_doi = normalize_doi(paper.doi)
        norm_title = normalize_title(paper.title)
        if not norm_title:
            continue

        match_idx: int | None = None
        if norm_doi and norm_doi in doi_index:
            match_idx = doi_index[norm_doi]
        elif norm_title in title_index:
            match_idx = title_index[norm_title]
        else:
            # Fuzzy fallback catches slight subtitle or punctuation differences.
            for idx, existing in enumerate(unique):
                ratio = difflib.SequenceMatcher(None, norm_title, normalize_title(existing.title)).ratio()
                if ratio >= similarity_threshold:
                    match_idx = idx
                    break

        if match_idx is not None:
            unique[match_idx] = _merge_paper_records(unique[match_idx], paper)
            merged_doi = normalize_doi(unique[match_idx].doi)
            if merged_doi:
                doi_index[merged_doi] = match_idx
        else:
            idx = len(unique)
            unique.append(paper.model_copy(deep=True))
            if norm_doi:
                doi_index[norm_doi] = idx
            title_index[norm_title] = idx

    return unique


def _tokenize(text: str) -> set[str]:
    tokens = normalize_title(text).split()
    return {t for t in tokens if len(t) > 2 and t not in STOPWORDS}


def score_relevance(paper: PaperRecord, query_text: str) -> float:
    """
    Compute a transparent, student-readable relevance score in [0.0, 1.0].

    Weights:
    - Title keyword coverage: 55%
    - Abstract keyword coverage: 30%
    - Metadata quality bonus (has abstract / OA PDF): 10%
    - Recency tie-breaker (2018+): 5%
    """
    q_tokens = _tokenize(query_text)
    if not q_tokens:
        return 0.0

    title_tokens = _tokenize(paper.title)
    abstract_tokens = _tokenize(paper.abstract)

    title_overlap = len(q_tokens & title_tokens) / len(q_tokens)
    abstract_overlap = len(q_tokens & abstract_tokens) / len(q_tokens)

    quality = 0.0
    if paper.abstract:
        quality += 0.05
    if paper.pdf_url and paper.is_open_access:
        quality += 0.05

    recency = 0.0
    if paper.year and paper.year >= 2018:
        recency = min(0.05, 0.05 * ((paper.year - 2017) / 9))

    score = 0.55 * title_overlap + 0.30 * abstract_overlap + quality + recency
    return round(min(1.0, score), 4)


def rank_and_trim_papers(
    papers: list[PaperRecord],
    topic: str,
    max_papers: int = 15,
) -> list[PaperRecord]:
    """Score papers by relevance to `topic`, sort descending, trim, and assign P1..Pn IDs."""
    scored: list[PaperRecord] = []
    for paper in papers:
        p = paper.model_copy(deep=True)
        p.relevance_score = score_relevance(p, topic)
        scored.append(p)

    scored.sort(key=lambda p: (p.relevance_score, bool(p.abstract), p.year or 0), reverse=True)
    selected = scored[:max_papers]

    for idx, paper in enumerate(selected, start=1):
        paper.paper_id = f"P{idx}"
    return selected


async def search_all_sources(
    topic: str,
    queries: list[str],
    *,
    per_source_limit: int = 8,
    max_papers: int = 15,
    min_expected_papers: int = 10,
    db_path: Path | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    source_runners: dict[str, Callable] | None = None,
) -> tuple[list[PaperRecord], dict[str, int], list[str]]:
    """
    Query all 4 paper APIs across `queries`, tolerate individual failures,
    deduplicate, rank, and return `(papers, counts_by_source, warnings)`.
    """
    runners = source_runners or {
        "arxiv": search_arxiv,
        "openalex": search_openalex,
        "pubmed": search_pubmed,
        "semantic_scholar": search_semantic_scholar,
    }

    raw_papers: list[PaperRecord] = []
    counts: dict[str, int] = {name: 0 for name in runners}
    warnings: list[str] = []

    async def _run_source(source_name: str, runner: Callable) -> tuple[str, list[PaperRecord], list[str]]:
        """Run queries sequentially within one source (respecting its rate limit)."""
        source_papers: list[PaperRecord] = []
        source_warnings: list[str] = []
        consecutive_errors = 0

        for query in queries:
            try:
                batch = await asyncio.wait_for(
                    runner(
                        query,
                        max_results=per_source_limit,
                        db_path=db_path,
                        transport=transport,
                    ),
                    timeout=18.0,
                )
                source_papers.extend(batch)
                consecutive_errors = 0
            except asyncio.TimeoutError:
                consecutive_errors += 1
                source_warnings.append(f"{source_name} timed out for query '{query}' (skipped).")
                if consecutive_errors >= 1:
                    break
            except Exception as exc:
                consecutive_errors += 1
                source_warnings.append(f"{source_name} failed for query '{query}': {exc}")
                # Circuit breaker: stop burning time on a source returning repeated 429/errors.
                if "429" in str(exc) or consecutive_errors >= 2:
                    if query != queries[-1]:
                        source_warnings.append(
                            f"Skipped remaining queries for {source_name} after repeated error/429."
                        )
                    break
        return source_name, source_papers, source_warnings

    # Query all 4 sources concurrently with a hard per-source ceiling (never hangs indefinitely).
    async def _bounded_source(source_name: str, runner: Callable):
        try:
            return await asyncio.wait_for(_run_source(source_name, runner), timeout=40.0)
        except asyncio.TimeoutError:
            return source_name, [], [f"{source_name} exceeded 40s total timeout and was skipped."]

    results = await asyncio.gather(
        *(_bounded_source(name, runner) for name, runner in runners.items())
    )
    for source_name, source_papers, source_warnings in results:
        counts[source_name] = len(source_papers)
        raw_papers.extend(source_papers)
        warnings.extend(source_warnings)

    deduped = deduplicate_papers(raw_papers)
    ranked = rank_and_trim_papers(deduped, topic=topic, max_papers=max_papers)

    if len(ranked) < min_expected_papers:
        warnings.append(
            f"Only {len(ranked)} unique real papers were found (target: {min_expected_papers}+). "
            "No papers were fabricated."
        )

    return ranked, counts, warnings
