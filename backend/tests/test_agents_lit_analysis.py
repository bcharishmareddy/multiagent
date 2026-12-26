"""Phase 4 tests: Gemini JSON retry, Analysis ID validation, LangGraph checkpoint/resume."""

from __future__ import annotations

import json

import pytest
from langgraph.types import Command

from app.agents.analysis import AnalysisLLMOutput, MetricEntry, PaperFindingLLM
from app.agents.literature import SearchQueriesOutput
from app.db import init_db
from app.graph.workflow import build_phase4_graph, open_checkpointer
from app.models.state import Hypothesis, PaperRecord, ResearchGap, ResearchState
from app.rag.vector_store import VectorStore
from app.tools.llm_client import GeminiClient


class FakeRetryLLM(GeminiClient):
    """Returns two invalid JSON outputs before returning valid JSON on attempt 3."""

    def __init__(self, responses: list[str]):
        super().__init__(api_key="fake-key", model="fake-model")
        self.responses = list(responses)
        self.calls = 0

    def _call_raw(self, prompt: str, **kwargs) -> str:
        text = self.responses[self.calls]
        self.calls += 1
        return text


def _simple_encoder(texts: list[str]) -> list[list[float]]:
    """Fast deterministic 3D unit-ish encoder for unit tests (no PyTorch needed)."""
    out = []
    for t in texts:
        tl = t.lower()
        out.append([
            1.0 if "tomato" in tl or "leaf" in tl else 0.1,
            1.0 if "cnn" in tl or "transformer" in tl else 0.1,
            float(max(1, len(tl) % 10)) / 10.0,
        ])
    return out


def test_llm_client_retries_invalid_json_up_to_two_times():
    llm = FakeRetryLLM(
        [
            "not valid json at all",
            json.dumps({"wrong_field": ["bad"]}),
            json.dumps({"queries": ["plant leaf disease cnn", "vision transformer crop"]}),
        ]
    )
    result = llm.generate_structured("generate queries", SearchQueriesOutput, max_json_retries=2)
    assert llm.calls == 3
    assert result.queries == ["plant leaf disease cnn", "vision transformer crop"]

    always_bad = FakeRetryLLM(["bad1", "bad2", "bad3"])
    with pytest.raises(ValueError, match="failed SearchQueriesOutput validation after 3 attempts"):
        always_bad.generate_structured("generate queries", SearchQueriesOutput, max_json_retries=2)
    assert always_bad.calls == 3


@pytest.mark.asyncio
async def test_phase4_langgraph_pauses_at_checkpoint_and_resumes_after_restart(tmp_path):
    db_file = tmp_path / "app.db"
    ckpt_file = tmp_path / "checkpoints.db"
    chroma_dir = tmp_path / "chroma"
    init_db(db_file)
    store = VectorStore(persist_dir=chroma_dir, collection_name="p4_test")

    analysis_payload = AnalysisLLMOutput(
        extracted_findings=[
            PaperFindingLLM(
                paper_id="P1",
                problem="Tomato leaf disease classification",
                method="ResNet50 CNN",
                dataset="PlantVillage",
                metrics=[MetricEntry(name="accuracy", value="96.4%")],
                results="Strong lab accuracy.",
                limitations="Limited field lighting tests.",
                supporting_chunk_ids=["P1_p0_c0", "FAKE_CHUNK_999"],
            ),
            # Hallucinated paper_id must be stripped automatically.
            PaperFindingLLM(
                paper_id="P99",
                problem="Invented",
                method="Invented",
                dataset="Invented",
                results="Invented",
                limitations="Invented",
            ),
        ],
        gaps=[
            ResearchGap(
                gap_id="G1",
                title="Lab-to-field generalization gap",
                description="Most models only evaluate on clean PlantVillage images.",
                supporting_paper_ids=["P1", "P99"],
                supporting_chunk_ids=["P1_p0_c0", "BAD_CHUNK"],
            ),
            ResearchGap(
                gap_id="G2",
                title="Edge inference latency gap",
                description="Few benchmarks measure mobile deployment latency.",
                supporting_paper_ids=["P1"],
                supporting_chunk_ids=["P1_p0_c0"],
            ),
        ],
        hypotheses=[
            Hypothesis(
                hypothesis_id="H1",
                gap_id="G1",
                statement="Domain adaptation improves field accuracy.",
                testable_prediction="F1 improves >= 8% on field images.",
                supporting_paper_ids=["P1"],
                supporting_chunk_ids=["P1_p0_c0"],
            )
        ],
    )

    fake_llm = FakeRetryLLM(
        [
            json.dumps({"queries": ["tomato leaf disease cnn"]}),
            analysis_payload.model_dump_json(),
        ]
    )

    async def fake_source(query, max_results=10, **_kw):
        return [
            PaperRecord(
                title="ResNet50 for Tomato Leaf Disease Detection",
                authors=["Jane Doe"],
                year=2024,
                venue="Plant AI",
                doi="10.1000/tomato.2024",
                url="https://doi.org/10.1000/tomato.2024",
                abstract="We train ResNet50 CNN on PlantVillage achieving 96.4% accuracy, lacking field tests.",
                source="openalex",
                is_open_access=False,
            )
        ]

    config = {"configurable": {"thread_id": "proj-p4-test"}}
    initial = ResearchState(project_id="proj-p4-test", topic="deep learning plant leaf disease")

    # 1. Run until human checkpoint interrupt.
    async with open_checkpointer(ckpt_file) as saver1:
        graph1 = build_phase4_graph(
            saver1,
            llm=fake_llm,
            vector_store=store,
            db_path=db_file,
            encoder=_simple_encoder,
            source_runners={"openalex": fake_source},
            download_oa_pdfs=False,
        )
        await graph1.ainvoke({"data": initial.model_dump()}, config)
        snap = await graph1.aget_state(config)
        assert snap.next == ("human_checkpoint",)
        assert len(snap.tasks) == 1
        assert len(snap.tasks[0].interrupts) == 1

        paused_state = ResearchState.model_validate(snap.values["data"])
        assert len(paused_state.papers) == 1
        assert len(paused_state.extracted_findings) == 1  # P99 stripped
        assert paused_state.extracted_findings[0].supporting_chunk_ids == ["P1_p0_c0"]  # FAKE_CHUNK stripped
        assert paused_state.gaps[0].supporting_paper_ids == ["P1"]  # P99 stripped

    # 2. Simulate server restart with a brand-new connection & graph instance.
    async with open_checkpointer(ckpt_file) as saver2:
        graph2 = build_phase4_graph(
            saver2,
            llm=fake_llm,
            vector_store=store,
            db_path=db_file,
            encoder=_simple_encoder,
            source_runners={"openalex": fake_source},
            download_oa_pdfs=False,
        )
        edited_gap = ResearchGap(
            gap_id="G1",
            title="Edited: Cross-climate field generalization gap",
            description="User refined this gap to focus on multi-climate leaf images.",
            supporting_paper_ids=["P1"],
            supporting_chunk_ids=["P1_p0_c0"],
            selected=True,
        ).model_dump()
        resumed = await graph2.ainvoke(
            Command(resume={"gaps": [edited_gap], "selected_gap_ids": ["G1"]}),
            config,
        )
        final_state = ResearchState.model_validate(resumed["data"])
        assert final_state.node_statuses["human_checkpoint"] == "done"
        assert final_state.selected_gap_ids == ["G1"]
        assert final_state.gaps[0].title.startswith("Edited:")
