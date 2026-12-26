"""
Critic (Fact-Checking) Agent — TWO checks:
1. Code check (deterministic Python):
   - Every cited ID like [P3] must exist in the project's knowledge base.
   - Every DOI and URL appearing in the draft prose must come from stored API/upload metadata.
2. LLM claim check:
   - Compares draft claims against retrieved <paper_data> chunks.
   - Labels each claim `supported`, `partly_supported`, or `unsupported` with a reason.
   - Routes issues to `writer` (wording/citation fixes) or `literature` (missing evidence).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from app.db import utc_now_iso
from app.models.state import ClaimVerdict, CriticIssue, CriticRoute, LogEntry, ResearchState
from app.rag.service import format_chunks_for_prompt, retrieve_chunks
from app.rag.vector_store import VectorStore
from app.tools.dedup import normalize_doi
from app.tools.llm_client import GeminiClient, load_prompt

CITATION_PATTERN = re.compile(r"\[(P\d+)\]")
DOI_PATTERN = re.compile(r"\b(10\.\d{4,9}/[^\s\)\],;>\"]+)")
URL_PATTERN = re.compile(r"(https?://[^\s\)\],;>\"]+)")


class ClaimCheckItem(BaseModel):
    claim_text: str
    verdict: ClaimVerdict
    reason: str
    cited_paper_ids: list[str] = Field(default_factory=list)
    supporting_chunk_ids: list[str] = Field(default_factory=list)
    route_to: CriticRoute = "none"


class CriticLLMOutput(BaseModel):
    """Structured JSON returned by Gemini for claim-level fact-checking."""

    claims: list[ClaimCheckItem] = Field(default_factory=list)
    missing_evidence_queries: list[str] = Field(default_factory=list)


def _draft_prose_without_references(state: ResearchState) -> str:
    """Check only LLM-written prose (code-generated References already come from APIs)."""
    if state.draft is None:
        return ""
    return "\n\n".join(
        [
            state.draft.title,
            state.draft.abstract,
            state.draft.introduction,
            state.draft.literature_review,
            state.draft.research_gaps,
            state.draft.hypotheses,
            state.draft.proposed_methodology,
            state.draft.limitations,
        ]
    )


def run_code_checks(state: ResearchState) -> list[CriticIssue]:
    """Deterministic Python verification of every cited [Pn], DOI, and URL in draft prose."""
    prose = _draft_prose_without_references(state)
    issues: list[CriticIssue] = []

    valid_paper_ids = {p.paper_id for p in state.papers}
    valid_dois = {normalize_doi(p.doi) for p in state.papers if p.doi}
    valid_urls: set[str] = set()
    for p in state.papers:
        if p.url:
            valid_urls.add(p.url.rstrip(".").strip())
        if p.pdf_url:
            valid_urls.add(p.pdf_url.rstrip(".").strip())
        if p.doi:
            nd = normalize_doi(p.doi)
            valid_urls.add(f"https://doi.org/{nd}")
            valid_urls.add(f"http://doi.org/{nd}")

    # 1. Citation ID check
    seen_bad_ids: set[str] = set()
    for match in CITATION_PATTERN.findall(prose):
        if match not in valid_paper_ids and match not in seen_bad_ids:
            seen_bad_ids.add(match)
            issues.append(
                CriticIssue(
                    issue_id=f"CODE_ID_{match}",
                    kind="code",
                    claim_text=f"Citation [{match}]",
                    verdict="unsupported",
                    reason=f"Cited paper ID [{match}] does not exist in the project knowledge base.",
                    cited_paper_ids=[match],
                    supporting_chunk_ids=[],
                    route_to="writer",
                )
            )

    # 2. DOI provenance check
    seen_bad_dois: set[str] = set()
    for raw_doi in DOI_PATTERN.findall(prose):
        cleaned = raw_doi.rstrip(".").strip()
        norm = normalize_doi(cleaned)
        if norm not in valid_dois and norm not in seen_bad_dois:
            seen_bad_dois.add(norm)
            issues.append(
                CriticIssue(
                    issue_id=f"CODE_DOI_{len(issues) + 1}",
                    kind="code",
                    claim_text=f"DOI {cleaned}",
                    verdict="unsupported",
                    reason=f"DOI '{cleaned}' was not returned by any scholarly API response in this project.",
                    route_to="writer",
                )
            )

    # 3. URL provenance check
    seen_bad_urls: set[str] = set()
    for raw_url in URL_PATTERN.findall(prose):
        cleaned = raw_url.rstrip(".").strip()
        if cleaned not in valid_urls and cleaned not in seen_bad_urls:
            seen_bad_urls.add(cleaned)
            issues.append(
                CriticIssue(
                    issue_id=f"CODE_URL_{len(issues) + 1}",
                    kind="code",
                    claim_text=cleaned,
                    verdict="unsupported",
                    reason=f"URL '{cleaned}' does not match any verified URL stored from paper APIs.",
                    route_to="writer",
                )
            )

    return issues


def run_critic_agent(
    state: ResearchState,
    *,
    llm: GeminiClient | None = None,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
) -> ResearchState:
    """Run both deterministic code checks and LLM claim verification against ChromaDB."""
    updated = state.model_copy(deep=True)
    client = llm or GeminiClient()
    store = vector_store or VectorStore()

    if updated.draft is None:
        updated.node_statuses["critic"] = "failed"
        updated.error = "No draft available to fact-check."
        return updated

    # Check (a): Deterministic code checks
    code_issues = run_code_checks(updated)

    # Check (b): LLM claim-by-claim check grounded in retrieved chunks
    valid_paper_ids = {p.paper_id for p in updated.papers}
    valid_chunk_ids = store.list_chunk_ids_for_project(updated.project_id)

    prose = _draft_prose_without_references(updated)
    evidence_chunks = retrieve_chunks(
        updated.project_id,
        f"{updated.topic} {updated.draft.abstract[:300]} {updated.draft.literature_review[:300]}",
        top_k=min(12, max(6, len(updated.papers))),
        vector_store=store,
        db_path=db_path,
        encoder=encoder,
    )

    prompt = (
        f"Research topic: {updated.topic}\n\n"
        f"Draft prose to verify:\n{prose[:6000]}\n\n"
        f"Retrieved knowledge base evidence:\n{format_chunks_for_prompt(evidence_chunks)}\n\n"
        "Compare the draft's key factual claims against the retrieved <paper_data> chunks and return structured JSON."
    )

    llm_out = client.generate_structured(
        prompt,
        CriticLLMOutput,
        system_instruction=load_prompt("critic"),
        temperature=0.1,
    )

    claim_issues: list[CriticIssue] = []
    for idx, item in enumerate(llm_out.claims, start=1):
        clean_papers = [pid for pid in item.cited_paper_ids if pid in valid_paper_ids]
        clean_chunks = [cid for cid in item.supporting_chunk_ids if cid in valid_chunk_ids]
        route: CriticRoute = "none" if item.verdict == "supported" else (item.route_to if item.route_to != "none" else "writer")
        claim_issues.append(
            CriticIssue(
                issue_id=f"CLAIM_{idx}",
                kind="claim",
                claim_text=item.claim_text,
                verdict=item.verdict,
                reason=item.reason,
                cited_paper_ids=clean_papers,
                supporting_chunk_ids=clean_chunks,
                route_to=route,
            )
        )

    updated.critic_issues = code_issues + claim_issues
    updated.missing_evidence_queries = [q.strip() for q in llm_out.missing_evidence_queries if q.strip()][:2]

    supported_n = sum(1 for i in updated.critic_issues if i.verdict == "supported")
    partly_n = sum(1 for i in updated.critic_issues if i.verdict == "partly_supported")
    unsupported_n = sum(1 for i in updated.critic_issues if i.verdict == "unsupported")

    updated.logs.append(
        LogEntry(
            timestamp=utc_now_iso(),
            agent="critic",
            level="warning" if unsupported_n > 0 else "info",
            message=(
                f"Fact-check: {supported_n} supported, {partly_n} partly supported, "
                f"{unsupported_n} unsupported ({len(code_issues)} code issue(s))."
            ),
        )
    )
    updated.node_statuses["critic"] = "done"
    return updated
