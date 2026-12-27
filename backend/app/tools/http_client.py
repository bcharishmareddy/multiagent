"""
Throttled, retrying, SQLite-cached async HTTP client for scholarly paper APIs.

Features:
- Per-source minimum delay (respects arXiv 1 req / 3s, PubMed 3 rps / 10 rps, etc.)
- Exponential backoff with jitter on HTTP 429 and transient 5xx / network errors
- Honors `Retry-After` response header when provided
- Persistent SQLite response cache to avoid burning free-tier quotas on repeats
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from app.db import get_api_cache, save_api_cache


# Minimum spacing in seconds between consecutive calls to the same source.
DEFAULT_MIN_INTERVALS: dict[str, float] = {
    "arxiv": 3.1,             # Official arXiv guideline: <= 1 request every 3 seconds
    "semantic_scholar": 1.1,  # Free key limit is 1 RPS; safe default without key too
    "openalex": 0.25,         # Conservative polite-pool spacing
    "pubmed": 0.4,            # <= 3 RPS without API key
}

_source_locks: dict[str, asyncio.Lock] = {}
_last_request_at: dict[str, float] = {}


def _get_lock(source: str) -> asyncio.Lock:
    if source not in _source_locks:
        _source_locks[source] = asyncio.Lock()
    return _source_locks[source]


def build_cache_key(source: str, url: str, params: dict[str, Any] | None = None) -> str:
    """Create a deterministic SHA-256 key for a GET request."""
    raw = json.dumps(
        {"source": source, "url": url, "params": sorted((params or {}).items())},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def _throttle(source: str, min_interval: float) -> None:
    """Sleep if needed so requests to the same API respect its rate limit."""
    now = time.monotonic()
    last = _last_request_at.get(source, 0.0)
    wait_seconds = min_interval - (now - last)
    if wait_seconds > 0:
        await asyncio.sleep(wait_seconds)
    _last_request_at[source] = time.monotonic()


def _parse_retry_after(header_value: str | None) -> float | None:
    """Parse numeric Retry-After seconds, capped at 6s so a single API can't stall a run."""
    if not header_value:
        return None
    try:
        return min(6.0, max(0.0, float(header_value.strip())))
    except ValueError:
        return None


async def cached_get(
    *,
    source: str,
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    expect_json: bool = True,
    ttl_hours: int = 24,
    max_retries: int = 1,
    timeout: float = 12.0,
    min_interval: float | None = None,
    use_cache: bool = True,
    db_path: Path | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Any:
    """
    Perform a rate-limited, retrying GET request backed by SQLite caching.

    Returns parsed JSON (if `expect_json=True`) or raw response text otherwise.
    """
    cache_key = build_cache_key(source, url, params)
    if use_cache:
        cached = get_api_cache(cache_key, db_path=db_path)
        if cached is not None:
            return cached["data"] if isinstance(cached, dict) and "__raw_text__" not in cached else cached.get("__raw_text__", cached)

    interval = min_interval if min_interval is not None else DEFAULT_MIN_INTERVALS.get(source, 0.5)
    default_headers = {
        "User-Agent": "SciAgentResearchPlatform/0.1 (academic student project; polite API client)",
    }
    if headers:
        default_headers.update(headers)

    lock = _get_lock(source)
    last_exc: Exception | None = None

    async with lock:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
            headers=default_headers,
        ) as client:
            for attempt in range(max_retries + 1):
                await _throttle(source, interval)
                try:
                    response = await client.get(url, params=params)
                except httpx.TransportError as exc:
                    last_exc = exc
                    if attempt >= max_retries:
                        raise
                    delay = min(16.0, (2 ** attempt) + random.uniform(0.1, 0.6))
                    await asyncio.sleep(delay)
                    continue

                if response.status_code == 429 or 500 <= response.status_code < 600:
                    last_exc = httpx.HTTPStatusError(
                        f"{source} HTTP {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                    if attempt >= max_retries:
                        response.raise_for_status()
                    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                    delay = retry_after if retry_after is not None else min(
                        6.0, (1.5 ** (attempt + 1)) + random.uniform(0.2, 0.5)
                    )
                    await asyncio.sleep(delay)
                    continue

                response.raise_for_status()
                data: Any = response.json() if expect_json else response.text

                if use_cache:
                    expires_at = (datetime.now(timezone.utc) + timedelta(hours=ttl_hours)).isoformat()
                    envelope = {"data": data} if expect_json else {"__raw_text__": data}
                    save_api_cache(cache_key, source, envelope, expires_at, db_path=db_path)

                return data

    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"Request to {source} failed without response.")
