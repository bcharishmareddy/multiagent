"""
Lightweight in-process SSE event broker paired with SQLite persistence.

When an agent emits a progress event, `workflow.py` saves it to SQLite AND
publishes it here so connected browsers receive updates immediately.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from app.db import utc_now_iso


class EventBroker:
    """Async pub/sub hub mapping `project_id` -> set of subscriber queues."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, project_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers[project_id].add(queue)
        return queue

    def unsubscribe(self, project_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(project_id)
        if not subs:
            return
        subs.discard(queue)
        if not subs:
            self._subscribers.pop(project_id, None)

    def publish(
        self,
        project_id: str,
        agent: str,
        event_type: str,
        level: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Broadcast an event non-blockingly to all active subscribers of a project."""
        event = {
            "project_id": project_id,
            "agent": agent,
            "event_type": event_type,
            "level": level,
            "message": message,
            "payload": payload or {},
            "created_at": utc_now_iso(),
        }
        for queue in list(self._subscribers.get(project_id, set())):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass


broker = EventBroker()
