"""Health check endpoint used by startup checks, tests, and the frontend banner."""

from fastapi import APIRouter

from app.config import get_settings
from app.db import check_db_health

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check() -> dict:
    """Return service status without exposing any secret values."""
    settings = get_settings()
    db_ok, db_detail = check_db_health()
    chroma_ready = settings.chroma_path.exists()

    return {
        "status": "ok" if db_ok and chroma_ready else "degraded",
        "service": "ai-research-platform",
        "sqlite": {"ok": db_ok, "detail": db_detail},
        "chromadb": {"ok": chroma_ready, "path": str(settings.chroma_path)},
        "embeddings": {
            "provider": settings.embedding_provider,
            "model": (
                settings.gemini_embedding_model
                if settings.embedding_provider.strip().lower() == "gemini"
                else settings.embedding_model
            ),
        },
        "llm": {
            "provider": "gemini",
            "model": settings.llm_model,
            "api_key_configured": bool(settings.gemini_api_key.strip()),
        },
        "paper_sources": {
            "arxiv": {"enabled": True, "api_key_configured": False},
            "semantic_scholar": {
                "enabled": True,
                "api_key_configured": bool(settings.semantic_scholar_api_key.strip()),
            },
            "openalex": {
                "enabled": True,
                "api_key_configured": bool(settings.openalex_api_key.strip()),
            },
            "pubmed": {
                "enabled": True,
                "api_key_configured": bool(settings.ncbi_api_key.strip()),
            },
        },
    }
