"""
SINGLE Gemini LLM gateway for the entire platform.

Keeping all LLM calls in this one file means swapping providers later only
requires editing this module — no agent imports `google.genai` directly.

Features:
- Reads `GEMINI_API_KEY` and `LLM_MODEL` from `.env` via `config.py`
- Structured JSON outputs validated against Pydantic v2 schemas
- Retries up to 2 times (3 total attempts) when JSON/schema validation fails
- Exponential backoff on HTTP 429 / transient rate-limit errors
"""

from __future__ import annotations

import json
import random
import re
import time
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"


class LLMConfigError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or misconfigured."""


def load_prompt(prompt_name: str) -> str:
    """Read a prompt template text file from `backend/app/prompts/`."""
    path = PROMPTS_DIR / f"{prompt_name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8").strip()


def _strip_code_fences(raw_text: str) -> str:
    """Remove accidental ```json ... ``` markdown wrappers if returned."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _is_retryable_error(exc: Exception) -> bool:
    """Detect HTTP 429 / quota / transient 5xx failures worth backing off on."""
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "429",
            "rate limit",
            "resource_exhausted",
            "unavailable",
            "503",
            "500",
            "504",
            "deadline_exceeded",
            "timeout",
        )
    )


class GeminiClient:
    """Thin wrapper around the official `google-genai` SDK with structured JSON retries."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        settings = get_settings()
        self.api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self.model = (model if model is not None else settings.llm_model).strip() or "gemini-3.8-flash"
        self._client = None

    def _get_sdk_client(self):
        if not self.api_key:
            raise LLMConfigError(
                "GEMINI_API_KEY is not set. Copy `.env.example` to `.env` and add your Gemini API key."
            )
        if self._client is None:
            from google import genai
            from google.genai import types

            # Explicit 40s timeout + disable hidden SDK retry stacking so 503/504 fail fast.
            http_opts = {"timeout": 40000}
            if hasattr(types, "HttpRetryOptions"):
                http_opts["retry_options"] = types.HttpRetryOptions(attempts=1)
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(**http_opts),
            )
        return self._client

    def _call_raw(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
        schema_model: type[BaseModel] | None = None,
        temperature: float = 0.2,
        max_rate_retries: int = 2,
    ) -> str:
        """Invoke Gemini with exponential backoff on rate limits / transient errors."""
        from google.genai import types

        client = self._get_sdk_client()
        config_kwargs: dict = {"temperature": temperature}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if schema_model is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = schema_model

        config = types.GenerateContentConfig(**config_kwargs)

        last_exc: Exception | None = None
        for attempt in range(max_rate_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=config,
                )
                return response.text or ""
            except Exception as exc:
                last_exc = exc
                if attempt >= max_rate_retries or not _is_retryable_error(exc):
                    raise
                delay = min(20.0, (2 ** (attempt + 1)) + random.uniform(0.2, 0.8))
                time.sleep(delay)

        raise last_exc or RuntimeError("Gemini call failed without response.")

    def generate_structured(
        self,
        prompt: str,
        schema_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        max_json_retries: int = 2,
    ) -> T:
        """
        Generate JSON matching `schema_model` and validate it with Pydantic.

        On invalid JSON or schema mismatch, retries up to `max_json_retries` times
        (default 2, so up to 3 total attempts) with validation error feedback.
        """
        current_prompt = prompt
        last_error: Exception | None = None

        for attempt in range(max_json_retries + 1):
            raw_text = self._call_raw(
                current_prompt,
                system_instruction=system_instruction,
                schema_model=schema_model,
                temperature=temperature,
            )
            cleaned = _strip_code_fences(raw_text)
            try:
                return schema_model.model_validate_json(cleaned)
            except (ValidationError, ValueError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt >= max_json_retries:
                    break
                current_prompt = (
                    f"{prompt}\n\n"
                    f"PREVIOUS OUTPUT FAILED VALIDATION (attempt {attempt + 1}):\n"
                    f"{exc}\n\n"
                    "Return ONLY valid JSON that strictly matches the requested schema."
                )

        raise ValueError(
            f"LLM output failed {schema_model.__name__} validation after "
            f"{max_json_retries + 1} attempts: {last_error}"
        )

    def generate_text(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
        temperature: float = 0.3,
    ) -> str:
        """Generate plain text/markdown output when a JSON schema is not needed."""
        return self._call_raw(
            prompt,
            system_instruction=system_instruction,
            schema_model=None,
            temperature=temperature,
        )
