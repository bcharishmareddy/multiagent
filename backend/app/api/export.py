"""Report export download endpoints: Markdown, DOCX, PDF, and BibTeX."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.db import get_project_row
from app.export.bibtex_export import export_bibtex_bytes
from app.export.docx_export import export_docx_bytes
from app.export.markdown_export import export_markdown_bytes
from app.export.pdf_export import export_pdf_bytes
from app.models.state import ResearchState

router = APIRouter(prefix="/api/projects", tags=["export"])


def _safe_slug(topic: str, project_id: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", topic.lower()).strip("-")[:45]
    return slug or f"research-{project_id}"


def _load_state(project_id: str) -> ResearchState:
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return ResearchState.model_validate(row["state"])


@router.get("/{project_id}/export/{fmt}")
def export_report(project_id: str, fmt: str) -> Response:
    """Download the project report in Markdown, DOCX, PDF, or BibTeX format."""
    state = _load_state(project_id)
    slug = _safe_slug(state.topic, project_id)
    key = fmt.lower().strip()

    try:
        if key in ("markdown", "md"):
            content = export_markdown_bytes(state)
            media_type = "text/markdown; charset=utf-8"
            filename = f"{slug}.md"
        elif key == "docx":
            content = export_docx_bytes(state)
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            filename = f"{slug}.docx"
        elif key == "pdf":
            content = export_pdf_bytes(state)
            media_type = "application/pdf"
            filename = f"{slug}.pdf"
        elif key in ("bibtex", "bib"):
            content = export_bibtex_bytes(state)
            media_type = "application/x-bibtex; charset=utf-8"
            filename = f"{slug}.bib"
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
