"""Background task manager for pipeline operations."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from odoo_shift.web.bridge import AsyncBridge

logger = logging.getLogger(__name__)


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class TaskInfo:
    id: str
    operation: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: datetime | None = None
    completed_at: datetime | None = None
    result_id: str | None = None
    error: str | None = None
    bridge: AsyncBridge | None = None
    _task: asyncio.Task | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "operation": self.operation,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "result_id": self.result_id,
            "error": self.error,
        }


class TaskManager:
    """Manages background pipeline tasks."""

    def __init__(self) -> None:
        self._tasks: dict[str, TaskInfo] = {}
        self._counter = 0

    def create_task(self, operation: str) -> TaskInfo:
        self._counter += 1
        task_id = f"task_{self._counter:04d}"
        info = TaskInfo(id=task_id, operation=operation, bridge=AsyncBridge())
        self._tasks[task_id] = info
        return info

    def get_task(self, task_id: str) -> TaskInfo | None:
        return self._tasks.get(task_id)

    def list_tasks(self) -> list[dict[str, Any]]:
        return [t.to_dict() for t in self._tasks.values()]

    @property
    def migration_running(self) -> bool:
        return any(
            t.operation == "migrate" and t.status == TaskStatus.RUNNING
            for t in self._tasks.values()
        )

    async def run_in_background(self, task_info: TaskInfo, sync_fn, *args) -> None:
        """Run a synchronous function in a background thread, tracked by task_info."""

        async def _wrapper():
            task_info.status = TaskStatus.RUNNING
            task_info.started_at = datetime.now(timezone.utc)
            try:
                result = await asyncio.to_thread(sync_fn, *args)
                task_info.status = TaskStatus.COMPLETED
                task_info.result_id = result if isinstance(result, str) else None
            except Exception as exc:
                task_info.status = TaskStatus.FAILED
                task_info.error = str(exc)
                logger.exception("Task %s failed", task_info.id)
            finally:
                task_info.completed_at = datetime.now(timezone.utc)
                if task_info.bridge:
                    await task_info.bridge.finish()

        task_info._task = asyncio.create_task(_wrapper())
