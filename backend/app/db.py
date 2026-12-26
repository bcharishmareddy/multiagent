"""
SQLite database helper (WAL mode) for application state and caching.

Tables created here:
- `projects`: stores each research run's metadata, status, and latest JSON state snapshot.
- `papers`: normalized paper metadata per project (guarantees DOI/URL provenance).
- `events`: append-only agent log / SSE history so reconnecting clients catch up.
- `api_cache`: cached HTTP responses from arXiv/OpenAlex/S2/PubMed to stay within rate limits.
- `embedding_cache`: cached local embeddings keyed by SHA-256 hash of normalized text.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.config import get_settings


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with WAL mode and Row access."""
    target = db_path or get_settings().db_path
    target.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # WAL improves concurrent reads while a background agent run writes snapshots.
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success, rolls back on error, and closes cleanly."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'created',
    state_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS papers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    paper_id TEXT NOT NULL,
    title TEXT NOT NULL,
    authors_json TEXT NOT NULL DEFAULT '[]',
    year INTEGER,
    venue TEXT,
    doi TEXT,
    url TEXT,
    pdf_url TEXT,
    abstract TEXT,
    source TEXT NOT NULL,
    is_open_access INTEGER NOT NULL DEFAULT 0,
    is_user_upload INTEGER NOT NULL DEFAULT 0,
    relevance_score REAL NOT NULL DEFAULT 0.0,
    raw_metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    UNIQUE(project_id, paper_id),
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    agent TEXT NOT NULL,
    event_type TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    message TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS api_cache (
    cache_key TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS embedding_cache (
    text_hash TEXT PRIMARY KEY,
    model_name TEXT NOT NULL,
    vector_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def init_db(db_path: Path | None = None) -> None:
    """Create all tables if they do not already exist."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)


def check_db_health(db_path: Path | None = None) -> tuple[bool, str]:
    """Run a lightweight SELECT 1 health check and return (ok, detail)."""
    try:
        with db_session(db_path) as conn:
            row = conn.execute("SELECT 1 AS ok;").fetchone()
            return (bool(row and row["ok"] == 1), "connected")
    except Exception as exc:
        return (False, str(exc))


def get_api_cache(cache_key: str, db_path: Path | None = None) -> object | None:
    """Return cached JSON response if present and not expired, otherwise None."""
    now_iso = utc_now_iso()
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT response_json, expires_at FROM api_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
    if row is None or row["expires_at"] <= now_iso:
        return None
    return json.loads(row["response_json"])


def save_api_cache(
    cache_key: str,
    source: str,
    payload: object,
    expires_at_iso: str,
    db_path: Path | None = None,
) -> None:
    """Store a serialized JSON API response in SQLite cache."""
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO api_cache (cache_key, source, response_json, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                response_json = excluded.response_json,
                created_at = excluded.created_at,
                expires_at = excluded.expires_at
            """,
            (cache_key, source, json.dumps(payload), utc_now_iso(), expires_at_iso),
        )


def upsert_project_state(
    project_id: str,
    topic: str,
    status: str,
    state_dict: dict,
    db_path: Path | None = None,
) -> None:
    """Persist the latest serialized ResearchState snapshot for crash-safe resuming."""
    now = utc_now_iso()
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO projects (id, topic, status, state_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                topic = excluded.topic,
                status = excluded.status,
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (project_id, topic, status, json.dumps(state_dict), now, now),
        )


def replace_project_papers(
    project_id: str,
    papers: list[dict],
    db_path: Path | None = None,
) -> None:
    """Persist normalized paper metadata per project (DOI/URL provenance record)."""
    now = utc_now_iso()
    with db_session(db_path) as conn:
        conn.execute("DELETE FROM papers WHERE project_id = ?", (project_id,))
        for p in papers:
            conn.execute(
                """
                INSERT INTO papers (
                    project_id, paper_id, title, authors_json, year, venue, doi, url,
                    pdf_url, abstract, source, is_open_access, is_user_upload,
                    relevance_score, raw_metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    p.get("paper_id", ""),
                    p.get("title", ""),
                    json.dumps(p.get("authors") or []),
                    p.get("year"),
                    p.get("venue") or "",
                    p.get("doi"),
                    p.get("url") or "",
                    p.get("pdf_url"),
                    p.get("abstract") or "",
                    p.get("source") or "",
                    1 if p.get("is_open_access") else 0,
                    1 if p.get("is_user_upload") else 0,
                    float(p.get("relevance_score") or 0.0),
                    json.dumps(p),
                    now,
                ),
            )


def append_event(
    project_id: str,
    agent: str,
    event_type: str,
    level: str,
    message: str,
    payload: dict | None = None,
    db_path: Path | None = None,
) -> int:
    """Append a structured run event to SQLite for live SSE catch-up on reconnect."""
    with db_session(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO events (project_id, agent, event_type, level, message, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (project_id, agent, event_type, level, message, json.dumps(payload or {}), utc_now_iso()),
        )
        return int(cursor.lastrowid)


def list_projects(db_path: Path | None = None) -> list[dict]:
    """Return all projects ordered by most recently updated first."""
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT id, topic, status, state_json, created_at, updated_at FROM projects ORDER BY updated_at DESC"
        ).fetchall()
    items: list[dict] = []
    for row in rows:
        state = json.loads(row["state_json"] or "{}")
        items.append(
            {
                "project_id": row["id"],
                "topic": row["topic"],
                "status": row["status"],
                "paper_count": len(state.get("papers") or []),
                "revision_count": int(state.get("revision_count") or 0),
                "has_draft": bool((state.get("draft") or {}).get("full_markdown")),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )
    return items


def get_project_row(project_id: str, db_path: Path | None = None) -> dict | None:
    """Return one project row with parsed `state` dict, or None if missing."""
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT id, topic, status, state_json, created_at, updated_at FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "project_id": row["id"],
        "topic": row["topic"],
        "status": row["status"],
        "state": json.loads(row["state_json"] or "{}"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def delete_project_row(project_id: str, db_path: Path | None = None) -> bool:
    """Delete a project (and cascade-delete its papers & events rows)."""
    with db_session(db_path) as conn:
        cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        return cursor.rowcount > 0


def list_events(project_id: str, after_id: int = 0, db_path: Path | None = None) -> list[dict]:
    """Return chronological events for a project strictly after `after_id`."""
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, project_id, agent, event_type, level, message, payload_json, created_at
            FROM events
            WHERE project_id = ? AND id > ?
            ORDER BY id ASC
            """,
            (project_id, after_id),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "project_id": row["project_id"],
            "agent": row["agent"],
            "event_type": row["event_type"],
            "level": row["level"],
            "message": row["message"],
            "payload": json.loads(row["payload_json"] or "{}"),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
