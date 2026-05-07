"""Migration executor with transaction safety, savepoints, and checkpointing.

Execution modes:
- LIVE: Execute and commit
- DRY_RUN: Execute everything, then ROLLBACK
- EXPLAIN: Generate EXPLAIN output without executing
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone

import psycopg

from odoo_shift.core.enums import ExecutionMode, ExecutionStatus, OperationStatus, OperationType
from odoo_shift.core.events import EventBus
from odoo_shift.core.exceptions import ExecutionError, RollbackError
from odoo_shift.core.models import (
    MigrationExecution,
    MigrationOperation,
    MigrationPlan,
    OperationResult,
)
from odoo_shift.db.connection import DatabaseConnection

from .checkpoint import CheckpointManager
from .progress import ProgressReporter
from .transaction import TransactionManager

logger = logging.getLogger(__name__)


class MigrationExecutor:
    """Executes a migration plan against a database.

    Features:
    - SERIALIZABLE transaction isolation
    - Savepoint per operation for granular rollback
    - Checkpoint tracking in SQLite (survives PG rollback)
    - Dry-run mode (execute then rollback)
    - Resume from last checkpoint
    """

    def __init__(
        self,
        db: DatabaseConnection,
        event_bus: EventBus | None = None,
        checkpoint_path: str = ".owl_checkpoints.db",
        enable_checkpoints: bool = True,
    ) -> None:
        self.db = db
        self.bus = event_bus or EventBus()
        self.progress = ProgressReporter(self.bus)
        self.checkpoint_path = checkpoint_path
        self.enable_checkpoints = enable_checkpoints

    def execute(
        self,
        plan: MigrationPlan,
        mode: ExecutionMode = ExecutionMode.DRY_RUN,
        resume_execution_id: str | None = None,
        on_failure: str = "abort",  # "abort" | "skip" | "ask"
    ) -> MigrationExecution:
        """Execute a migration plan.

        Args:
            plan: The migration plan to execute.
            mode: Execution mode (LIVE, DRY_RUN, EXPLAIN).
            resume_execution_id: If set, resume from this execution's checkpoints.
            on_failure: What to do on operation failure.

        Returns:
            MigrationExecution record with results.
        """
        execution = MigrationExecution(
            id=resume_execution_id or str(uuid.uuid4())[:8],
            plan_id=plan.id,
            mode=mode,
            status=ExecutionStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            database_url=self.db.dsn,
            operations_total=len(plan.operations),
        )

        self.progress.report_start(execution)

        # Build operation lookup and determine execution order
        op_map: dict[str, MigrationOperation] = {op.id: op for op in plan.operations}
        order = plan.execution_order or [op.id for op in plan.operations]

        # Load checkpoints for resume
        skip_ops: set[str] = set()
        checkpoint: CheckpointManager | None = None
        if self.enable_checkpoints:
            checkpoint = CheckpointManager(self.checkpoint_path)
            checkpoint.open()
            checkpoint.record_execution_start(execution.id, plan.id, mode.value)
            if resume_execution_id:
                skip_ops = checkpoint.get_completed_operations(resume_execution_id)
                logger.info("Resuming: skipping %d already-completed operations", len(skip_ops))

        conn = self.db.connect()
        txn = TransactionManager(conn)

        # Separate VACUUM operations (cannot run inside a transaction)
        post_commit_ops: list[MigrationOperation] = []

        try:
            if mode == ExecutionMode.EXPLAIN:
                return self._execute_explain(execution, op_map, order)

            txn.begin()

            for op_id in order:
                op = op_map.get(op_id)
                if op is None:
                    continue
                if op_id in skip_ops:
                    execution.operations_completed += 1
                    execution.results.append(OperationResult(
                        operation_id=op_id,
                        status=OperationStatus.SKIPPED,
                    ))
                    continue

                # VACUUM must run outside transaction - defer to post-commit
                if op.type == OperationType.VACUUM:
                    post_commit_ops.append(op)
                    execution.results.append(OperationResult(
                        operation_id=op_id,
                        status=OperationStatus.SKIPPED,
                        sql_executed=op.sql,
                    ))
                    execution.operations_skipped += 1
                    continue

                result = self._execute_operation(conn, txn, op, checkpoint, execution.id)
                execution.results.append(result)

                if result.status == OperationStatus.SUCCESS:
                    execution.operations_completed += 1
                elif result.status == OperationStatus.FAILED:
                    execution.operations_failed += 1
                    if on_failure == "abort":
                        logger.error("Operation %s failed, aborting migration", op_id)
                        break
                    elif on_failure == "skip":
                        logger.warning("Operation %s failed, skipping", op_id)
                        execution.operations_skipped += 1
                elif result.status == OperationStatus.SKIPPED:
                    execution.operations_skipped += 1

                self.progress.report_progress(execution)

            # Determine final status
            if execution.operations_failed > 0 and on_failure == "abort":
                execution.status = ExecutionStatus.FAILED
                txn.rollback()
                self.progress.report_rollback(execution)
            elif mode == ExecutionMode.DRY_RUN:
                execution.status = ExecutionStatus.COMPLETED
                txn.rollback()
                logger.info("Dry-run complete, all changes rolled back")
            else:
                execution.status = ExecutionStatus.COMPLETED
                txn.commit()

                # Execute VACUUM operations after commit (outside transaction)
                for vac_op in post_commit_ops:
                    try:
                        conn.execute(vac_op.sql)
                        logger.info("Post-commit VACUUM: %s", vac_op.description)
                    except Exception as exc:
                        logger.warning("VACUUM failed (non-critical): %s", exc)

        except Exception as exc:
            logger.exception("Migration execution failed")
            execution.status = ExecutionStatus.FAILED
            execution.error = str(exc)
            try:
                txn.rollback()
            except RollbackError:
                logger.exception("Failed to rollback after error")
        finally:
            execution.completed_at = datetime.now(timezone.utc)
            if checkpoint:
                checkpoint.record_execution_end(
                    execution.id, execution.status.value, execution.error
                )
                checkpoint.close()

        self.progress.report_complete(execution)
        return execution

    def _execute_operation(
        self,
        conn: psycopg.Connection,
        txn: TransactionManager,
        op: MigrationOperation,
        checkpoint: CheckpointManager | None,
        execution_id: str,
    ) -> OperationResult:
        """Execute a single operation within a savepoint."""
        self.progress.report_operation_start(op.id, op.description)
        sp_name = f"op_{op.id.replace('-', '_')}"
        start_time = time.monotonic()

        result = OperationResult(
            operation_id=op.id,
            status=OperationStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            sql_executed=op.sql,
        )

        try:
            txn.savepoint(sp_name)
            cur = conn.execute(op.sql)
            result.rows_affected = cur.rowcount if cur.rowcount >= 0 else None
            txn.release_savepoint(sp_name)

            result.status = OperationStatus.SUCCESS
            result.completed_at = datetime.now(timezone.utc)
            result.duration_ms = (time.monotonic() - start_time) * 1000

            if checkpoint:
                checkpoint.record_operation(execution_id, op.id, OperationStatus.SUCCESS)

            self.progress.report_operation_complete(result)

        except Exception as exc:
            result.status = OperationStatus.FAILED
            result.error = str(exc)
            result.completed_at = datetime.now(timezone.utc)
            result.duration_ms = (time.monotonic() - start_time) * 1000

            try:
                txn.rollback_to_savepoint(sp_name)
            except RollbackError:
                logger.exception("Failed to rollback savepoint %s", sp_name)

            if checkpoint:
                checkpoint.record_operation(
                    execution_id, op.id, OperationStatus.FAILED, str(exc)
                )

            self.progress.report_operation_failed(result)

        return result

    def _execute_explain(
        self,
        execution: MigrationExecution,
        op_map: dict[str, MigrationOperation],
        order: list[str],
    ) -> MigrationExecution:
        """EXPLAIN mode: just log the SQL that would be executed."""
        for op_id in order:
            op = op_map.get(op_id)
            if op is None:
                continue
            execution.results.append(OperationResult(
                operation_id=op_id,
                status=OperationStatus.SKIPPED,
                sql_executed=op.sql,
            ))
            execution.operations_completed += 1
            logger.info("[EXPLAIN] %s: %s", op.id, op.sql[:200])

        execution.status = ExecutionStatus.COMPLETED
        execution.completed_at = datetime.now(timezone.utc)
        return execution
