"""Phase 7 tests: Markdown, DOCX, PDF, and BibTeX export endpoints and file integrity."""

from __future__ import annotations

from io import BytesIO

import pymupdf
from docx import Document
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import init_db, upsert_project_state
from app.main import create_app
from app.models.state import (
    CriticIssue,
    DraftReport,
    MethodologyPlan,
    PaperRecord,
    ResearchState,
)
from app.tools.metrics_table import assemble_full_markdown, build_flagged_notes_markdown, build_references_markdown


def _seed_completed_project(tmp_path) -> str:
    papers = [
        PaperRecord(
            paper_id="P1",
            title="Deep Learning for Tomato Leaf Disease Detection",
            authors=["Alice Smith", "Bob Lee"],
            year=2024,
            venue="Computers and Electronics in Agriculture",
            doi="10.1000/tomato.2024",
            url="https://doi.org/10.1000/tomato.2024",
            source="openalex",
            is_open_access=True,
        )
    ]
    issues = [
        CriticIssue(
            issue_id="CLAIM_1",
            kind="claim",
            claim_text="Achieves 99.9% accuracy in every field climate.",
            verdict="unsupported",
            reason="Not reported in retrieved chunks.",
            cited_paper_ids=["P1"],
            route_to="writer",
        )
    ]
    refs = build_references_markdown(papers)
    flags = build_flagged_notes_markdown(issues)
    table_md = "| Paper | Year | Method | Dataset | Accuracy |\n| --- | --- | --- | --- | --- |\n| [P1] | 2024 | ResNet50 | PlantVillage | 96.4% |"
    draft = DraftReport(
        title="Plant Disease Detection Survey",
        abstract="We review deep learning methods for leaf disease detection [P1].",
        introduction="Crop diseases threaten global food security [P1].",
        literature_review="ResNet50 achieves 96.4% on PlantVillage [P1].",
        research_gaps="G1: Lab-to-field generalization remains weak [P1].",
        hypotheses="H1: Augmentation improves field Macro-F1 >= 5%.",
        proposed_methodology="Compare ResNet50 & ViT-Tiny across PlantVillage and PlantDoc.",
        limitations="Limited open-access field datasets & small corpus.",
        comparison_table_md=table_md,
        references_md=refs,
        flagged_notes_md=flags,
    )
    draft.full_markdown = assemble_full_markdown(draft, "Using deep learning to detect plant diseases from leaf images")

    state = ResearchState(
        project_id="exp-proj",
        topic="Using deep learning to detect plant diseases from leaf images",
        papers=papers,
        methodology=MethodologyPlan(
            comparison_table_headers=["Paper", "Year", "Method", "Dataset", "Accuracy"],
            comparison_table_rows=[
                {"Paper": "[P1]", "Year": "2024", "Method": "ResNet50", "Dataset": "PlantVillage", "Accuracy": "96.4%"}
            ],
            comparison_table_md=table_md,
        ),
        draft=draft,
        critic_issues=issues,
        status="completed",
    )
    db_file = tmp_path / "exp.db"
    init_db(db_file)
    upsert_project_state("exp-proj", state.topic, state.status, state.model_dump(), db_path=db_file)
    return "exp-proj"


def test_all_four_exports_return_valid_files(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "exp.db"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PAPERS_DIR", str(tmp_path / "papers"))
    get_settings.cache_clear()

    try:
        pid = _seed_completed_project(tmp_path)
        with TestClient(create_app()) as client:
            # 1. Markdown
            md_res = client.get(f"/api/projects/{pid}/export/markdown")
            assert md_res.status_code == 200
            md_text = md_res.content.decode("utf-8")
            assert "# Plant Disease Detection Survey" in md_text
            assert "UNSUPPORTED" in md_text
            assert "## References" in md_text

            # 2. DOCX (must parse cleanly in python-docx)
            docx_res = client.get(f"/api/projects/{pid}/export/docx")
            assert docx_res.status_code == 200
            doc = Document(BytesIO(docx_res.content))
            full_docx_text = "\n".join(p.text for p in doc.paragraphs)
            assert "Plant Disease Detection Survey" in full_docx_text
            assert "Verification Flags" in full_docx_text
            assert len(doc.tables) == 1

            # 3. PDF (must start with %PDF- and extract readable text in PyMuPDF)
            pdf_res = client.get(f"/api/projects/{pid}/export/pdf")
            assert pdf_res.status_code == 200
            assert pdf_res.content.startswith(b"%PDF-")
            with pymupdf.open(stream=pdf_res.content, filetype="pdf") as pdf_doc:
                extracted = "\n".join(page.get_text("text") for page in pdf_doc)
            assert "Plant Disease Detection Survey" in extracted
            assert "UNSUPPORTED" in extracted
            assert "ResNet50" in extracted

            # 4. BibTeX
            bib_res = client.get(f"/api/projects/{pid}/export/bibtex")
            assert bib_res.status_code == 200
            bib_text = bib_res.content.decode("utf-8")
            assert "@article{P1_Smith2024," in bib_text
            assert "10.1000/tomato.2024" in bib_text

            # 5. Unknown format cleanly returns 400
            bad_res = client.get(f"/api/projects/{pid}/export/rtf")
            assert bad_res.status_code == 400
    finally:
        get_settings.cache_clear()
