"""
Analysis & Hypothesis Agent:
1. Extracts per-paper problem, method, dataset, metrics, results, and limitations.
2. Proposes 2-3 research gaps and testable hypotheses citing valid KB IDs.
3. Strips any hallucinated paper_id or chunk_id that does not exist in the KB.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from app.db import utc_now_iso
from app.models.state import Hypothesis, LogEntry, PaperFinding, ResearchGap, ResearchState
from app.rag.service import format_chunks_for_prompt, retrieve_chunks
from app.rag.vector_store import VectorStore
from app.tools.llm_client import GeminiClient, load_prompt


class MetricEntry(BaseModel):
    """Key/value metric pair (avoids JSON Schema additionalProperties unsupported by Gemini API)."""

    name: str
    value: str


class PaperFindingLLM(BaseModel):
    """Gemini-friendly structured extraction for one paper."""

    paper_id: str
    problem: str = ""
    method: str = ""
    dataset: str = ""
    metrics: list[MetricEntry] = Field(default_factory=list)
    results: str = ""
    limitations: str = ""
    supporting_chunk_ids: list[str] = Field(default_factory=list)


class AnalysisLLMOutput(BaseModel):
    """Structured JSON returned by Gemini for findings, gaps, and hypotheses."""

    extracted_findings: list[PaperFindingLLM] = Field(default_factory=list)
    gaps: list[ResearchGap] = Field(min_length=1, max_length=5)
    hypotheses: list[Hypothesis] = Field(min_length=1, max_length=5)


def _filter_valid_ids(ids: list[str], valid_set: set[str]) -> list[str]:
    seen: set[str] = set()
    kept: list[str] = []
    for item in ids:
        if item in valid_set and item not in seen:
            kept.append(item)
            seen.add(item)
    return kept


def run_analysis_agent(
    state: ResearchState,
    *,
    llm: GeminiClient | None = None,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
    top_k_per_paper: int = 2,
) -> ResearchState:
    """Retrieve grounded chunks per paper, analyze findings, and propose gaps/hypotheses."""
    updated = state.model_copy(deep=True)
    client = llm or GeminiClient()
    store = vector_store or VectorStore()

    valid_paper_ids = {p.paper_id for p in updated.papers}
    valid_chunk_ids = store.list_chunk_ids_for_project(updated.project_id)

    if not updated.papers:
        updated.logs.append(
            LogEntry(
                timestamp=utc_now_iso(),
                agent="analysis",
                level="warning",
                message="No papers available in knowledge base to analyze.",
            )
        )
        updated.node_statuses["analysis"] = "failed"
        updated.error = "No papers found to analyze."
        return updated

    # Gather grounded chunks per paper (capped for free-tier prompt size).
    paper_blocks: list[str] = []
    for paper in updated.papers[:15]:
        chunks = retrieve_chunks(
            updated.project_id,
            f"{updated.topic} problem method dataset metrics results limitations",
            top_k=top_k_per_paper,
            paper_ids=[paper.paper_id],
            vector_store=store,
            db_path=db_path,
            encoder=encoder,
        )
        header = (
            f"### {paper.paper_id}: {paper.title} ({paper.year or 'n/a'}, {paper.venue or paper.source})\n"
            f"DOI: {paper.doi or 'not reported'} | URL: {paper.url or 'not reported'}\n"
        )
        paper_blocks.append(header + format_chunks_for_prompt(chunks))

    prompt = (
        f"Research topic: {updated.topic}\n\n"
        f"Analyze the following {len(paper_blocks)} real papers from our knowledge base:\n\n"
        + "\n\n".join(paper_blocks)
        + "\n\nReturn structured JSON with `extracted_findings`, 2-3 `gaps` (with gap_id like G1, G2, G3), "
        "and 2-3 testable `hypotheses` (with hypothesis_id like H1, H2, H3)."
    )

    output = client.generate_structured(
        prompt,
        AnalysisLLMOutput,
        system_instruction=load_prompt("analysis"),
        temperature=0.2,
    )

    # Enforce strict provenance: remove any paper_id or chunk_id not present in KB.
    cleaned_findings: list[PaperFinding] = []
    for f in output.extracted_findings:
        if f.paper_id not in valid_paper_ids:
            continue
        metrics_dict = {
            m.name.strip(): m.value.strip()
            for m in f.metrics
            if m.name.strip() and m.value.strip()
        }
        cleaned_findings.append(
            PaperFinding(
                paper_id=f.paper_id,
                problem=f.problem,
                method=f.method,
                dataset=f.dataset,
                metrics=metrics_dict,
                results=f.results,
                limitations=f.limitations,
                supporting_chunk_ids=_filter_valid_ids(f.supporting_chunk_ids, valid_chunk_ids),
            )
        )

    cleaned_gaps: list[ResearchGap] = []
    for idx, g in enumerate(output.gaps, start=1):
        g.gap_id = g.gap_id or f"G{idx}"
        g.supporting_paper_ids = _filter_valid_ids(g.supporting_paper_ids, valid_paper_ids)
        g.supporting_chunk_ids = _filter_valid_ids(g.supporting_chunk_ids, valid_chunk_ids)
        g.selected = True
        cleaned_gaps.append(g)

    valid_gap_ids = {g.gap_id for g in cleaned_gaps}
    cleaned_hypotheses: list[Hypothesis] = []
    for idx, h in enumerate(output.hypotheses, start=1):
        h.hypothesis_id = h.hypothesis_id or f"H{idx}"
        if h.gap_id not in valid_gap_ids and cleaned_gaps:
            h.gap_id = cleaned_gaps[0].gap_id
        h.supporting_paper_ids = _filter_valid_ids(h.supporting_paper_ids, valid_paper_ids)
        h.supporting_chunk_ids = _filter_valid_ids(h.supporting_chunk_ids, valid_chunk_ids)
        cleaned_hypotheses.append(h)

    updated.extracted_findings = cleaned_findings
    updated.gaps = cleaned_gaps
    updated.hypotheses = cleaned_hypotheses
    updated.selected_gap_ids = [g.gap_id for g in cleaned_gaps]

    updated.logs.append(
        LogEntry(
            timestamp=utc_now_iso(),
            agent="analysis",
            message=(
                f"Extracted {len(cleaned_findings)} paper findings, "
                f"{len(cleaned_gaps)} research gaps, and {len(cleaned_hypotheses)} hypotheses."
            ),
        )
    )
    updated.node_statuses["analysis"] = "done"
    return updated
