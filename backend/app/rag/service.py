"""
High-level RAG service combining PDF parsing, chunking, cached embeddings, and ChromaDB.

Also provides `format_chunks_for_prompt()` which wraps retrieved text in explicit
`<paper_data>` delimiters so LLMs treat paper content strictly as untrusted data.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from app.models.state import PaperRecord
from app.rag.chunker import TextChunk, chunk_abstract, chunk_pages
from app.rag.embedder import embed_texts
from app.rag.vector_store import VectorStore
from app.tools.pdf_parser import extract_pdf_pages


def ingest_chunks(
    chunks: list[TextChunk],
    *,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> int:
    """Embed and upsert a list of `TextChunk` items into ChromaDB."""
    if not chunks:
        return 0
    store = vector_store or VectorStore()
    vectors = embed_texts([c.text for c in chunks], db_path=db_path, encoder=encoder)
    return store.upsert_chunks(chunks, vectors)


def ingest_pdf_file(
    project_id: str,
    paper_id: str,
    pdf_path: Path,
    *,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> int:
    """Extract pages from a local PDF, chunk them, embed them, and store in ChromaDB."""
    pages = extract_pdf_pages(pdf_path)
    chunks = chunk_pages(project_id=project_id, paper_id=paper_id, pages=pages, source_type="pdf")
    return ingest_chunks(chunks, vector_store=vector_store, db_path=db_path, encoder=encoder)


def ingest_paper_record(
    project_id: str,
    paper: PaperRecord,
    *,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> int:
    """
    Ingest a `PaperRecord`: uses full PDF if `local_pdf_path` exists,
    otherwise falls back to title + abstract so every paper stays grounded.
    """
    if paper.local_pdf_path and Path(paper.local_pdf_path).exists():
        count = ingest_pdf_file(
            project_id,
            paper.paper_id,
            Path(paper.local_pdf_path),
            vector_store=vector_store,
            db_path=db_path,
            encoder=encoder,
        )
        if count > 0:
            return count

    abstract_chunks = chunk_abstract(project_id, paper.paper_id, paper.title, paper.abstract)
    return ingest_chunks(
        abstract_chunks,
        vector_store=vector_store,
        db_path=db_path,
        encoder=encoder,
    )


def retrieve_chunks(
    project_id: str,
    query: str,
    *,
    top_k: int = 6,
    paper_ids: list[str] | None = None,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> list[dict[str, Any]]:
    """Semantic search filtered strictly by `project_id`."""
    store = vector_store or VectorStore()
    query_vec = embed_texts([query], db_path=db_path, encoder=encoder)[0]
    return store.query(project_id=project_id, query_embedding=query_vec, top_k=top_k, paper_ids=paper_ids)


def format_chunks_for_prompt(chunks: list[dict[str, Any]]) -> str:
    """
    Format retrieved chunks as untrusted `<paper_data>` blocks.

    Defends against indirect prompt injection inside downloaded/uploaded PDFs.
    """
    if not chunks:
        return "<paper_data>No matching chunks found in knowledge base.</paper_data>"

    blocks: list[str] = []
    for ch in chunks:
        safe_text = str(ch.get("text", "")).replace("</paper_data>", "[/paper_data]")
        blocks.append(
            f'<paper_data paper_id="{ch["paper_id"]}" chunk_id="{ch["chunk_id"]}" '
            f'page="{ch["page"]}" source_type="{ch["source_type"]}">\n'
            f"{safe_text}\n"
            f"</paper_data>"
        )
    return "\n\n".join(blocks)
