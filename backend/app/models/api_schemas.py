"""Pydantic request/response schemas for FastAPI endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.state import ResearchGap


class CreateProjectRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)


class StartRunRequest(BaseModel):
    fast_mode: bool = False


class ProjectSummary(BaseModel):
    project_id: str
    topic: str
    status: str
    paper_count: int = 0
    revision_count: int = 0
    has_draft: bool = False
    created_at: str
    updated_at: str


class SelectGapsRequest(BaseModel):
    gaps: list[ResearchGap] | None = None
    selected_gap_ids: list[str] = Field(min_length=1)


class UpdateDraftRequest(BaseModel):
    full_markdown: str | None = None
    title: str | None = None
    abstract: str | None = None
    introduction: str | None = None
    literature_review: str | None = None
    research_gaps: str | None = None
    hypotheses: str | None = None
    proposed_methodology: str | None = None
    limitations: str | None = None
