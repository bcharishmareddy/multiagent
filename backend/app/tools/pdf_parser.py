"""
PDF validation, safe storage, OA download, and page-level text extraction (PyMuPDF).

Security checks for user uploads:
- Extension must be `.pdf`
- Size must be <= MAX_UPLOAD_MB (default 20 MB)
- First 5 bytes must match the PDF magic header `%PDF-`
- Stored on disk under a generated UUID filename (never trusting user filenames)
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx
import pymupdf

from app.config import get_settings

PDF_MAGIC_HEADER = b"%PDF-"


class UploadValidationError(ValueError):
    """Raised when an uploaded file fails PDF type, header, or size validation."""


@dataclass
class PageText:
    """Extracted text from one 1-indexed page of a PDF."""

    page_number: int
    text: str


def validate_pdf_bytes(filename: str, content: bytes, max_mb: int | None = None) -> None:
    """Validate uploaded PDF filename, file size, and magic header bytes."""
    limit_mb = max_mb if max_mb is not None else get_settings().max_upload_mb
    max_bytes = limit_mb * 1024 * 1024

    if not filename or not filename.lower().endswith(".pdf"):
        raise UploadValidationError("Only .pdf files are allowed.")

    if len(content) == 0:
        raise UploadValidationError("Uploaded PDF file is empty.")

    if len(content) > max_bytes:
        raise UploadValidationError(f"PDF exceeds maximum allowed size of {limit_mb} MB.")

    if not content.startswith(PDF_MAGIC_HEADER):
        raise UploadValidationError("File content is not a valid PDF (missing %PDF- header).")


def save_validated_upload(
    project_id: str,
    original_filename: str,
    content: bytes,
    *,
    uploads_dir: Path | None = None,
    max_mb: int | None = None,
) -> Path:
    """Validate and store a user-uploaded PDF using a safe UUID filename."""
    validate_pdf_bytes(original_filename, content, max_mb=max_mb)

    safe_project_id = re.sub(r"[^a-zA-Z0-9_-]", "", project_id)
    if not safe_project_id:
        raise UploadValidationError("Invalid project_id.")

    base = (uploads_dir or get_settings().uploads_path).resolve()
    project_dir = (base / safe_project_id).resolve()
    # Guard against path traversal escaping the uploads root.
    if not str(project_dir).startswith(str(base)):
        raise UploadValidationError("Invalid upload destination path.")

    project_dir.mkdir(parents=True, exist_ok=True)
    target = project_dir / f"{uuid.uuid4().hex}.pdf"
    target.write_bytes(content)
    return target


def extract_pdf_pages(pdf_path: Path) -> list[PageText]:
    """Extract cleaned text per page from a local PDF file using PyMuPDF."""
    pages: list[PageText] = []
    with pymupdf.open(str(pdf_path)) as doc:
        for index, page in enumerate(doc, start=1):
            raw_text = page.get_text("text") or ""
            cleaned = re.sub(r"[ \t]+", " ", raw_text)
            cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
            if cleaned:
                pages.append(PageText(page_number=index, text=cleaned))
    return pages


async def download_open_access_pdf(
    pdf_url: str,
    project_id: str,
    paper_id: str,
    *,
    papers_dir: Path | None = None,
    max_mb: int = 20,
    timeout: float = 25.0,
) -> Path | None:
    """
    Attempt to download an open-access PDF safely.

    Returns the local file path if successful and valid PDF, or None otherwise
    (never raises on paywalls, HTML landing pages, or oversized responses).
    """
    if not pdf_url or not pdf_url.lower().startswith(("http://", "https://")):
        return None

    safe_project = re.sub(r"[^a-zA-Z0-9_-]", "", project_id)
    safe_paper = re.sub(r"[^a-zA-Z0-9_-]", "", paper_id)
    target_dir = (papers_dir or get_settings().papers_path).resolve() / safe_project
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{safe_paper}.pdf"

    if target_path.exists() and target_path.stat().st_size > 0:
        return target_path

    max_bytes = max_mb * 1024 * 1024
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "SciAgentResearchPlatform/0.1 (open-access PDF reader)"},
        ) as client:
            async with client.stream("GET", pdf_url) as response:
                if response.status_code != 200:
                    return None
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        return None
                    chunks.append(chunk)
                data = b"".join(chunks)
    except Exception:
        return None

    if not data.startswith(PDF_MAGIC_HEADER):
        return None

    target_path.write_bytes(data)
    return target_path
