"""
Workspace endpoints: citation chunk lookup, paper chunks, and draft autosave.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.db import get_project_row, upsert_project_state
from app.models.api_schemas import UpdateDraftRequest
from app.models.state import DraftReport, ResearchState
from app.rag.vector_store import VectorStore
from app.tools.metrics_table import assemble_full_markdown

router = APIRouter(prefix="/api/projects", tags=["workspace"])


@router.get("/{project_id}/chunks/{chunk_id}")
def get_chunk(project_id: str, chunk_id: str) -> dict:
    """Return one exact supporting chunk (filtered strictly by `project_id`)."""
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    chunk = VectorStore().get_chunk(project_id, chunk_id)
    if chunk is None:
        raise HTTPException(status_code=404, detail="Chunk not found.")

    state = ResearchState.model_validate(row["state"])
    paper = next((p.model_dump() for p in state.papers if p.paper_id == chunk["paper_id"]), None)
    return {"chunk": chunk, "paper": paper}


@router.get("/{project_id}/papers/{paper_id}/chunks")
def get_paper_chunks(project_id: str, paper_id: str) -> dict:
    """Return stored text chunks for a given paper (powers clickable [P3] citations)."""
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    state = ResearchState.model_validate(row["state"])
    paper = next((p for p in state.papers if p.paper_id == paper_id), None)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found in project.")

    store = VectorStore()
    res = store.collection.get(
        where={
            "$and": [
                {"project_id": {"$eq": project_id}},
                {"paper_id": {"$eq": paper_id}},
            ]
        },
        include=["documents", "metadatas"],
    )
    chunks = []
    for doc, meta in zip(res.get("documents") or [], res.get("metadatas") or []):
        chunks.append(
            {
                "chunk_id": meta.get("chunk_id", ""),
                "paper_id": meta.get("paper_id", paper_id),
                "page": meta.get("page", 0),
                "source_type": meta.get("source_type", "pdf"),
                "text": doc,
            }
        )
    chunks.sort(key=lambda c: (c["page"], c["chunk_id"]))
    return {"paper": paper.model_dump(), "chunks": chunks}


@router.patch("/{project_id}/draft")
def update_draft(project_id: str, req: UpdateDraftRequest) -> dict:
    """Autosave edits made in the Draft Editor tab back to SQLite."""
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    state = ResearchState.model_validate(row["state"])
    draft = state.draft or DraftReport(title=state.topic)

    section_fields = (
        "title",
        "abstract",
        "introduction",
        "literature_review",
        "research_gaps",
        "hypotheses",
        "proposed_methodology",
        "limitations",
    )
    changed_section = False
    for field in section_fields:
        val = getattr(req, field)
        if val is not None:
            setattr(draft, field, val)
            changed_section = True

    if req.full_markdown is not None:
        draft.full_markdown = req.full_markdown
    elif changed_section:
        draft.full_markdown = assemble_full_markdown(draft, state.topic)

    state.draft = draft
    upsert_project_state(project_id, state.topic, state.status, state.model_dump())
    return {"saved": True, "draft": draft.model_dump()}
