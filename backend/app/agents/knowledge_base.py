"""
Knowledge Base (RAG) Agent node.

Downloads open-access PDFs where available (never paywalled), extracts pages
with PyMuPDF, embeds chunks locally with `all-MiniLM-L6-v2`, stores vectors in
ChromaDB filtered by `project_id`, and persists paper metadata in SQLite.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable

from app.db import replace_project_papers, utc_now_iso
from app.models.state import LogEntry, ResearchState
from app.rag.service import ingest_paper_record
from app.rag.vector_store import VectorStore
from app.tools.pdf_parser import download_open_access_pdf


async def run_knowledge_base_agent(
    state: ResearchState,
    *,
    download_oa_pdfs: bool = True,
    max_pdf_downloads: int = 8,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    papers_dir: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> ResearchState:
    """Ingest all papers in `state.papers` (user PDFs + parallel OA PDFs + abstract fallback)."""
    updated = state.model_copy(deep=True)
    store = vector_store or VectorStore()

    # Download eligible open-access PDFs concurrently (capped at 4 at a time, 10s timeout).
    if download_oa_pdfs:
        candidates = [
            p
            for p in updated.papers
            if p.ingested_chunks == 0
            and not p.local_pdf_path
            and p.is_open_access
            and p.pdf_url
        ][:max_pdf_downloads]
        sem = asyncio.Semaphore(4)

        async def _fetch_one(paper):
            async with sem:
                local_path = await download_open_access_pdf(
                    paper.pdf_url,
                    updated.project_id,
                    paper.paper_id,
                    papers_dir=papers_dir,
                    timeout=10.0,
                )
                if local_path is not None:
                    paper.local_pdf_path = str(local_path)

        if candidates:
            await asyncio.gather(*(_fetch_one(p) for p in candidates))

    total_chunks = 0
    pdf_ingested = 0
    abstract_fallback = 0

    for paper in updated.papers:
        if paper.ingested_chunks > 0:
            total_chunks += paper.ingested_chunks
            continue

        chunks_count = ingest_paper_record(
            updated.project_id,
            paper,
            vector_store=store,
            db_path=db_path,
            encoder=encoder,
        )
        paper.ingested_chunks = chunks_count
        total_chunks += chunks_count

        if paper.local_pdf_path:
            pdf_ingested += 1
        elif chunks_count > 0:
            abstract_fallback += 1

    replace_project_papers(
        updated.project_id,
        [p.model_dump() for p in updated.papers],
        db_path=db_path,
    )

    updated.logs.append(
        LogEntry(
            timestamp=utc_now_iso(),
            agent="knowledge_base",
            message=(
                f"Indexed {total_chunks} chunks into ChromaDB "
                f"({pdf_ingested} PDFs, {abstract_fallback} abstract fallbacks)."
            ),
        )
    )
    updated.node_statuses["knowledge_base"] = "done"
    return updated
