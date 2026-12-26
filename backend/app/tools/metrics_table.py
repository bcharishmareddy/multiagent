"""
Deterministic pure-Python builders for:
1. Paper metric comparison tables (missing values explicitly show "not reported").
2. Code-generated References list (never written by the LLM).
3. BibTeX entries generated strictly from stored API metadata.
4. Full Markdown report assembly (including flagged unsupported claims).

No LLM-generated code is ever executed.
"""

from __future__ import annotations

import re

from app.models.state import CriticIssue, DraftReport, PaperFinding, PaperRecord


def _escape_md_cell(value: str) -> str:
    """Prevent pipe characters or newlines from breaking Markdown tables."""
    return " ".join(str(value or "").replace("|", "\\|").split()) or "not reported"


def build_comparison_table(
    papers: list[PaperRecord],
    findings: list[PaperFinding],
) -> tuple[list[str], list[dict[str, str]], str]:
    """
    Build a structured comparison table across papers using ordinary Python code.

    Returns `(headers, rows, markdown_table)`. Missing values show `"not reported"`.
    """
    finding_by_id = {f.paper_id: f for f in findings}

    # Collect metric names consistently across all extracted findings (cap to 6 widest columns).
    metric_order: list[str] = []
    metric_seen: set[str] = set()
    for f in findings:
        for key in f.metrics.keys():
            norm = key.strip()
            if norm and norm.lower() not in metric_seen:
                metric_seen.add(norm.lower())
                metric_order.append(norm)
    metric_cols = metric_order[:6]

    headers = ["Paper", "Year", "Method", "Dataset", *metric_cols]
    rows: list[dict[str, str]] = []

    for paper in papers:
        finding = finding_by_id.get(paper.paper_id)
        row: dict[str, str] = {
            "Paper": f"[{paper.paper_id}]",
            "Year": str(paper.year) if paper.year else "not reported",
            "Method": (finding.method.strip() if finding and finding.method.strip() else "not reported"),
            "Dataset": (finding.dataset.strip() if finding and finding.dataset.strip() else "not reported"),
        }

        lower_metrics = {k.strip().lower(): str(v).strip() for k, v in (finding.metrics.items() if finding else [])}
        for col in metric_cols:
            val = lower_metrics.get(col.lower(), "")
            row[col] = val if val else "not reported"
        rows.append(row)

    if not rows:
        md = "_No papers available for metric comparison._"
        return headers, rows, md

    lines = [
        "| " + " | ".join(_escape_md_cell(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_escape_md_cell(row.get(h, "not reported")) for h in headers) + " |")
    return headers, rows, "\n".join(lines)


def build_references_markdown(papers: list[PaperRecord]) -> str:
    """Generate the References section strictly from stored API/upload metadata."""
    if not papers:
        return "_No references available._"

    lines: list[str] = []
    for p in papers:
        if p.authors:
            if len(p.authors) > 3:
                author_str = f"{', '.join(p.authors[:3])} et al."
            else:
                author_str = ", ".join(p.authors)
        else:
            author_str = "Unknown authors"

        year_str = str(p.year) if p.year else "n.d."
        venue_str = f" *{p.venue}*." if p.venue else ""
        doi_str = f" DOI: [{p.doi}](https://doi.org/{p.doi})." if p.doi else ""
        url_str = f" [Link]({p.url})." if p.url else ""
        tag = " (User Upload)" if p.is_user_upload else ""

        lines.append(f"- **[{p.paper_id}]** {author_str} ({year_str}). {p.title}.{venue_str}{doi_str}{url_str}{tag}")

    return "\n".join(lines)


def _bibtex_escape(value: str) -> str:
    return (value or "").replace("{", "\\{").replace("}", "\\}").strip()


def _bibtex_key(paper: PaperRecord) -> str:
    last_name = "Anon"
    if paper.authors:
        parts = re.findall(r"[A-Za-z]+", paper.authors[0])
        if parts:
            last_name = parts[-1]
    year = str(paper.year) if paper.year else "nd"
    return f"{paper.paper_id}_{last_name}{year}"


def build_bibtex(papers: list[PaperRecord]) -> str:
    """Generate BibTeX citations strictly from stored paper metadata."""
    entries: list[str] = []
    for p in papers:
        key = _bibtex_key(p)
        authors = " and ".join(_bibtex_escape(a) for a in p.authors) if p.authors else "Unknown"
        fields = [
            f"  title = {{{_bibtex_escape(p.title)}}}",
            f"  author = {{{authors}}}",
        ]
        if p.year:
            fields.append(f"  year = {{{p.year}}}")
        if p.venue:
            fields.append(f"  journal = {{{_bibtex_escape(p.venue)}}}")
        if p.doi:
            fields.append(f"  doi = {{{_bibtex_escape(p.doi)}}}")
        if p.url:
            fields.append(f"  url = {{{_bibtex_escape(p.url)}}}")
        if p.source:
            fields.append(f"  note = {{Source: {_bibtex_escape(p.source)}}}")
        entries.append("@article{" + key + ",\n" + ",\n".join(fields) + "\n}")
    return "\n\n".join(entries)


def build_flagged_notes_markdown(issues: list[CriticIssue]) -> str:
    """Render visible warning callouts for any claims still unsupported/partly supported."""
    flagged = [i for i in issues if i.verdict in ("unsupported", "partly_supported")]
    if not flagged:
        return ""

    lines = ["> **Verification Flags (claims needing caution or further evidence):**"]
    for issue in flagged:
        label = "UNSUPPORTED" if issue.verdict == "unsupported" else "PARTLY SUPPORTED"
        lines.append(f"> - **[{label}]** \"{issue.claim_text}\" — {issue.reason}")
    return "\n".join(lines)


def assemble_full_markdown(draft: DraftReport, topic: str) -> str:
    """Assemble all structured sections plus code-generated table, flags, and References."""
    heading = draft.title.strip() or f"Research Report: {topic}"
    parts: list[str] = [f"# {heading}"]

    if draft.flagged_notes_md.strip():
        parts.append(draft.flagged_notes_md.strip())

    parts.extend(
        [
            f"## Abstract\n\n{draft.abstract.strip()}",
            f"## Introduction\n\n{draft.introduction.strip()}",
            f"## Literature Review\n\n{draft.literature_review.strip()}",
        ]
    )

    if draft.comparison_table_md.strip():
        parts.append(f"### Reported Metrics Comparison\n\n{draft.comparison_table_md.strip()}")

    parts.extend(
        [
            f"## Research Gaps\n\n{draft.research_gaps.strip()}",
            f"## Hypotheses\n\n{draft.hypotheses.strip()}",
            f"## Proposed Methodology\n\n{draft.proposed_methodology.strip()}",
            f"## Limitations\n\n{draft.limitations.strip()}",
            f"## References\n\n{draft.references_md.strip()}",
        ]
    )

    return "\n\n".join(parts).strip() + "\n"
