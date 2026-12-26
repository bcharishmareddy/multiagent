"""
Pure-Python PDF exporter using `reportlab`.

Chosen over WeasyPrint so PDF generation works reliably on Windows without
requiring external GTK/Pango DLLs.
"""

from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.state import ResearchState


def _safe_para_text(text: str) -> str:
    """Escape XML entities and preserve line breaks safely for reportlab Paragraphs."""
    return escape(text or "").replace("\n", "<br/>")


def export_pdf_bytes(state: ResearchState) -> bytes:
    """Render the research report (including table, flags, and references) as PDF bytes."""
    if state.draft is None:
        raise ValueError("No draft report exists yet for this project.")

    draft = state.draft
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        title=draft.title.strip() or state.topic,
    )

    styles = getSampleStyleSheet()
    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=13.5,
        spaceAfter=6,
    )
    h1_style = ParagraphStyle(
        "ReportH1",
        parent=styles["Heading1"],
        fontSize=13,
        leading=16,
        spaceBefore=12,
        spaceAfter=5,
        textColor=colors.HexColor("#1e293b"),
    )
    h2_style = ParagraphStyle(
        "ReportH2",
        parent=styles["Heading2"],
        fontSize=11,
        leading=14,
        spaceBefore=8,
        spaceAfter=4,
        textColor=colors.HexColor("#334155"),
    )
    warn_style = ParagraphStyle(
        "WarnBody",
        parent=body_style,
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#92400e"),
        backColor=colors.HexColor("#fef3c7"),
        borderPadding=6,
        spaceAfter=8,
    )

    story = []
    title = draft.title.strip() or f"Research Report: {state.topic}"
    story.append(Paragraph(_safe_para_text(title), styles["Title"]))
    story.append(Paragraph(_safe_para_text(f"Topic: {state.topic}"), styles["Italic"]))
    story.append(Spacer(1, 10))

    if draft.flagged_notes_md.strip():
        clean_flags = "\n".join(line.lstrip("> ").strip() for line in draft.flagged_notes_md.splitlines() if line.strip())
        story.append(Paragraph(_safe_para_text(clean_flags), warn_style))

    def add_section(heading: str, content: str) -> None:
        story.append(Paragraph(_safe_para_text(heading), h1_style))
        for block in (content or "").split("\n\n"):
            if block.strip():
                story.append(Paragraph(_safe_para_text(block.strip()), body_style))

    add_section("Abstract", draft.abstract)
    add_section("Introduction", draft.introduction)
    add_section("Literature Review", draft.literature_review)

    if state.methodology and state.methodology.comparison_table_rows:
        story.append(Paragraph("Reported Metrics Comparison", h2_style))
        headers = state.methodology.comparison_table_headers
        rows = state.methodology.comparison_table_rows
        table_data = [[Paragraph(f"<b>{_safe_para_text(h)}</b>", ParagraphStyle("TH", fontSize=7.5, leading=9)) for h in headers]]
        for row in rows:
            table_data.append(
                [Paragraph(_safe_para_text(row.get(h, "not reported")), ParagraphStyle("TD", fontSize=7, leading=8.5)) for h in headers]
            )
        col_width = (letter[0] - 1.3 * inch) / max(1, len(headers))
        tbl = Table(table_data, colWidths=[col_width] * len(headers), repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 8))

    add_section("Research Gaps", draft.research_gaps)
    add_section("Hypotheses", draft.hypotheses)
    add_section("Proposed Methodology", draft.proposed_methodology)
    add_section("Limitations", draft.limitations)

    story.append(Paragraph("References", h1_style))
    ref_style = ParagraphStyle("Ref", parent=body_style, fontSize=8.5, leading=11.5, leftIndent=12, firstLineIndent=-8)
    for line in (draft.references_md or "").splitlines():
        clean = line.lstrip("- ").strip()
        if clean:
            story.append(Paragraph(_safe_para_text(f"• {clean}"), ref_style))

    doc.build(story)
    return buf.getvalue()
