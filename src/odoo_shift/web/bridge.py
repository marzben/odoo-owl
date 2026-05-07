"""Bridge between synchronous EventBus and asyncio.Queue for SSE streaming."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from odoo_shift.core.events import Event, EventBus

logger = logging.getLogger(__name__)


class AsyncBridge:
    """Bridges a synchronous EventBus to an asyncio.Queue.

    The EventBus handler (sync, called from a worker thread) uses
    ``queue.put_nowait()`` which is thread-safe for asyncio queues.
    The SSE endpoint reads from the queue with ``await queue.get()``.
    """

    def __init__(self) -> None:
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.bus = EventBus()
        self.bus.on_all(self._forward)

    def _forward(self, event: Event) -> None:
        """Forward an EventBus event into the asyncio queue (thread-safe)."""
        msg = {
            "type": event.type.value,
            "message": event.message or event.type.value,
            "data": {k: str(v) for k, v in event.data.items()} if event.data else {},
            "timestamp": event.timestamp.isoformat(),
        }
        try:
            self.queue.put_nowait(msg)
        except Exception:
            logger.warning("Failed to enqueue event: %s", event.type.value)

    async def finish(self) -> None:
        """Send a sentinel to signal end-of-stream."""
        self.queue.put_nowait({"type": "__done__", "message": "done"})
