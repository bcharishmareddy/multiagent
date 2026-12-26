"""DOCX report exporter built with `python-docx`."""

from __future__ import annotations

from io import BytesIO

from docx import Document
from docx.shared import Pt, RGBColor

from app.models.state import ResearchState


def _add_comparison_table(doc: Document, headers: list[str], rows: list[dict[str, str]]) -> None:
    if not headers or not rows:
        return
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    for c_idx, h in enumerate(headers):
        cell = table.rows[0].cells[c_idx]
        cell.text = str(h)
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)

    for r_idx, row in enumerate(rows, start=1):
        for c_idx, h in enumerate(headers):
            cell = table.rows[r_idx].cells[c_idx]
            cell.text = str(row.get(h, "not reported"))
            for run in cell.paragraphs[0].runs:
                run.font.size = Pt(8.5)


def export_docx_bytes(state: ResearchState) -> bytes:
    """Render the research report (including table, flags, and references) as DOCX bytes."""
    if state.draft is None:
        raise ValueError("No draft report exists yet for this project.")

    draft = state.draft
    doc = Document()
    title = draft.title.strip() or f"Research Report: {state.topic}"
    doc.add_heading(title, level=0)

    meta = doc.add_paragraph(f"Topic: {state.topic}")
    meta.runs[0].italic = True

    if draft.flagged_notes_md.strip():
        warn_heading = doc.add_heading("Verification Flags", level=2)
        for run in warn_heading.runs:
            run.font.color.rgb = RGBColor(0xB4, 0x53, 0x09)
        for line in draft.flagged_notes_md.splitlines():
            clean = line.lstrip("> ").strip()
            if clean:
                p = doc.add_paragraph(clean)
                for run in p.runs:
                    run.font.color.rgb = RGBColor(0x92, 0x40, 0x0E)

    sections = [
        ("Abstract", draft.abstract),
        ("Introduction", draft.introduction),
        ("Literature Review", draft.literature_review),
    ]
    for heading, body in sections:
        doc.add_heading(heading, level=1)
        for para in body.split("\n\n"):
            if para.strip():
                doc.add_paragraph(para.strip())

    if state.methodology and state.methodology.comparison_table_rows:
        doc.add_heading("Reported Metrics Comparison", level=2)
        _add_comparison_table(
            doc,
            state.methodology.comparison_table_headers,
            state.methodology.comparison_table_rows,
        )

    for heading, body in [
        ("Research Gaps", draft.research_gaps),
        ("Hypotheses", draft.hypotheses),
        ("Proposed Methodology", draft.proposed_methodology),
        ("Limitations", draft.limitations),
    ]:
        doc.add_heading(heading, level=1)
        for para in body.split("\n\n"):
            if para.strip():
                doc.add_paragraph(para.strip())

    doc.add_heading("References", level=1)
    for line in draft.references_md.splitlines():
        clean = line.lstrip("- ").strip()
        if clean:
            doc.add_paragraph(clean, style="List Bullet")

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
