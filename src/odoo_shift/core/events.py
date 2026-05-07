"""Event system for decoupled progress reporting between engine and UI."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Callable

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """Types of events emitted during migration."""

    # Snapshot events
    SNAPSHOT_STARTED = "snapshot_started"
    SNAPSHOT_PROGRESS = "snapshot_progress"
    SNAPSHOT_COMPLETED = "snapshot_completed"

    # Analysis events
    ANALYSIS_STARTED = "analysis_started"
    ANALYSIS_PROGRESS = "analysis_progress"
    ANALYSIS_COMPLETED = "analysis_completed"

    # Planning events
    PLANNING_STARTED = "planning_started"
    PLANNING_COMPLETED = "planning_completed"

    # Execution events
    EXECUTION_STARTED = "execution_started"
    OPERATION_STARTED = "operation_started"
    OPERATION_COMPLETED = "operation_completed"
    OPERATION_FAILED = "operation_failed"
    OPERATION_SKIPPED = "operation_skipped"
    EXECUTION_PROGRESS = "execution_progress"
    EXECUTION_COMPLETED = "execution_completed"
    EXECUTION_FAILED = "execution_failed"
    EXECUTION_ROLLED_BACK = "execution_rolled_back"

    # Validation events
    VALIDATION_STARTED = "validation_started"
    CHECK_COMPLETED = "check_completed"
    VALIDATION_COMPLETED = "validation_completed"


@dataclass
class Event:
    """An event emitted during processing."""

    type: EventType
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    data: dict[str, Any] = field(default_factory=dict)
    message: str = ""


EventHandler = Callable[[Event], None]


class EventBus:
    """Simple synchronous event bus for progress reporting."""

    def __init__(self) -> None:
        self._handlers: dict[EventType, list[EventHandler]] = defaultdict(list)
        self._global_handlers: list[EventHandler] = []

    def on(self, event_type: EventType, handler: EventHandler) -> None:
        """Register a handler for a specific event type."""
        self._handlers[event_type].append(handler)

    def on_all(self, handler: EventHandler) -> None:
        """Register a handler for all event types."""
        self._global_handlers.append(handler)

    def emit(self, event: Event) -> None:
        """Emit an event to all registered handlers."""
        for handler in self._global_handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("Error in global event handler")

        for handler in self._handlers.get(event.type, []):
            try:
                handler(event)
            except Exception:
                logger.exception("Error in event handler for %s", event.type)

    def clear(self) -> None:
        """Remove all handlers."""
        self._handlers.clear()
        self._global_handlers.clear()
