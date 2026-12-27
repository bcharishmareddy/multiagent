"""
Embedding service supporting two interchangeable providers with SQLite caching:

- `local` (default on laptop): local `sentence-transformers` (`all-MiniLM-L6-v2` on CPU)
- `gemini` (low-RAM cloud mode for Render Free 512 MB): Gemini Embedding API
  (`gemini-embedding-001`) via the existing `google-genai` SDK — zero PyTorch needed!

All vectors are cached in SQLite keyed by SHA-256 hash of `(provider:model, text)`.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Callable

from app.config import get_settings
from app.db import db_session, utc_now_iso


def _text_hash(cache_model_key: str, text: str) -> str:
    normalized = f"{cache_model_key}\x00{' '.join(text.split())}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@lru_cache(maxsize=2)
def _load_sentence_transformer(model_name: str):
    """Lazily load and cache the local SentenceTransformer model on CPU."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name, device="cpu")


def _encode_local(model_name: str, texts: list[str]) -> list[list[float]]:
    model = _load_sentence_transformer(model_name)
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return [vec.tolist() for vec in vectors]


def _encode_gemini(model_name: str, texts: list[str], batch_size: int = 32) -> list[list[float]]:
    """Call Gemini Embedding API in small batches (keeps cloud RAM tiny)."""
    from google import genai
    from google.genai import types

    settings = get_settings()
    if not settings.gemini_api_key.strip():
        raise RuntimeError("GEMINI_API_KEY is required when EMBEDDING_PROVIDER=gemini.")

    client = genai.Client(
        api_key=settings.gemini_api_key.strip(),
        http_options=types.HttpOptions(timeout=45000),
    )

    all_vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        res = client.models.embed_content(model=model_name, contents=batch)
        for emb in res.embeddings:
            all_vectors.append(list(emb.values))
    return all_vectors


def embed_texts(
    texts: list[str],
    *,
    model_name: str | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> list[list[float]]:
    """
    Embed a list of texts, reusing cached vectors stored in SQLite whenever available.

    Passing a custom `encoder` is helpful for fast unit tests without loading models.
    """
    if not texts:
        return []

    settings = get_settings()
    provider = settings.embedding_provider.strip().lower() or "local"

    if model_name:
        target_model = model_name
    elif provider == "gemini":
        target_model = settings.gemini_embedding_model
    else:
        target_model = settings.embedding_model

    cache_model_key = f"{provider}:{target_model}"
    hashes = [_text_hash(cache_model_key, t) for t in texts]
    cached_vectors: dict[str, list[float]] = {}

    unique_hashes = list(set(hashes))
    placeholders = ",".join("?" for _ in unique_hashes)
    with db_session(db_path) as conn:
        rows = conn.execute(
            f"SELECT text_hash, vector_json FROM embedding_cache WHERE text_hash IN ({placeholders})",
            unique_hashes,
        ).fetchall()
    for row in rows:
        cached_vectors[row["text_hash"]] = json.loads(row["vector_json"])

    missing_indices: list[int] = []
    missing_texts: list[str] = []
    seen_missing: set[str] = set()
    for idx, (text, h) in enumerate(zip(texts, hashes)):
        if h not in cached_vectors and h not in seen_missing:
            missing_indices.append(idx)
            missing_texts.append(text)
            seen_missing.add(h)

    if missing_texts:
        if encoder is not None:
            new_vectors = encoder(missing_texts)
        elif provider == "gemini":
            new_vectors = _encode_gemini(target_model, missing_texts)
        else:
            new_vectors = _encode_local(target_model, missing_texts)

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
                    (h, cache_model_key, json.dumps(vec), now),
                )

    return [cached_vectors[h] for h in hashes]
