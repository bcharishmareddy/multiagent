"""Phase 6 tests: project CRUD, PDF upload validation, draft autosave, and SSE catch-up."""

from __future__ import annotations

import pymupdf
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def test_project_crud_upload_and_draft_autosave(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "p6.db"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PAPERS_DIR", str(tmp_path / "papers"))
    get_settings.cache_clear()

    try:
        with TestClient(create_app()) as client:
            # Create project
            created = client.post(
                "/api/projects",
                json={"topic": "Using deep learning to detect plant diseases from leaf images"},
            )
            assert created.status_code == 200
            project_id = created.json()["project_id"]

            # List projects
            listing = client.get("/api/projects")
            assert listing.status_code == 200
            assert any(p["project_id"] == project_id for p in listing.json())

            # Reject non-PDF upload
            bad = client.post(
                f"/api/projects/{project_id}/upload",
                files={"files": ("notes.txt", b"hello", "text/plain")},
            )
            assert bad.status_code == 400

            # Accept valid PDF upload
            good = client.post(
                f"/api/projects/{project_id}/upload",
                files={"files": ("starter.pdf", _make_pdf_bytes("Starter leaf disease paper."), "application/pdf")},
            )
            assert good.status_code == 200
            assert good.json()["paper_count"] == 1

            # Autosave draft edit
            saved = client.patch(
                f"/api/projects/{project_id}/draft",
                json={"full_markdown": "# Edited Report\n\nSaved draft text."},
            )
            assert saved.status_code == 200
            assert saved.json()["saved"] is True

            # Verify persisted on reload
            detail = client.get(f"/api/projects/{project_id}")
            assert detail.status_code == 200
            assert "Edited Report" in detail.json()["state"]["draft"]["full_markdown"]
            assert len(detail.json()["events"]) >= 2

            # Delete project cleanly
            deleted = client.delete(f"/api/projects/{project_id}")
            assert deleted.status_code == 200
            assert client.get(f"/api/projects/{project_id}").status_code == 404
    finally:
        get_settings.cache_clear()
