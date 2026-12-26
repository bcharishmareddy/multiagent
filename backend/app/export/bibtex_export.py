"""BibTeX exporter built strictly from stored paper API/upload metadata."""

from __future__ import annotations

from app.models.state import ResearchState
from app.tools.metrics_table import build_bibtex


def export_bibtex_bytes(state: ResearchState) -> bytes:
    """Return all project references formatted as BibTeX UTF-8 bytes."""
    if not state.papers:
        raise ValueError("No papers stored for this project to export as BibTeX.")
    return (build_bibtex(state.papers) + "\n").encode("utf-8")
