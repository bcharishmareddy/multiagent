"""
Persistent ChromaDB wrapper with strict `project_id` isolation.

Every chunk stores metadata: `project_id`, `paper_id`, `page`, `source_type`.
Because ChromaDB IDs must be globally unique within a collection, we prefix
each stored vector ID as `{project_id}::{chunk_id}` while also storing `chunk_id`
explicitly in metadata.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb

from app.config import get_settings
from app.rag.chunker import TextChunk

COLLECTION_NAME = "research_chunks"


class VectorStore:
    """Thin, student-friendly wrapper around a persistent ChromaDB collection."""

    def __init__(self, persist_dir: Path | None = None, collection_name: str = COLLECTION_NAME):
        self.persist_dir = Path(persist_dir or get_settings().chroma_path)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(self.persist_dir))
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def _chroma_id(project_id: str, chunk_id: str) -> str:
        return f"{project_id}::{chunk_id}"

    def upsert_chunks(self, chunks: list[TextChunk], embeddings: list[list[float]]) -> int:
        """Insert or update chunks with their precomputed embeddings."""
        if not chunks:
            return 0
        if len(chunks) != len(embeddings):
            raise ValueError("Number of chunks and embeddings must match.")

        ids = [self._chroma_id(c.project_id, c.chunk_id) for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [
            {
                "project_id": c.project_id,
                "paper_id": c.paper_id,
                "chunk_id": c.chunk_id,
                "page": int(c.page),
                "source_type": c.source_type,
            }
            for c in chunks
        ]
        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return len(chunks)

    def query(
        self,
        project_id: str,
        query_embedding: list[float],
        top_k: int = 6,
        paper_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve top matching chunks strictly filtered to `project_id`."""
        if paper_ids:
            where: dict[str, Any] = {
                "$and": [
                    {"project_id": {"$eq": project_id}},
                    {"paper_id": {"$in": paper_ids}},
                ]
            }
        else:
            where = {"project_id": {"$eq": project_id}}

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]

        items: list[dict[str, Any]] = []
        for doc, meta, dist in zip(docs, metas, dists):
            items.append(
                {
                    "chunk_id": meta.get("chunk_id", ""),
                    "project_id": meta.get("project_id", ""),
                    "paper_id": meta.get("paper_id", ""),
                    "page": meta.get("page", 0),
                    "source_type": meta.get("source_type", "pdf"),
                    "text": doc,
                    "score": round(max(0.0, 1.0 - float(dist)), 4),
                }
            )
        return items

    def get_chunk(self, project_id: str, chunk_id: str) -> dict[str, Any] | None:
        """Fetch a single chunk by `project_id` and `chunk_id` for citation popovers."""
        res = self.collection.get(
            ids=[self._chroma_id(project_id, chunk_id)],
            include=["documents", "metadatas"],
        )
        ids = res.get("ids") or []
        if not ids:
            return None
        meta = (res.get("metadatas") or [{}])[0]
        if meta.get("project_id") != project_id:
            return None
        doc = (res.get("documents") or [""])[0]
        return {
            "chunk_id": meta.get("chunk_id", chunk_id),
            "project_id": meta.get("project_id", project_id),
            "paper_id": meta.get("paper_id", ""),
            "page": meta.get("page", 0),
            "source_type": meta.get("source_type", "pdf"),
            "text": doc,
        }

    def list_chunk_ids_for_project(self, project_id: str) -> set[str]:
        """Return the set of all stored `chunk_id` values belonging to a project."""
        res = self.collection.get(where={"project_id": {"$eq": project_id}}, include=["metadatas"])
        return {m.get("chunk_id", "") for m in (res.get("metadatas") or []) if m.get("chunk_id")}

    def delete_project_chunks(self, project_id: str) -> None:
        """Delete all chunks belonging to a project."""
        self.collection.delete(where={"project_id": {"$eq": project_id}})
