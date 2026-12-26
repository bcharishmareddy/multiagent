"""
LangGraph Orchestrator with persistent SQLite checkpointing and human checkpoint.

Current flow (Phase 4):
    START -> literature -> knowledge_base -> analysis -> human_checkpoint -> END

Phase 5 will append:
    human_checkpoint -> methodology -> writer -> critic -> (loop <= 2) -> END

Uses `SqliteSaver` keyed by `thread_id = project_id` so runs survive server
restarts and resume seamlessly after the human picks/edits research gaps.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Callable, TypedDict

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents.analysis import run_analysis_agent
from app.agents.critic import run_critic_agent
from app.agents.knowledge_base import run_knowledge_base_agent
from app.agents.literature import run_literature_agent
from app.agents.methodology import run_methodology_agent
from app.agents.writer import apply_unsupported_flags, run_writer_agent
from app.config import get_settings
from app.db import append_event, upsert_project_state, utc_now_iso
from app.models.state import LogEntry, ResearchGap, ResearchState
from app.rag.vector_store import VectorStore
from app.tools.llm_client import GeminiClient

MAX_REVISION_LOOPS = 2


class GraphState(TypedDict):
    """LangGraph wrapper holding a JSON-serializable `ResearchState` dict."""

    data: dict[str, Any]


EventCallback = Callable[[str, str, str, str, dict[str, Any] | None], None]


def _default_checkpoint_path() -> Path:
    path = get_settings().db_path.parent / "checkpoints.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _persist_and_emit(
    state: ResearchState,
    agent: str,
    event_type: str,
    message: str,
    *,
    level: str = "info",
    db_path: Path | None = None,
    event_callback: EventCallback | None = None,
) -> None:
    """Save snapshot to SQLite `projects` + `events` tables and notify any SSE hook."""
    payload = state.model_dump()
    upsert_project_state(state.project_id, state.topic, state.status, payload, db_path=db_path)
    append_event(
        state.project_id,
        agent,
        event_type,
        level,
        message,
        {"status": state.status, "node_statuses": state.node_statuses},
        db_path=db_path,
    )
    if event_callback is not None:
        event_callback(agent, event_type, level, message, {"status": state.status})


def build_phase4_graph(
    checkpointer: AsyncSqliteSaver,
    *,
    llm: GeminiClient | None = None,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    papers_dir: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
    source_runners: dict[str, Callable] | None = None,
    download_oa_pdfs: bool = True,
    event_callback: EventCallback | None = None,
):
    """Build and compile the Phase 4 LangGraph pipeline with SQLite checkpointing."""

    async def literature_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.status = "running"
        st.node_statuses["literature"] = "running"
        _persist_and_emit(
            st, "literature", "node_started", "Searching scholarly APIs...",
            db_path=db_path, event_callback=event_callback,
        )
        st = await run_literature_agent(
            st,
            llm=llm,
            db_path=db_path,
            source_runners=source_runners,
        )
        _persist_and_emit(
            st, "literature", "node_done", st.logs[-1].message if st.logs else "Literature done.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    async def knowledge_base_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.node_statuses["knowledge_base"] = "running"
        _persist_and_emit(
            st, "knowledge_base", "node_started", "Chunking and embedding papers...",
            db_path=db_path, event_callback=event_callback,
        )
        st = await run_knowledge_base_agent(
            st,
            download_oa_pdfs=download_oa_pdfs,
            vector_store=vector_store,
            db_path=db_path,
            papers_dir=papers_dir,
            encoder=encoder,
        )
        _persist_and_emit(
            st, "knowledge_base", "node_done", st.logs[-1].message if st.logs else "KB ready.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def analysis_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.node_statuses["analysis"] = "running"
        _persist_and_emit(
            st, "analysis", "node_started", "Extracting findings, gaps, and hypotheses...",
            db_path=db_path, event_callback=event_callback,
        )
        st = run_analysis_agent(
            st,
            llm=llm,
            vector_store=vector_store,
            db_path=db_path,
            encoder=encoder,
        )
        _persist_and_emit(
            st, "analysis", "node_done", st.logs[-1].message if st.logs else "Analysis done.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def human_checkpoint_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.status = "awaiting_human"
        st.node_statuses["human_checkpoint"] = "paused"
        _persist_and_emit(
            st,
            "human_checkpoint",
            "paused_checkpoint",
            "Waiting for user to pick or edit research gaps before continuing.",
            db_path=db_path,
            event_callback=event_callback,
        )

        # Pause graph execution and surface proposed gaps to the UI/caller.
        human_payload = interrupt(
            {
                "project_id": st.project_id,
                "gaps": [g.model_dump() for g in st.gaps],
                "message": "Select or edit the research gaps to pursue.",
            }
        )

        # Apply user edits/selections once resumed via Command(resume=...).
        if isinstance(human_payload, dict):
            if "gaps" in human_payload and isinstance(human_payload["gaps"], list):
                st.gaps = [ResearchGap.model_validate(g) for g in human_payload["gaps"]]
            if "selected_gap_ids" in human_payload:
                selected_set = set(human_payload["selected_gap_ids"])
                st.selected_gap_ids = list(selected_set)
                for g in st.gaps:
                    g.selected = g.gap_id in selected_set
            else:
                st.selected_gap_ids = [g.gap_id for g in st.gaps if g.selected]

        st.status = "running"
        st.node_statuses["human_checkpoint"] = "done"
        st.logs.append(
            LogEntry(
                timestamp=utc_now_iso(),
                agent="human_checkpoint",
                message=f"User confirmed {len(st.selected_gap_ids)} research gap(s).",
            )
        )
        _persist_and_emit(
            st,
            "human_checkpoint",
            "node_done",
            st.logs[-1].message,
            db_path=db_path,
            event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    builder = StateGraph(GraphState)
    builder.add_node("literature", literature_node)
    builder.add_node("knowledge_base", knowledge_base_node)
    builder.add_node("analysis", analysis_node)
    builder.add_node("human_checkpoint", human_checkpoint_node)

    builder.add_edge(START, "literature")
    builder.add_edge("literature", "knowledge_base")
    builder.add_edge("knowledge_base", "analysis")
    builder.add_edge("analysis", "human_checkpoint")
    builder.add_edge("human_checkpoint", END)

    return builder.compile(checkpointer=checkpointer)


@asynccontextmanager
async def open_checkpointer(checkpoint_path: Path | None = None) -> AsyncIterator[AsyncSqliteSaver]:
    """Open a persistent AsyncSqliteSaver checkpointer backed by SQLite."""
    target = checkpoint_path or _default_checkpoint_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(target)) as saver:
        yield saver


def build_research_graph(
    checkpointer: AsyncSqliteSaver,
    *,
    llm: GeminiClient | None = None,
    vector_store: VectorStore | None = None,
    db_path: Path | None = None,
    papers_dir: Path | None = None,
    encoder: Callable[[list[str]], list[list[float]]] | None = None,
    source_runners: dict[str, Callable] | None = None,
    download_oa_pdfs: bool = True,
    max_revisions: int = MAX_REVISION_LOOPS,
    event_callback: EventCallback | None = None,
):
    """
    Build the full end-to-end LangGraph workflow:
        literature -> knowledge_base -> analysis -> human_checkpoint
        -> methodology -> writer -> critic -> (loop <= 2) -> finalize -> END
    """

    async def literature_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.status = "running"
        st.node_statuses["literature"] = "running"
        _persist_and_emit(
            st, "literature", "node_started", "Searching scholarly APIs...",
            db_path=db_path, event_callback=event_callback,
        )
        st = await run_literature_agent(
            st, llm=llm, db_path=db_path, source_runners=source_runners,
        )
        _persist_and_emit(
            st, "literature", "node_done", st.logs[-1].message if st.logs else "Literature done.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    async def knowledge_base_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.node_statuses["knowledge_base"] = "running"
        _persist_and_emit(
            st, "knowledge_base", "node_started", "Chunking and embedding papers...",
            db_path=db_path, event_callback=event_callback,
        )
        st = await run_knowledge_base_agent(
            st,
            download_oa_pdfs=download_oa_pdfs,
            vector_store=vector_store,
            db_path=db_path,
            papers_dir=papers_dir,
            encoder=encoder,
        )
        _persist_and_emit(
            st, "knowledge_base", "node_done", st.logs[-1].message if st.logs else "KB ready.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def analysis_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.node_statuses["analysis"] = "running"
        _persist_and_emit(
            st, "analysis", "node_started", "Extracting findings, gaps, and hypotheses...",
            db_path=db_path, event_callback=event_callback,
        )
        st = run_analysis_agent(
            st, llm=llm, vector_store=vector_store, db_path=db_path, encoder=encoder,
        )
        _persist_and_emit(
            st, "analysis", "node_done", st.logs[-1].message if st.logs else "Analysis done.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def human_checkpoint_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.status = "awaiting_human"
        st.node_statuses["human_checkpoint"] = "paused"
        _persist_and_emit(
            st,
            "human_checkpoint",
            "paused_checkpoint",
            "Waiting for user to pick or edit research gaps before continuing.",
            db_path=db_path,
            event_callback=event_callback,
        )

        human_payload = interrupt(
            {
                "project_id": st.project_id,
                "gaps": [g.model_dump() for g in st.gaps],
                "message": "Select or edit the research gaps to pursue.",
            }
        )

        if isinstance(human_payload, dict):
            if "gaps" in human_payload and isinstance(human_payload["gaps"], list):
                st.gaps = [ResearchGap.model_validate(g) for g in human_payload["gaps"]]
            if "selected_gap_ids" in human_payload:
                selected_set = set(human_payload["selected_gap_ids"])
                st.selected_gap_ids = list(selected_set)
                for g in st.gaps:
                    g.selected = g.gap_id in selected_set
            else:
                st.selected_gap_ids = [g.gap_id for g in st.gaps if g.selected]

        st.status = "running"
        st.node_statuses["human_checkpoint"] = "done"
        st.logs.append(
            LogEntry(
                timestamp=utc_now_iso(),
                agent="human_checkpoint",
                message=f"User confirmed {len(st.selected_gap_ids)} research gap(s).",
            )
        )
        _persist_and_emit(
            st, "human_checkpoint", "node_done", st.logs[-1].message,
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def methodology_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.node_statuses["methodology"] = "running"
        _persist_and_emit(
            st, "methodology", "node_started", "Designing methodology and building metric table...",
            db_path=db_path, event_callback=event_callback,
        )
        st = run_methodology_agent(st, llm=llm)
        _persist_and_emit(
            st, "methodology", "node_done", st.logs[-1].message if st.logs else "Methodology done.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def writer_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        is_revision = st.node_statuses.get("critic") == "done"
        st.node_statuses["writer"] = "running"
        _persist_and_emit(
            st,
            "writer",
            "node_started",
            f"{'Revising' if is_revision else 'Drafting'} scientific report...",
            db_path=db_path,
            event_callback=event_callback,
        )
        st = run_writer_agent(st, llm=llm, is_revision=is_revision)
        _persist_and_emit(
            st, "writer", "node_done", st.logs[-1].message if st.logs else "Draft ready.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def critic_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.node_statuses["critic"] = "running"
        _persist_and_emit(
            st, "critic", "node_started", "Fact-checking citations, DOIs, URLs, and claims...",
            db_path=db_path, event_callback=event_callback,
        )
        st = run_critic_agent(
            st, llm=llm, vector_store=vector_store, db_path=db_path, encoder=encoder,
        )
        _persist_and_emit(
            st,
            "critic",
            "node_done",
            st.logs[-1].message if st.logs else "Fact-check complete.",
            level=st.logs[-1].level if st.logs else "info",
            db_path=db_path,
            event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def prepare_writer_revision_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.revision_count += 1
        st.logs.append(
            LogEntry(
                timestamp=utc_now_iso(),
                agent="orchestrator",
                message=f"Routing Critic issues back to Writer (revision {st.revision_count}/{max_revisions}).",
            )
        )
        _persist_and_emit(
            st, "orchestrator", "revision_loop", st.logs[-1].message,
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    async def literature_refresh_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st.revision_count += 1
        queries = st.missing_evidence_queries or [st.topic]
        st.logs.append(
            LogEntry(
                timestamp=utc_now_iso(),
                agent="orchestrator",
                message=(
                    f"Routing missing evidence back to Literature Agent "
                    f"(revision {st.revision_count}/{max_revisions})."
                ),
            )
        )
        _persist_and_emit(
            st, "literature", "node_started", st.logs[-1].message,
            db_path=db_path, event_callback=event_callback,
        )
        st = await run_literature_agent(
            st,
            llm=llm,
            targeted_queries=queries,
            per_source_limit=4,
            max_papers=20,
            db_path=db_path,
            source_runners=source_runners,
        )
        st = await run_knowledge_base_agent(
            st,
            download_oa_pdfs=download_oa_pdfs,
            vector_store=vector_store,
            db_path=db_path,
            papers_dir=papers_dir,
            encoder=encoder,
        )
        _persist_and_emit(
            st, "literature", "node_done", st.logs[-1].message if st.logs else "Evidence refreshed.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def finalize_node(gs: GraphState) -> GraphState:
        st = ResearchState.model_validate(gs["data"])
        st = apply_unsupported_flags(st)
        st.status = "completed"
        _persist_and_emit(
            st, "orchestrator", "completed", "Research pipeline completed.",
            db_path=db_path, event_callback=event_callback,
        )
        return {"data": st.model_dump()}

    def route_after_critic(gs: GraphState) -> str:
        st = ResearchState.model_validate(gs["data"])
        unresolved = [i for i in st.critic_issues if i.verdict != "supported"]
        if not unresolved:
            return "finalize"
        if st.revision_count >= max_revisions:
            return "finalize"
        needs_lit = any(i.route_to == "literature" for i in unresolved) and bool(st.missing_evidence_queries)
        return "literature_refresh" if needs_lit else "prepare_writer_revision"

    builder = StateGraph(GraphState)
    builder.add_node("literature", literature_node)
    builder.add_node("knowledge_base", knowledge_base_node)
    builder.add_node("analysis", analysis_node)
    builder.add_node("human_checkpoint", human_checkpoint_node)
    builder.add_node("methodology", methodology_node)
    builder.add_node("writer", writer_node)
    builder.add_node("critic", critic_node)
    builder.add_node("prepare_writer_revision", prepare_writer_revision_node)
    builder.add_node("literature_refresh", literature_refresh_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "literature")
    builder.add_edge("literature", "knowledge_base")
    builder.add_edge("knowledge_base", "analysis")
    builder.add_edge("analysis", "human_checkpoint")
    builder.add_edge("human_checkpoint", "methodology")
    builder.add_edge("methodology", "writer")
    builder.add_edge("writer", "critic")
    builder.add_conditional_edges(
        "critic",
        route_after_critic,
        {
            "finalize": "finalize",
            "prepare_writer_revision": "prepare_writer_revision",
            "literature_refresh": "literature_refresh",
        },
    )
    builder.add_edge("prepare_writer_revision", "writer")
    builder.add_edge("literature_refresh", "writer")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer)
