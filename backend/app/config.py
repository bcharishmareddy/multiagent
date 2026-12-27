"""
Application configuration loaded from environment variables / `.env`.

All secrets live in `.env` (never hardcoded here). Use `.env.example` as a guide.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root is two levels above `backend/app/config.py` locally.
# Inside Docker (`/app/app/config.py`), parents[2] is `/`, so fall back to `/app`.
_candidate_root = Path(__file__).resolve().parents[2]
ROOT_DIR = Path(__file__).resolve().parents[1] if _candidate_root == Path("/") else _candidate_root


class Settings(BaseSettings):
    """Typed application settings validated by Pydantic v2."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM settings (Gemini API via google-genai SDK)
    gemini_api_key: str = ""
    llm_model: str = "gemini-3.8-flash"

    # Optional paper API keys and polite-pool identifiers
    semantic_scholar_api_key: str = ""
    openalex_api_key: str = ""
    openalex_mailto: str = ""
    ncbi_api_key: str = ""
    ncbi_email: str = ""
    ncbi_tool: str = "ai-research-platform"

    # Embeddings: "local" (all-MiniLM-L6-v2 on CPU) or "gemini" (low-RAM cloud API)
    embedding_provider: str = "local"
    embedding_model: str = "all-MiniLM-L6-v2"
    gemini_embedding_model: str = "gemini-embedding-001"
    chroma_persist_dir: str = "./data/chroma"

    # SQLite and file storage
    sqlite_db_path: str = "./data/app.db"
    upload_dir: str = "./data/uploads"
    papers_dir: str = "./data/papers"
    max_upload_mb: int = 20

    # Server & CORS settings
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_origin: str = "http://localhost:5173"

    def resolve_path(self, raw_path: str) -> Path:
        """Resolve a relative config path against the repository root."""
        p = Path(raw_path)
        return p if p.is_absolute() else (ROOT_DIR / p).resolve()

    @property
    def db_path(self) -> Path:
        return self.resolve_path(self.sqlite_db_path)

    @property
    def chroma_path(self) -> Path:
        return self.resolve_path(self.chroma_persist_dir)

    @property
    def uploads_path(self) -> Path:
        return self.resolve_path(self.upload_dir)

    @property
    def papers_path(self) -> Path:
        return self.resolve_path(self.papers_dir)

    def ensure_directories(self) -> None:
        """Create local runtime directories if they do not exist yet."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.chroma_path.mkdir(parents=True, exist_ok=True)
        self.uploads_path.mkdir(parents=True, exist_ok=True)
        self.papers_path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings singleton."""
    settings = Settings()
    settings.ensure_directories()
    return settings
