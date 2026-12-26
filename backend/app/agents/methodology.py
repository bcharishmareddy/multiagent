"""
Methodology Agent:
1. Suggests datasets, models, baselines, evaluation metrics, and an experiment plan.
2. Builds the paper metrics comparison table using ordinary Python code
   (`metrics_table.build_comparison_table`). NO LLM-generated code is executed.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.db import utc_now_iso
from app.models.state import LogEntry, MethodologyPlan, ResearchState
from app.tools.llm_client import GeminiClient, load_prompt
from app.tools.metrics_table import build_comparison_table


class MethodologyLLMOutput(BaseModel):
    """Structured JSON returned by Gemini for the experimental plan."""

    datasets: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    baselines: list[str] = Field(default_factory=list)
    evaluation_metrics: list[str] = Field(default_factory=list)
    experiment_steps: list[str] = Field(default_factory=list)
    rationale: str = ""


def run_methodology_agent(
    state: ResearchState,
    *,
    llm: GeminiClient | None = None,
) -> ResearchState:
    """Propose an experiment plan for the selected gaps + compute the Python metrics table."""
    updated = state.model_copy(deep=True)
    client = llm or GeminiClient()

    selected_ids = set(updated.selected_gap_ids)
    selected_gaps = [g for g in updated.gaps if not selected_ids or g.gap_id in selected_ids]
    selected_gap_ids = {g.gap_id for g in selected_gaps}
    linked_hypotheses = [h for h in updated.hypotheses if not selected_gap_ids or h.gap_id in selected_gap_ids]

    gaps_text = "\n".join(f"- [{g.gap_id}] {g.title}: {g.description}" for g in selected_gaps) or "None specified."
    hyp_text = (
        "\n".join(f"- [{h.hypothesis_id} -> {h.gap_id}] {h.statement} (Test: {h.testable_prediction})" for h in linked_hypotheses)
        or "None specified."
    )
    findings_text = "\n".join(
        f"- {f.paper_id}: method={f.method}; dataset={f.dataset}; metrics={f.metrics}; limitations={f.limitations}"
        for f in updated.extracted_findings
    ) or "None extracted."

    prompt = (
        f"Research topic: {updated.topic}\n\n"
        f"Selected research gaps:\n{gaps_text}\n\n"
        f"Hypotheses:\n{hyp_text}\n\n"
        f"Extracted paper findings:\n{findings_text}\n\n"
        "Propose a reproducible methodology with datasets, models, baselines, "
        "evaluation metrics, experiment steps, and rationale."
    )

    plan_out = client.generate_structured(
        prompt,
        MethodologyLLMOutput,
        system_instruction=load_prompt("methodology"),
        temperature=0.25,
    )

    # Pure-Python deterministic comparison table (missing values -> "not reported").
    headers, rows, table_md = build_comparison_table(updated.papers, updated.extracted_findings)

    updated.methodology = MethodologyPlan(
        datasets=plan_out.datasets,
        models=plan_out.models,
        baselines=plan_out.baselines,
        evaluation_metrics=plan_out.evaluation_metrics,
        experiment_steps=plan_out.experiment_steps,
        rationale=plan_out.rationale,
        comparison_table_headers=headers,
        comparison_table_rows=rows,
        comparison_table_md=table_md,
    )
    updated.logs.append(
        LogEntry(
            timestamp=utc_now_iso(),
            agent="methodology",
            message=(
                f"Prepared methodology ({len(plan_out.models)} models, {len(plan_out.datasets)} datasets) "
                f"and Python comparison table ({len(rows)} rows)."
            ),
        )
    )
    updated.node_statuses["methodology"] = "done"
    return updated
