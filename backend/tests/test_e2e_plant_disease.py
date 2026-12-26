"""
Real live End-to-End Acceptance Test for Phase 7 ("DONE MEANS").

Run manually when you want to test against live scholarly APIs, local MiniLM
embeddings, persistent ChromaDB, and your configured Gemini API key:

    python tests/test_e2e_plant_disease.py
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf
from docx import Document
from langgraph.types import Command

from app.db import init_db
from app.export.bibtex_export import export_bibtex_bytes
from app.export.docx_export import export_docx_bytes
from app.export.markdown_export import export_markdown_bytes
from app.export.pdf_export import export_pdf_bytes
from app.graph.workflow import build_research_graph, open_checkpointer
from app.models.state import ResearchState
from app.rag.vector_store import VectorStore

TOPIC = "Using deep learning to detect plant diseases from leaf images"


async def run_live_e2e() -> None:
    tmp_root = Path(tempfile.mkdtemp(prefix="sciagent_e2e_"))
    db_file = tmp_root / "app.db"
    ckpt_file = tmp_root / "checkpoints.db"
    chroma_dir = tmp_root / "chroma"
    papers_dir = tmp_root / "papers"
    init_db(db_file)
    store = VectorStore(persist_dir=chroma_dir, collection_name="e2e_chunks")

    project_id = "e2e-plant-01"
    initial = ResearchState(project_id=project_id, topic=TOPIC)
    config = {"configurable": {"thread_id": project_id}}

    print(f"=== Starting REAL E2E run in {tmp_root} ===")
    async with open_checkpointer(ckpt_file) as saver:
        graph = build_research_graph(
            saver,
            vector_store=store,
            db_path=db_file,
            papers_dir=papers_dir,
            download_oa_pdfs=False,  # fast & deterministic on abstracts for E2E smoke test
        )

        # Stage 1: Literature -> KB -> Analysis -> pause at human_checkpoint
        await graph.ainvoke({"data": initial.model_dump()}, config)
        snap = await graph.aget_state(config)
        assert snap.next == ("human_checkpoint",), f"Expected pause at human_checkpoint, got {snap.next}"
        paused = ResearchState.model_validate(snap.values["data"])

        print(f"PAPERS_FOUND: {len(paused.papers)}")
        print(f"FINDINGS: {len(paused.extracted_findings)} | GAPS: {len(paused.gaps)} | HYPOTHESES: {len(paused.hypotheses)}")
        print(f"WARNINGS: {len(paused.source_warnings)}")
        assert len(paused.papers) >= 10, f"Expected >= 10 real papers, got {len(paused.papers)}"
        assert len(paused.gaps) >= 1, "Expected at least 1 gap"
        assert len(paused.hypotheses) >= 1, "Expected at least 1 hypothesis"

        # Stage 2: Human approves first 2 gaps -> Methodology -> Writer -> Critic -> Finalize
        selected_ids = [g.gap_id for g in paused.gaps[:2]]
        print(f"RESUMING with selected_gap_ids={selected_ids}")
        resumed = await graph.ainvoke(Command(resume={"selected_gap_ids": selected_ids}), config)

    final_state = ResearchState.model_validate(resumed["data"])
    assert final_state.status == "completed"
    assert final_state.methodology is not None
    assert final_state.draft is not None
    assert final_state.draft.references_md.strip()

    # Check exports
    md_bytes = export_markdown_bytes(final_state)
    docx_bytes = export_docx_bytes(final_state)
    pdf_bytes = export_pdf_bytes(final_state)
    bib_bytes = export_bibtex_bytes(final_state)

    doc = Document(BytesIO(docx_bytes))
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf_doc:
        pdf_pages = len(pdf_doc)

    supported = sum(1 for i in final_state.critic_issues if i.verdict == "supported")
    partly = sum(1 for i in final_state.critic_issues if i.verdict == "partly_supported")
    unsupported = sum(1 for i in final_state.critic_issues if i.verdict == "unsupported")

    print("=== E2E RESULTS ===")
    print(f"STATUS: {final_state.status} | REVISIONS: {final_state.revision_count}")
    print(f"PAPERS: {len(final_state.papers)} | FIRST: {final_state.papers[0].paper_id} - {final_state.papers[0].title[:70]} ({final_state.papers[0].url})")
    print(f"GAPS: {[g.title for g in final_state.gaps]}")
    print(f"CRITIC: supported={supported}, partly_supported={partly}, unsupported={unsupported}")
    print(f"FLAGGED_IN_REPORT: {bool(final_state.draft.flagged_notes_md)}")
    print(f"EXPORTS: md={len(md_bytes)}B, docx={len(docx_bytes)}B ({len(doc.paragraphs)} paras, {len(doc.tables)} tables), pdf={len(pdf_bytes)}B ({pdf_pages} pages), bib={len(bib_bytes)}B")
    print("ALL E2E ASSERTIONS PASSED!")


if __name__ == "__main__":
    asyncio.run(run_live_e2e())
