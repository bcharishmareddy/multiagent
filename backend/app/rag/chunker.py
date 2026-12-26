"""
Page-aware sliding-window text chunker for RAG ingestion.

Preserves `paper_id`, `page`, and `source_type` on every chunk so citations
can link back to the exact supporting text and page number.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.tools.pdf_parser import PageText


@dataclass
class TextChunk:
    """One chunk ready for embedding and insertion into ChromaDB."""

    chunk_id: str
    project_id: str
    paper_id: str
    page: int
    source_type: str  # "pdf" | "abstract"
    text: str


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> list[str]:
    """
    Split text into overlapping windows, preferring sentence/whitespace breaks.

    A small overlap prevents key claims from being cut in half across chunks.
    """
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    step_guard = max(1, chunk_size - overlap)

    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            # Prefer breaking near a sentence boundary or space inside the last 180 chars.
            window_start = max(start + step_guard // 2, end - 180)
            split_pos = max(
                cleaned.rfind(". ", window_start, end),
                cleaned.rfind("? ", window_start, end),
                cleaned.rfind("! ", window_start, end),
            )
            if split_pos != -1:
                end = split_pos + 1
            else:
                space_pos = cleaned.rfind(" ", window_start, end)
                if space_pos != -1:
                    end = space_pos

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= len(cleaned):
            break
        start = max(start + 1, end - overlap)

    return chunks


def chunk_pages(
    project_id: str,
    paper_id: str,
    pages: list[PageText],
    *,
    chunk_size: int = 900,
    overlap: int = 150,
    source_type: str = "pdf",
) -> list[TextChunk]:
    """Create `TextChunk` records with stable IDs (`P1_p2_c0`) from extracted pages."""
    result: list[TextChunk] = []
    for page in pages:
        pieces = chunk_text(page.text, chunk_size=chunk_size, overlap=overlap)
        for idx, piece in enumerate(pieces):
            chunk_id = f"{paper_id}_p{page.page_number}_c{idx}"
            result.append(
                TextChunk(
                    chunk_id=chunk_id,
                    project_id=project_id,
                    paper_id=paper_id,
                    page=page.page_number,
                    source_type=source_type,
                    text=piece,
                )
            )
    return result


def chunk_abstract(
    project_id: str,
    paper_id: str,
    title: str,
    abstract: str,
) -> list[TextChunk]:
    """Create chunk(s) from a paper's title + abstract when no OA PDF is available."""
    combined = f"{title.strip()}. {abstract.strip()}".strip()
    if not combined:
        return []
    return chunk_pages(
        project_id=project_id,
        paper_id=paper_id,
        pages=[PageText(page_number=0, text=combined)],
        source_type="abstract",
    )
