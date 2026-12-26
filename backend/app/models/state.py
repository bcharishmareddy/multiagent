"""
Shared typed state and structured agent output models (Pydantic v2).

Every agent reads and writes this single `ResearchState` schema so data flows
predictably through LangGraph, SQLite checkpoints, REST APIs, and exports.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


RunStatus = Literal["created", "running", "awaiting_human", "completed", "failed"]
NodeStatus = Literal["waiting", "running", "done", "failed", "paused"]
ClaimVerdict = Literal["supported", "partly_supported", "unsupported"]
CriticRoute = Literal["writer", "literature", "none"]


class PaperRecord(BaseModel):
    """Normalized metadata for one real paper or user-uploaded PDF."""

    paper_id: str = ""  # Assigned sequentially as P1, P2, ... after dedup/ranking
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str = ""
    doi: str | None = None
    url: str = ""
    pdf_url: str | None = None
    abstract: str = ""
    source: str  # arxiv | semantic_scholar | openalex | pubmed | upload
    is_open_access: bool = False
    is_user_upload: bool = False
    relevance_score: float = 0.0
    ingested_chunks: int = 0
    local_pdf_path: str | None = None


class PaperFinding(BaseModel):
    """Structured extraction produced by the Analysis Agent for one paper."""

    paper_id: str
    problem: str = ""
    method: str = ""
    dataset: str = ""
    metrics: dict[str, str] = Field(default_factory=dict)
    results: str = ""
    limitations: str = ""
    supporting_chunk_ids: list[str] = Field(default_factory=list)


class ResearchGap(BaseModel):
    """A research gap grounded in specific papers and retrieved text chunks."""

    gap_id: str
    title: str
    description: str
    supporting_paper_ids: list[str] = Field(default_factory=list)
    supporting_chunk_ids: list[str] = Field(default_factory=list)
    selected: bool = True


class Hypothesis(BaseModel):
    """A testable hypothesis linked to a gap and supporting evidence IDs."""

    hypothesis_id: str
    gap_id: str
    statement: str
    testable_prediction: str
    supporting_paper_ids: list[str] = Field(default_factory=list)
    supporting_chunk_ids: list[str] = Field(default_factory=list)


class MethodologyPlan(BaseModel):
    """Proposed experimental plan plus deterministic Python metric comparison table."""

    datasets: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    baselines: list[str] = Field(default_factory=list)
    evaluation_metrics: list[str] = Field(default_factory=list)
    experiment_steps: list[str] = Field(default_factory=list)
    rationale: str = ""
    comparison_table_headers: list[str] = Field(default_factory=list)
    comparison_table_rows: list[dict[str, str]] = Field(default_factory=list)
    comparison_table_md: str = ""


class DraftReport(BaseModel):
    """Structured sections written by the Writer Agent plus code-built References."""

    title: str = ""
    abstract: str = ""
    introduction: str = ""
    literature_review: str = ""
    research_gaps: str = ""
    hypotheses: str = ""
    proposed_methodology: str = ""
    limitations: str = ""
    comparison_table_md: str = ""
    references_md: str = ""
    flagged_notes_md: str = ""
    full_markdown: str = ""


class CriticIssue(BaseModel):
    """One deterministic or LLM-verified fact-check finding from the Critic Agent."""

    issue_id: str
    kind: Literal["code", "claim"]
    claim_text: str
    verdict: ClaimVerdict
    reason: str
    cited_paper_ids: list[str] = Field(default_factory=list)
    supporting_chunk_ids: list[str] = Field(default_factory=list)
    route_to: CriticRoute = "none"


class LogEntry(BaseModel):
    """Short progress log entry streamed via SSE and persisted in SQLite."""

    timestamp: str
    agent: str
    level: Literal["info", "warning", "error"] = "info"
    message: str


class ResearchState(BaseModel):
    """Single shared state object passed across all LangGraph agents."""

    project_id: str
    topic: str
    search_queries: list[str] = Field(default_factory=list)
    papers: list[PaperRecord] = Field(default_factory=list)
    extracted_findings: list[PaperFinding] = Field(default_factory=list)
    gaps: list[ResearchGap] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    methodology: MethodologyPlan | None = None
    draft: DraftReport | None = None
    critic_issues: list[CriticIssue] = Field(default_factory=list)
    revision_count: int = 0
    status: RunStatus = "created"
    logs: list[LogEntry] = Field(default_factory=list)

    # Small helper fields for resumability, checkpointing, and transparent warnings
    selected_gap_ids: list[str] = Field(default_factory=list)
    source_warnings: list[str] = Field(default_factory=list)
    node_statuses: dict[str, NodeStatus] = Field(default_factory=dict)
    missing_evidence_queries: list[str] = Field(default_factory=list)
    error: str | None = None
