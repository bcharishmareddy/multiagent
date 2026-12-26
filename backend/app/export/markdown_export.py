"""Markdown report exporter."""

from __future__ import annotations

from app.models.state import ResearchState
from app.tools.metrics_table import assemble_full_markdown


def export_markdown_bytes(state: ResearchState) -> bytes:
    """Return the complete report as UTF-8 Markdown bytes."""
    if state.draft is None:
        raise ValueError("No draft report exists yet for this project.")
    text = state.draft.full_markdown.strip()
    if not text:
        text = assemble_full_markdown(state.draft, state.topic)
    return (text + "\n").encode("utf-8")
