"""
Literature Agent: generates 3-5 search queries, queries all 4 paper APIs,
deduplicates, ranks, and stores 10-20 real papers (preserving user PDF uploads).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from app.db import utc_now_iso
from app.models.state import LogEntry, PaperRecord, ResearchState
from app.tools.dedup import deduplicate_papers, rank_and_trim_papers, search_all_sources
from app.tools.llm_client import GeminiClient, load_prompt


class SearchQueriesOutput(BaseModel):
    """Structured JSON returned by Gemini for query expansion."""

    queries: list[str] = Field(min_length=1, max_length=6)


async def run_literature_agent(
    state: ResearchState,
    *,
    llm: GeminiClient | None = None,
    targeted_queries: list[str] | None = None,
    per_source_limit: int = 8,
    max_papers: int = 15,
    db_path: Path | None = None,
    source_runners: dict[str, Callable] | None = None,
) -> ResearchState:
    """
    Search real scholarly APIs for the project topic (or targeted missing-evidence queries).

    User-uploaded PDFs already stored in `state.papers` are always preserved.
    """
    updated = state.model_copy(deep=True)
    client = llm or GeminiClient()

    if targeted_queries:
        queries = [q.strip() for q in targeted_queries if q.strip()][:5]
        updated.logs.append(
            LogEntry(
                timestamp=utc_now_iso(),
                agent="literature",
                message=f"Running targeted evidence refresh with {len(queries)} query/queries.",
            )
        )
    else:
        prompt_text = (
            f"Research topic:\n{updated.topic}\n\n"
            "Generate 3 to 5 concise scholarly search queries."
        )
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    client.generate_structured,
                    prompt_text,
                    SearchQueriesOutput,
                    system_instruction=load_prompt("literature"),
                    temperature=0.2,
                ),
                timeout=28.0,
            )
            # Keep up to 3 focused queries for snappy live runs (still yields 15+ unique papers).
            queries = [q.strip() for q in result.queries if q.strip()][:3]
        except Exception as exc:
            # Never stall Literature if Gemini query expansion temporarily times out or 503s.
            topic_clean = updated.topic.strip()
            queries = [
                topic_clean,
                f"{topic_clean} review",
                f"{topic_clean} machine learning",
            ]
            updated.source_warnings.append(
                f"Query expansion fell back to topic keywords ({type(exc).__name__})."
            )
        if not queries:
            queries = [updated.topic.strip()]
        updated.search_queries = queries
        updated.logs.append(
            LogEntry(
                timestamp=utc_now_iso(),
                agent="literature",
                message=f"Generated {len(queries)} search queries: {', '.join(queries)}",
            )
        )

    fetched, counts, warnings = await search_all_sources(
        topic=updated.topic,
        queries=queries,
        per_source_limit=per_source_limit,
        max_papers=max_papers,
        min_expected_papers=10 if not targeted_queries else 1,
        db_path=db_path,
        source_runners=source_runners,
    )

    # Preserve existing papers (especially user uploads and already-cited IDs during refresh).
    if targeted_queries:
        from app.tools.dedup import normalize_doi, normalize_title

        existing_dois = {normalize_doi(p.doi) for p in updated.papers if p.doi}
        existing_titles = {normalize_title(p.title) for p in updated.papers}
        final_papers = list(updated.papers)
        next_idx = len(final_papers) + 1
        for p in fetched:
            nd = normalize_doi(p.doi)
            nt = normalize_title(p.title)
            if (nd and nd in existing_dois) or (nt and nt in existing_titles):
                continue
            new_paper = p.model_copy(deep=True)
            new_paper.paper_id = f"P{next_idx}"
            next_idx += 1
            final_papers.append(new_paper)
            if nd:
                existing_dois.add(nd)
            if nt:
                existing_titles.add(nt)
        updated.papers = final_papers[:20]
    else:
        user_uploads = [p for p in updated.papers if p.is_user_upload]
        merged = deduplicate_papers(user_uploads + fetched)
        updated.papers = rank_and_trim_papers(merged, topic=updated.topic, max_papers=max_papers)

    for w in warnings:
        if w not in updated.source_warnings:
            updated.source_warnings.append(w)

    count_summary = ", ".join(f"{src}={cnt}" for src, cnt in counts.items())
    updated.logs.append(
        LogEntry(
            timestamp=utc_now_iso(),
            agent="literature",
            level="warning" if len(updated.papers) < 10 else "info",
            message=(
                f"Collected {len(updated.papers)} unique real papers "
                f"(raw counts: {count_summary}; warnings: {len(warnings)})."
            ),
        )
    )
    updated.node_statuses["literature"] = "done"
    return updated
