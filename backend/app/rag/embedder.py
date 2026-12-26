"""
Local embedding service using `sentence-transformers` (`all-MiniLM-L6-v2`)
with persistent SQLite caching keyed by SHA-256 hash of `(model_name, text)`.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Callable

from app.config import get_settings
from app.db import db_session, utc_now_iso


def _text_hash(model_name: str, text: str) -> str:
    normalized = f"{model_name}\x00{' '.join(text.split())}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@lru_cache(maxsize=2)
def _load_sentence_transformer(model_name: str):
    """Lazily load and cache the local SentenceTransformer model on CPU."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name, device="cpu")


def _default_encode(model_name: str, texts: list[str]) -> list[list[float]]:
    model = _load_sentence_transformer(model_name)
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return [vec.tolist() for vec in vectors]


def embed_texts(
    texts: list[str],
    *,
    model_name: str | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> list[list[float]]:
    """
    Embed a list of texts, reusing cached vectors stored in SQLite whenever available.

    Passing a custom `encoder` is helpful for fast unit tests without loading PyTorch.
    """
    if not texts:
        return []

    target_model = model_name or get_settings().embedding_model
    hashes = [_text_hash(target_model, t) for t in texts]
    cached_vectors: dict[str, list[float]] = {}

    # Look up existing vectors in one batched SQLite query.
    unique_hashes = list(set(hashes))
    placeholders = ",".join("?" for _ in unique_hashes)
    with db_session(db_path) as conn:
        rows = conn.execute(
            f"SELECT text_hash, vector_json FROM embedding_cache WHERE text_hash IN ({placeholders})",
            unique_hashes,
        ).fetchall()
    for row in rows:
        cached_vectors[row["text_hash"]] = json.loads(row["vector_json"])

    # Encode only texts missing from the cache (preserving original order).
    missing_indices: list[int] = []
    missing_texts: list[str] = []
    seen_missing: set[str] = set()
    for idx, (text, h) in enumerate(zip(texts, hashes)):
        if h not in cached_vectors and h not in seen_missing:
            missing_indices.append(idx)
            missing_texts.append(text)
            seen_missing.add(h)

    if missing_texts:
        encode_fn = encoder or (lambda batch: _default_encode(target_model, batch))
        new_vectors = encode_fn(missing_texts)
        now = utc_now_iso()
        with db_session(db_path) as conn:
            for idx, vec in zip(missing_indices, new_vectors):
                h = hashes[idx]
                cached_vectors[h] = vec
                conn.execute(
                    """
                    INSERT OR REPLACE INTO embedding_cache (text_hash, model_name, vector_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (h, target_model, json.dumps(vec), now),
                )

    return [cached_vectors[h] for h in hashes]
