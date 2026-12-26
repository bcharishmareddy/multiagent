"""Phase 5 tests: Python metrics table, Critic code checks, Writer/Literature revision loops, max-loop flagging."""

from __future__ import annotations

import json

import pytest
from langgraph.types import Command

from app.agents.analysis import AnalysisLLMOutput, MetricEntry, PaperFindingLLM
from app.agents.critic import ClaimCheckItem, CriticLLMOutput, run_code_checks
from app.agents.methodology import MethodologyLLMOutput
from app.agents.writer import DraftSectionsLLMOutput
from app.db import init_db
from app.graph.workflow import build_research_graph, open_checkpointer
from app.models.state import (
    DraftReport,
    Hypothesis,
    PaperFinding,
    PaperRecord,
    ResearchGap,
    ResearchState,
)
from app.rag.vector_store import VectorStore
from app.tools.llm_client import GeminiClient
from app.tools.metrics_table import build_bibtex, build_comparison_table, build_references_markdown


class ScriptedLLM(GeminiClient):
    """Returns scripted structured JSON responses sequentially per schema class or call order."""

    def __init__(self, responses: list[str]):
        super().__init__(api_key="fake", model="fake")
        self.responses = list(responses)
        self.index = 0

    def _call_raw(self, prompt: str, **kwargs) -> str:
        out = self.responses[self.index]
        self.index += 1
        return out


def _tiny_encoder(texts: list[str]) -> list[list[float]]:
    return [[1.0, 0.5, float(len(t) % 7) / 10.0 + 0.1] for t in texts]


def test_metrics_table_and_code_references_and_bibtex():
    papers = [
        PaperRecord(
            paper_id="P1",
            title="Tomato Leaf CNN",
            authors=["Alice Smith", "Bob Lee"],
            year=2024,
            venue="Plant AI",
            doi="10.1000/tomato.1",
            url="https://doi.org/10.1000/tomato.1",
            source="openalex",
        ),
        PaperRecord(
            paper_id="P2",
            title="Bean Leaf ViT",
            authors=["Priya Nair"],
            year=2025,
            venue="Agri Vision",
            source="pubmed",
        ),
    ]
    findings = [
        PaperFinding(
            paper_id="P1",
            method="ResNet50",
            dataset="PlantVillage",
            metrics={"Accuracy": "96.4%", "F1": "95.8%"},
        ),
        PaperFinding(
            paper_id="P2",
            method="ViT-Tiny",
            dataset="FieldBeans",
            metrics={"Accuracy": "92.1%"},  # F1 missing -> must show "not reported"
        ),
    ]

    headers, rows, md = build_comparison_table(papers, findings)
    assert headers == ["Paper", "Year", "Method", "Dataset", "Accuracy", "F1"]
    assert rows[0]["Accuracy"] == "96.4%"
    assert rows[1]["F1"] == "not reported"
    assert "not reported" in md

    refs = build_references_markdown(papers)
    assert "**[P1]**" in refs and "10.1000/tomato.1" in refs
    assert "**[P2]**" in refs and "Priya Nair" in refs

    bib = build_bibtex(papers)
    assert "@article{P1_Smith2024," in bib
    assert "doi = {10.1000/tomato.1}" in bib


def test_critic_code_checks_catch_fake_citation_doi_and_url():
    state = ResearchState(
        project_id="p-check",
        topic="plant disease",
        papers=[
            PaperRecord(
                paper_id="P1",
                title="Real Paper",
                doi="10.1038/s41598-022-21498-5",
                url="https://pubmed.ncbi.nlm.nih.gov/36329073/",
                source="pubmed",
            )
        ],
        draft=DraftReport(
            title="Report",
            abstract="Valid citation [P1] and DOI 10.1038/s41598-022-21498-5.",
            introduction=(
                "Fake citation [P99], fake DOI 10.9999/fake.doi, "
                "and fake URL https://evil.example/invented."
            ),
            literature_review="See https://pubmed.ncbi.nlm.nih.gov/36329073/ for details.",
        ),
    )

    issues = run_code_checks(state)
    texts = " | ".join(i.claim_text for i in issues)
    assert "P99" in texts
    assert "10.9999/fake.doi" in texts
    assert "https://evil.example/invented" in texts
    assert "s41598-022-21498-5" not in texts
    assert "36329073" not in texts
    assert all(i.kind == "code" and i.route_to == "writer" for i in issues)


def _base_analysis_json() -> str:
    return AnalysisLLMOutput(
        extracted_findings=[
            PaperFindingLLM(
                paper_id="P1",
                problem="Tomato leaf disease detection",
                method="ResNet50",
                dataset="PlantVillage",
                metrics=[MetricEntry(name="Accuracy", value="96.4%")],
                results="96.4% accuracy on lab images.",
                limitations="No field tests.",
                supporting_chunk_ids=["P1_p0_c0"],
            )
        ],
        gaps=[
            ResearchGap(
                gap_id="G1",
                title="Field generalization gap",
                description="Few field tests reported.",
                supporting_paper_ids=["P1"],
                supporting_chunk_ids=["P1_p0_c0"],
            )
        ],
        hypotheses=[
            Hypothesis(
                hypothesis_id="H1",
                gap_id="G1",
                statement="Augmentation helps in field images.",
                testable_prediction="F1 rises by 5%.",
                supporting_paper_ids=["P1"],
                supporting_chunk_ids=["P1_p0_c0"],
            )
        ],
    ).model_dump_json()


def _base_methodology_json() -> str:
    return MethodologyLLMOutput(
        datasets=["PlantVillage", "PlantDoc"],
        models=["ResNet50", "ViT-Small"],
        baselines=["MobileNetV2"],
        evaluation_metrics=["Accuracy", "Macro-F1"],
        experiment_steps=["Split data", "Train baseline", "Evaluate on field set"],
        rationale="Directly tests lab-to-field gap.",
    ).model_dump_json()


def _draft_json(intro: str = "Based on [P1], CNNs work well on leaf images.") -> str:
    return DraftSectionsLLMOutput(
        title="Plant Disease Deep Learning Review",
        abstract="Summary referencing [P1].",
        introduction=intro,
        literature_review="Paper [P1] achieved 96.4% accuracy on PlantVillage.",
        research_gaps="Gap G1 focuses on field generalization [P1].",
        hypotheses="Hypothesis H1 tests augmentation [P1].",
        proposed_methodology="Compare ResNet50 and ViT-Small on PlantDoc.",
        limitations="Limited open-access evidence.",
    ).model_dump_json()


@pytest.mark.asyncio
async def test_full_graph_caps_revisions_at_two_and_flags_unsupported_claims(tmp_path):
    db_file = tmp_path / "cap.db"
    ckpt_file = tmp_path / "cap_ckpt.db"
    init_db(db_file)
    store = VectorStore(persist_dir=tmp_path / "chroma_cap", collection_name="cap_test")

    always_unsupported = CriticLLMOutput(
        claims=[
            ClaimCheckItem(
                claim_text="CNNs achieve 99.9% field accuracy.",
                verdict="unsupported",
                reason="No paper in KB reports 99.9% field accuracy.",
                cited_paper_ids=["P1"],
                route_to="writer",
            )
        ]
    ).model_dump_json()

    llm = ScriptedLLM(
        [
            json.dumps({"queries": ["plant leaf disease cnn"]}),
            _base_analysis_json(),
            _base_methodology_json(),
            _draft_json(),        # Draft 0
            always_unsupported,   # Critic 0 -> loop 1
            _draft_json(),        # Draft 1
            always_unsupported,   # Critic 1 -> loop 2
            _draft_json(),        # Draft 2
            always_unsupported,   # Critic 2 -> CAP HIT -> finalize + flag!
        ]
    )

    async def fake_source(query, max_results=10, **_kw):
        return [
            PaperRecord(
                title="ResNet50 Tomato Study",
                year=2024,
                doi="10.1000/cap.1",
                url="https://doi.org/10.1000/cap.1",
                abstract="ResNet50 reached 96.4% on PlantVillage.",
                source="openalex",
            )
        ]

    config = {"configurable": {"thread_id": "proj-cap"}}
    initial = ResearchState(project_id="proj-cap", topic="plant leaf disease")

    async with open_checkpointer(ckpt_file) as saver:
        graph = build_research_graph(
            saver,
            llm=llm,
            vector_store=store,
            db_path=db_file,
            encoder=_tiny_encoder,
            source_runners={"openalex": fake_source},
            download_oa_pdfs=False,
        )
        await graph.ainvoke({"data": initial.model_dump()}, config)
        resumed = await graph.ainvoke(Command(resume={"selected_gap_ids": ["G1"]}), config)

    final_state = ResearchState.model_validate(resumed["data"])
    assert final_state.status == "completed"
    assert final_state.revision_count == 2
    assert final_state.draft is not None
    assert "UNSUPPORTED" in final_state.draft.flagged_notes_md
    assert "99.9% field accuracy" in final_state.draft.full_markdown
    assert "## References" in final_state.draft.full_markdown
    assert "not reported" in final_state.draft.comparison_table_md or "96.4%" in final_state.draft.comparison_table_md


@pytest.mark.asyncio
async def test_full_graph_literature_refresh_loop_adds_evidence(tmp_path):
    db_file = tmp_path / "litloop.db"
    ckpt_file = tmp_path / "litloop_ckpt.db"
    init_db(db_file)
    store = VectorStore(persist_dir=tmp_path / "chroma_lit", collection_name="lit_test")

    call_count = {"n": 0}

    async def expanding_source(query, max_results=10, **_kw):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return [
                PaperRecord(
                    title="Initial Tomato CNN",
                    year=2024,
                    doi="10.1000/init.1",
                    url="https://doi.org/10.1000/init.1",
                    abstract="ResNet50 reached 96.4% on PlantVillage.",
                    source="openalex",
                )
            ]
        return [
            PaperRecord(
                title="Mobile Field Leaf Disease Benchmark",
                year=2025,
                doi="10.1000/field.2",
                url="https://doi.org/10.1000/field.2",
                abstract="Lightweight MobileNetV3 evaluated on smartphone field leaf images.",
                source="openalex",
            )
        ]

    critic_needs_lit = CriticLLMOutput(
        claims=[
            ClaimCheckItem(
                claim_text="Mobile deployment benchmarks confirm low latency.",
                verdict="unsupported",
                reason="Missing mobile benchmark papers in KB.",
                route_to="literature",
            )
        ],
        missing_evidence_queries=["mobile field leaf disease benchmark"],
    ).model_dump_json()

    critic_passes = CriticLLMOutput(
        claims=[
            ClaimCheckItem(
                claim_text="Paper [P1] achieved 96.4% on PlantVillage.",
                verdict="supported",
                reason="Confirmed in P1_p0_c0.",
                cited_paper_ids=["P1"],
                supporting_chunk_ids=["P1_p0_c0"],
                route_to="none",
            )
        ]
    ).model_dump_json()

    llm = ScriptedLLM(
        [
            json.dumps({"queries": ["tomato leaf disease cnn"]}),
            _base_analysis_json(),
            _base_methodology_json(),
            _draft_json(),
            critic_needs_lit,
            _draft_json(intro="Based on [P1] and mobile benchmarks [P2], CNNs generalize."),
            critic_passes,
        ]
    )

    config = {"configurable": {"thread_id": "proj-litloop"}}
    initial = ResearchState(project_id="proj-litloop", topic="plant leaf disease")

    async with open_checkpointer(ckpt_file) as saver:
        graph = build_research_graph(
            saver,
            llm=llm,
            vector_store=store,
            db_path=db_file,
            encoder=_tiny_encoder,
            source_runners={"openalex": expanding_source},
            download_oa_pdfs=False,
        )
        await graph.ainvoke({"data": initial.model_dump()}, config)
        resumed = await graph.ainvoke(Command(resume={"selected_gap_ids": ["G1"]}), config)

    final_state = ResearchState.model_validate(resumed["data"])
    assert final_state.status == "completed"
    assert final_state.revision_count == 1
    assert len(final_state.papers) == 2
    assert {p.paper_id for p in final_state.papers} == {"P1", "P2"}
    assert final_state.draft is not None
    assert final_state.draft.flagged_notes_md == ""
    assert "**[P2]**" in final_state.draft.references_md
