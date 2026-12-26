"""Phase 1 tests: config, SQLite init, and GET /api/health endpoint."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_endpoint_returns_ok(tmp_path, monkeypatch):
    """Health check returns 200 and reports SQLite, ChromaDB, and LLM status safely."""
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PAPERS_DIR", str(tmp_path / "papers"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("LLM_MODEL", "gemini-3.8-flash")

    # Clear cached settings so monkeypatched env vars take effect.
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            response = client.get("/api/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["sqlite"]["ok"] is True
        assert data["chromadb"]["ok"] is True
        assert data["llm"]["model"] == "gemini-3.8-flash"
        assert data["llm"]["api_key_configured"] is False
        # Ensure no secret field values leak in the response.
        assert "gemini_api_key" not in str(data).lower()
    finally:
        get_settings.cache_clear()
