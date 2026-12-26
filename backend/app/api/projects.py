"""
Project lifecycle, PDF upload, background run launcher, and human-checkpoint resume routes.
"""

from __future__ import annotations

import asyncio
import shutil
import uuid
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from langgraph.types import Command

from app.api.events import broker
from app.config import get_settings
from app.db import (
    append_event,
    delete_project_row,
    get_project_row,
    list_events,
    list_projects,
    upsert_project_state,
    utc_now_iso,
)
from app.graph.workflow import build_research_graph, open_checkpointer
from app.models.api_schemas import CreateProjectRequest, ProjectSummary, SelectGapsRequest, StartRunRequest
from app.models.state import LogEntry, PaperRecord, ResearchState
from app.rag.vector_store import VectorStore
from app.tools.pdf_parser import UploadValidationError, save_validated_upload

router = APIRouter(prefix="/api/projects", tags=["projects"])

# Track active background asyncio tasks so we don't accidentally run the same project twice.
_active_tasks: dict[str, asyncio.Task[None]] = {}


def _make_event_callback(project_id: str):
    def _cb(agent: str, event_type: str, level: str, message: str, payload: dict[str, Any] | None):
        broker.publish(project_id, agent, event_type, level, message, payload)

    return _cb


def _initial_node_statuses() -> dict[str, str]:
    return {
        "literature": "waiting",
        "knowledge_base": "waiting",
        "analysis": "waiting",
        "human_checkpoint": "waiting",
        "methodology": "waiting",
        "writer": "waiting",
        "critic": "waiting",
    }


async def _execute_graph_task(project_id: str, initial_input: Any, *, fast_mode: bool = False) -> None:
    """Run or resume the LangGraph workflow in the background and handle errors cleanly."""
    config = {"configurable": {"thread_id": project_id}}
    cb = _make_event_callback(project_id)

    try:
        async with open_checkpointer() as saver:
            graph = build_research_graph(
                saver,
                download_oa_pdfs=not fast_mode,
                event_callback=cb,
            )
            await graph.ainvoke(initial_input, config)
    except Exception as exc:
        row = get_project_row(project_id)
        if row:
            st = ResearchState.model_validate(row["state"])
            st.status = "failed"
            st.error = str(exc)
            # Mark whichever node was running as failed.
            for k, v in list(st.node_statuses.items()):
                if v == "running":
                    st.node_statuses[k] = "failed"
            st.logs.append(
                LogEntry(
                    timestamp=utc_now_iso(),
                    agent="orchestrator",
                    level="error",
                    message=f"Run failed: {exc}",
                )
            )
            upsert_project_state(project_id, st.topic, st.status, st.model_dump())
            append_event(project_id, "orchestrator", "error", "error", f"Run failed: {exc}")
            cb("orchestrator", "error", "error", f"Run failed: {exc}", {"status": "failed"})
    finally:
        _active_tasks.pop(project_id, None)


@router.get("", response_model=list[ProjectSummary])
def get_projects() -> list[ProjectSummary]:
    return [ProjectSummary(**row) for row in list_projects()]


@router.post("", response_model=dict)
def create_project(req: CreateProjectRequest) -> dict:
    project_id = uuid.uuid4().hex[:12]
    state = ResearchState(
        project_id=project_id,
        topic=req.topic.strip(),
        status="created",
        node_statuses=_initial_node_statuses(),  # type: ignore[arg-type]
    )
    upsert_project_state(project_id, state.topic, state.status, state.model_dump())
    append_event(project_id, "orchestrator", "created", "info", f"Project created for: {state.topic}")
    return {"project_id": project_id, "state": state.model_dump()}


@router.get("/{project_id}")
def get_project(project_id: str) -> dict:
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {
        "project_id": row["project_id"],
        "topic": row["topic"],
        "status": row["status"],
        "state": row["state"],
        "events": list_events(project_id),
        "is_running_task": project_id in _active_tasks,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@router.delete("/{project_id}")
def delete_project(project_id: str) -> dict:
    task = _active_tasks.pop(project_id, None)
    if task and not task.done():
        task.cancel()

    deleted = delete_project_row(project_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found.")

    try:
        VectorStore().delete_project_chunks(project_id)
    except Exception:
        pass

    settings = get_settings()
    for folder in (settings.uploads_path / project_id, settings.papers_path / project_id):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)

    return {"deleted": True, "project_id": project_id}


@router.post("/{project_id}/upload")
async def upload_pdfs(project_id: str, files: list[UploadFile] = File(...)) -> dict:
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    state = ResearchState.model_validate(row["state"])
    uploaded_records: list[PaperRecord] = []

    for upload in files:
        content = await upload.read()
        try:
            saved_path = save_validated_upload(project_id, upload.filename or "", content)
        except UploadValidationError as exc:
            raise HTTPException(status_code=400, detail=f"{upload.filename}: {exc}") from exc

        next_id = f"U{len([p for p in state.papers if p.is_user_upload]) + 1}"
        title = (upload.filename or "Uploaded PDF").rsplit(".", 1)[0].replace("_", " ").strip()
        record = PaperRecord(
            paper_id=next_id,
            title=title or "Uploaded PDF",
            authors=["User Upload"],
            venue="User-Provided PDF",
            source="upload",
            is_open_access=True,
            is_user_upload=True,
            local_pdf_path=str(saved_path),
            abstract="User-uploaded PDF document.",
        )
        state.papers.append(record)
        uploaded_records.append(record)

    state.logs.append(
        LogEntry(
            timestamp=utc_now_iso(),
            agent="knowledge_base",
            message=f"Uploaded {len(uploaded_records)} starter PDF(s).",
        )
    )
    upsert_project_state(project_id, state.topic, state.status, state.model_dump())
    append_event(project_id, "knowledge_base", "upload", "info", state.logs[-1].message)
    return {"uploaded": [r.model_dump() for r in uploaded_records], "paper_count": len(state.papers)}


@router.post("/{project_id}/run")
async def start_or_resume_run(project_id: str, req: StartRunRequest | None = None) -> dict:
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    if project_id in _active_tasks and not _active_tasks[project_id].done():
        return {"status": "already_running", "project_id": project_id}

    state = ResearchState.model_validate(row["state"])
    if state.status == "awaiting_human":
        raise HTTPException(
            status_code=409,
            detail="Project is waiting for gap selection. Use /select-gaps to continue.",
        )

    fast_mode = bool(req.fast_mode) if req else False
    state.status = "running"
    state.error = None
    upsert_project_state(project_id, state.topic, state.status, state.model_dump())
    task = asyncio.create_task(
        _execute_graph_task(project_id, {"data": state.model_dump()}, fast_mode=fast_mode)
    )
    _active_tasks[project_id] = task
    return {"status": "started", "project_id": project_id, "fast_mode": fast_mode}


@router.post("/{project_id}/select-gaps")
async def select_gaps_and_resume(project_id: str, req: SelectGapsRequest) -> dict:
    row = get_project_row(project_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    if project_id in _active_tasks and not _active_tasks[project_id].done():
        raise HTTPException(status_code=409, detail="Project run is currently active.")

    resume_payload: dict[str, Any] = {"selected_gap_ids": req.selected_gap_ids}
    if req.gaps is not None:
        resume_payload["gaps"] = [g.model_dump() for g in req.gaps]

    state = ResearchState.model_validate(row["state"])
    state.status = "running"
    upsert_project_state(project_id, state.topic, state.status, state.model_dump())
    task = asyncio.create_task(_execute_graph_task(project_id, Command(resume=resume_payload)))
    _active_tasks[project_id] = task
    return {"status": "resumed", "project_id": project_id, "selected_gap_ids": req.selected_gap_ids}
