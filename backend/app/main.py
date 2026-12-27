"""FastAPI entrypoint for the Scientific Research Automation Platform."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.export import router as export_router
from app.api.health import router as health_router
from app.api.projects import router as projects_router
from app.api.stream import router as stream_router
from app.api.workspace import router as workspace_router
from app.config import get_settings
from app.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure runtime folders and SQLite schema exist before serving requests."""
    settings = get_settings()
    settings.ensure_directories()
    init_db()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    app = FastAPI(
        title="AI-Powered Scientific Research Automation Platform",
        description="Multi-agent research assistant for literature search, RAG, gap analysis, and report drafting.",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Support one or comma-separated FRONTEND_ORIGIN values for Vercel/production CORS.
    configured_origins = [
        origin.strip().rstrip("/")
        for origin in settings.frontend_origin.split(",")
        if origin.strip()
    ]
    allowed_origins = list(
        {
            *configured_origins,
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        }
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        # Allow this project's Vercel production & preview subdomains cleanly.
        allow_origin_regex=r"^https://portfolio-f5p6([a-z0-9-]*)?\.vercel\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(projects_router)
    app.include_router(stream_router)
    app.include_router(workspace_router)
    app.include_router(export_router)
    return app


app = create_app()
