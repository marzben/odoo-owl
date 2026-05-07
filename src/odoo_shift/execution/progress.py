"""Progress reporting for migration execution."""

from __future__ import annotations

from odoo_shift.core.events import Event, EventBus, EventType
from odoo_shift.core.models import MigrationExecution, OperationResult


class ProgressReporter:
    """Reports execution progress through the event bus."""

    def __init__(self, event_bus: EventBus) -> None:
        self.bus = event_bus

    def report_start(self, execution: MigrationExecution) -> None:
        self.bus.emit(Event(
            type=EventType.EXECUTION_STARTED,
            message=f"Migration started (mode: {execution.mode.value})",
            data={
                "execution_id": execution.id,
                "mode": execution.mode.value,
                "total_operations": execution.operations_total,
            },
        ))

    def report_operation_start(self, operation_id: str, description: str) -> None:
        self.bus.emit(Event(
            type=EventType.OPERATION_STARTED,
            message=f"Running: {description}",
            data={"operation_id": operation_id},
        ))

    def report_operation_complete(self, result: OperationResult) -> None:
        self.bus.emit(Event(
            type=EventType.OPERATION_COMPLETED,
            message=f"Completed: {result.operation_id}",
            data={
                "operation_id": result.operation_id,
                "duration_ms": result.duration_ms,
                "rows_affected": result.rows_affected,
            },
        ))

    def report_operation_failed(self, result: OperationResult) -> None:
        self.bus.emit(Event(
            type=EventType.OPERATION_FAILED,
            message=f"Failed: {result.operation_id} - {result.error}",
            data={
                "operation_id": result.operation_id,
                "error": result.error,
            },
        ))

    def report_progress(self, execution: MigrationExecution) -> None:
        self.bus.emit(Event(
            type=EventType.EXECUTION_PROGRESS,
            message=f"Progress: {execution.progress_pct:.1f}%",
            data={
                "completed": execution.operations_completed,
                "total": execution.operations_total,
                "failed": execution.operations_failed,
                "progress_pct": execution.progress_pct,
            },
        ))

    def report_complete(self, execution: MigrationExecution) -> None:
        self.bus.emit(Event(
            type=EventType.EXECUTION_COMPLETED,
            message=f"Migration {execution.status.value}",
            data={
                "status": execution.status.value,
                "completed": execution.operations_completed,
                "failed": execution.operations_failed,
            },
        ))

    def report_rollback(self, execution: MigrationExecution) -> None:
        self.bus.emit(Event(
            type=EventType.EXECUTION_ROLLED_BACK,
            message="Migration rolled back",
            data={"execution_id": execution.id},
        ))
