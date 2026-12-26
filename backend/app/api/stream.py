"""Server-Sent Events (SSE) endpoint streaming live agent progress to the browser."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from app.api.events import broker
from app.db import get_project_row, list_events

router = APIRouter(prefix="/api/projects", tags=["stream"])


@router.get("/{project_id}/events")
async def stream_project_events(project_id: str):
    """Replay historical events from SQLite, then stream live events via SSE."""
    if get_project_row(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    async def event_generator():
        queue = broker.subscribe(project_id)
        try:
            # 1. Catch up with any events already persisted before the client connected.
            past = list_events(project_id)
            for evt in past:
                yield {"event": "progress", "data": json.dumps(evt)}

            # 2. Stream live events with periodic keepalive pings.
            while True:
                try:
                    live_evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield {"event": "progress", "data": json.dumps(live_evt)}
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
        finally:
            broker.unsubscribe(project_id, queue)

    return EventSourceResponse(event_generator())
