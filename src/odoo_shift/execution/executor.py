"""Migration executor with transaction safety, savepoints, and checkpointing.

Execution modes:
- LIVE: Execute and commit
- DRY_RUN: Execute everything, then ROLLBACK
- EXPLAIN: Generate EXPLAIN output without executing
"""

from __future__ import annotations

import logging
import random
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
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
from .rpc_bridge import OdooRpcBridge
from .transaction import TransactionManager

# PostgreSQL error codes for transient failures that are safe to retry
_TRANSIENT_PG_CODES = frozenset({
    "40P01",  # deadlock_detected
    "40001",  # serialization_failure
    "55P03",  # lock_not_available
})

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
        max_retries: int = 5,
        retry_base_delay_ms: int = 100,
        rpc_bridge: OdooRpcBridge | None = None,
    ) -> None:
        self.db = db
        self.bus = event_bus or EventBus()
        self.progress = ProgressReporter(self.bus)
        self.checkpoint_path = checkpoint_path
        self.enable_checkpoints = enable_checkpoints
        self.max_retries = max_retries
        self.retry_base_delay_ms = retry_base_delay_ms
        self.rpc_bridge = rpc_bridge

    def execute(
        self,
        plan: MigrationPlan,
        mode: ExecutionMode = ExecutionMode.DRY_RUN,
        resume_execution_id: str | None = None,
        on_failure: str = "abort",  # "abort" | "skip" | "ask"
        parallel: bool = False,
        max_workers: int = 4,
    ) -> MigrationExecution:
        """Execute a migration plan.

        Args:
            plan: The migration plan to execute.
            mode: Execution mode (LIVE, DRY_RUN, EXPLAIN).
            resume_execution_id: If set, resume from this execution's checkpoints.
            on_failure: What to do on operation failure.
            parallel: If True and mode is LIVE, execute independent operations
                      concurrently using separate connections per thread.
            max_workers: Maximum number of parallel threads (default 4).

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

        # Parallel mode: only safe in LIVE mode with parallel_groups available
        use_parallel = (
            parallel
            and mode == ExecutionMode.LIVE
            and len(plan.parallel_groups) > 0
        )

        if use_parallel:
            return self._execute_parallel(
                execution, plan, op_map, skip_ops, checkpoint,
                on_failure, max_workers,
            )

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
                    execution.error = result.error
                    if on_failure == "abort":
                        logger.error(
                            "Operation %s failed, aborting migration.\n  SQL: %s\n  Error: %s",
                            op_id, (result.sql_executed or "")[:500], result.error,
                        )
                        break
                    elif on_failure == "skip":
                        logger.warning(
                            "Operation %s failed, skipping.\n  SQL: %s\n  Error: %s",
                            op_id, (result.sql_executed or "")[:500], result.error,
                        )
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
            # Close the DB connection to avoid connection leaks
            self.db.close()

        self.progress.report_complete(execution)
        return execution

    # ── Parallel execution ───────────────────────────────

    def _execute_parallel(
        self,
        execution: MigrationExecution,
        plan: MigrationPlan,
        op_map: dict[str, MigrationOperation],
        skip_ops: set[str],
        checkpoint: CheckpointManager | None,
        on_failure: str,
        max_workers: int,
    ) -> MigrationExecution:
        """Execute the plan using parallel groups.

        Each group of independent operations runs concurrently with separate
        connections and individual transactions.  Groups are processed
        sequentially (group N+1 starts only after group N finishes).

        VACUUM operations are collected and executed post-migration.
        This mode does NOT support global rollback — it uses a best-effort
        approach with checkpoint-based recovery.
        """
        post_commit_ops: list[MigrationOperation] = []
        abort = False

        try:
            for group_idx, group in enumerate(plan.parallel_groups):
                if abort:
                    break

                # Filter ops that are actually in this group
                group_ops: list[MigrationOperation] = []
                for op_id in group:
                    op = op_map.get(op_id)
                    if op is None:
                        continue
                    if op_id in skip_ops:
                        execution.operations_completed += 1
                        execution.results.append(OperationResult(
                            operation_id=op_id, status=OperationStatus.SKIPPED,
                        ))
                        continue
                    if op.type == OperationType.VACUUM:
                        post_commit_ops.append(op)
                        execution.results.append(OperationResult(
                            operation_id=op_id, status=OperationStatus.SKIPPED,
                            sql_executed=op.sql,
                        ))
                        execution.operations_skipped += 1
                        continue
                    group_ops.append(op)

                if not group_ops:
                    continue

                # Single-op group: run sequentially on the main connection
                if len(group_ops) == 1:
                    op = group_ops[0]
                    conn = self.db.connect()
                    txn = TransactionManager(conn)
                    txn.begin()
                    result = self._execute_operation(conn, txn, op, checkpoint, execution.id)
                    if result.status == OperationStatus.SUCCESS:
                        txn.commit()
                    else:
                        try:
                            txn.rollback()
                        except RollbackError:
                            pass
                    execution.results.append(result)
                    if result.status == OperationStatus.SUCCESS:
                        execution.operations_completed += 1
                    elif result.status == OperationStatus.FAILED:
                        execution.operations_failed += 1
                        execution.error = result.error
                        if on_failure == "abort":
                            abort = True
                    self.progress.report_progress(execution)
                    continue

                # Multi-op group: run concurrently with separate connections
                logger.info(
                    "Executing parallel group %d/%d (%d ops)",
                    group_idx + 1, len(plan.parallel_groups), len(group_ops),
                )

                def _run_op(operation: MigrationOperation) -> OperationResult:
                    thread_db = DatabaseConnection(self.db.dsn, autocommit=True)
                    thread_conn = thread_db.connect()
                    thread_txn = TransactionManager(thread_conn)
                    thread_txn.begin()
                    try:
                        res = self._execute_operation(
                            thread_conn, thread_txn, operation, checkpoint, execution.id,
                        )
                        if res.status == OperationStatus.SUCCESS:
                            thread_txn.commit()
                        else:
                            try:
                                thread_txn.rollback()
                            except RollbackError:
                                pass
                        return res
                    except Exception as exc:
                        try:
                            thread_txn.rollback()
                        except RollbackError:
                            pass
                        return OperationResult(
                            operation_id=operation.id,
                            status=OperationStatus.FAILED,
                            error=str(exc),
                            sql_executed=operation.sql,
                        )
                    finally:
                        thread_db.close()

                with ThreadPoolExecutor(max_workers=min(max_workers, len(group_ops))) as pool:
                    futures = {pool.submit(_run_op, op): op for op in group_ops}
                    for future in as_completed(futures):
                        result = future.result()
                        execution.results.append(result)
                        if result.status == OperationStatus.SUCCESS:
                            execution.operations_completed += 1
                        elif result.status == OperationStatus.FAILED:
                            execution.operations_failed += 1
                            execution.error = result.error
                            if on_failure == "abort":
                                abort = True
                        self.progress.report_progress(execution)

            # Post-commit VACUUMs
            if not abort:
                conn = self.db.connect()
                for vac_op in post_commit_ops:
                    try:
                        conn.execute(vac_op.sql)
                        logger.info("Post-commit VACUUM: %s", vac_op.description)
                    except Exception as exc:
                        logger.warning("VACUUM failed (non-critical): %s", exc)

            execution.status = ExecutionStatus.FAILED if abort else ExecutionStatus.COMPLETED

        except Exception as exc:
            logger.exception("Parallel migration execution failed")
            execution.status = ExecutionStatus.FAILED
            execution.error = str(exc)
        finally:
            execution.completed_at = datetime.now(timezone.utc)
            if checkpoint:
                checkpoint.record_execution_end(
                    execution.id, execution.status.value, execution.error,
                )
                checkpoint.close()
            self.db.close()

        self.progress.report_complete(execution)
        return execution

    @staticmethod
    def _is_transient_error(exc: Exception) -> bool:
        """Check if a psycopg exception is a transient PostgreSQL error safe to retry."""
        if isinstance(exc, psycopg.errors.Error):
            code = exc.sqlstate or ""
            return code in _TRANSIENT_PG_CODES
        return False

    def _execute_operation(
        self,
        conn: psycopg.Connection,
        txn: TransactionManager,
        op: MigrationOperation,
        checkpoint: CheckpointManager | None,
        execution_id: str,
    ) -> OperationResult:
        """Execute a single operation within a savepoint, with retry on transient errors."""
        self.progress.report_operation_start(op.id, op.description)
        sp_name = f"op_{op.id.replace('-', '_')}"
        start_time = time.monotonic()

        result = OperationResult(
            operation_id=op.id,
            status=OperationStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            sql_executed=op.sql,
        )

        # Handle hybrid operation types
        if op.type == OperationType.PYTHON_SCRIPT:
            return self._execute_script(conn, op, result, checkpoint, execution_id, start_time)
        elif op.type == OperationType.RPC_CALL:
            return self._execute_rpc(op, result, checkpoint, execution_id, start_time)
        elif op.type == OperationType.RECOMPUTE_FIELD:
            return self._execute_recompute(conn, op, result, checkpoint, execution_id, start_time)

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                txn.savepoint(sp_name)
                cur = conn.execute(op.sql)
                result.rows_affected = cur.rowcount if cur.rowcount >= 0 else None
                txn.release_savepoint(sp_name)

                result.status = OperationStatus.SUCCESS
                result.retries = attempt
                result.completed_at = datetime.now(timezone.utc)
                result.duration_ms = (time.monotonic() - start_time) * 1000

                if checkpoint:
                    checkpoint.record_operation(execution_id, op.id, OperationStatus.SUCCESS)

                self.progress.report_operation_complete(result)
                return result

            except Exception as exc:
                last_exc = exc
                try:
                    txn.rollback_to_savepoint(sp_name)
                except RollbackError:
                    logger.exception("Failed to rollback savepoint %s", sp_name)

                if attempt < self.max_retries and self._is_transient_error(exc):
                    delay_ms = self.retry_base_delay_ms * (2 ** attempt)
                    jitter_ms = random.uniform(-50, 50)
                    sleep_s = max(0, (delay_ms + jitter_ms) / 1000)
                    logger.warning(
                        "Transient error on %s (attempt %d/%d, code %s), retrying in %.0fms",
                        op.id, attempt + 1, self.max_retries,
                        getattr(exc, "sqlstate", "?"), delay_ms + jitter_ms,
                    )
                    time.sleep(sleep_s)
                    continue

                # Non-transient error or retries exhausted
                break

        # All attempts failed
        result.status = OperationStatus.FAILED
        result.retries = min(attempt, self.max_retries)
        result.error = str(last_exc)
        result.completed_at = datetime.now(timezone.utc)
        result.duration_ms = (time.monotonic() - start_time) * 1000

        if checkpoint:
            checkpoint.record_operation(
                execution_id, op.id, OperationStatus.FAILED, str(last_exc)
            )

        self.progress.report_operation_failed(result)
        return result

    def _execute_script(
        self,
        conn: psycopg.Connection,
        op: MigrationOperation,
        result: OperationResult,
        checkpoint: CheckpointManager | None,
        execution_id: str,
        start_time: float,
    ) -> OperationResult:
        """Execute a Python migration script."""
        from odoo_shift.scripts.env import MigrationEnv
        from odoo_shift.core.enums import OdooVersion

        try:
            script_cls = op.metadata.get("script_class")
            phase = op.metadata.get("phase", "migrate")

            if script_cls is None:
                raise RuntimeError("No script_class in operation metadata")

            source_version = op.metadata.get("source_version", OdooVersion.V15)
            target_version = op.metadata.get("target_version", OdooVersion.V16)

            env = MigrationEnv(conn, source_version, target_version, self.rpc_bridge)
            script = script_cls()
            getattr(script, phase)(env)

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
            if checkpoint:
                checkpoint.record_operation(execution_id, op.id, OperationStatus.FAILED, str(exc))
            self.progress.report_operation_failed(result)

        return result

    def _execute_rpc(
        self,
        op: MigrationOperation,
        result: OperationResult,
        checkpoint: CheckpointManager | None,
        execution_id: str,
        start_time: float,
    ) -> OperationResult:
        """Execute an operation via RPC to a running Odoo instance."""
        try:
            if not self.rpc_bridge or not self.rpc_bridge.is_connected:
                raise RuntimeError("RPC bridge not configured or not connected")

            model = op.metadata.get("model", "")
            method = op.metadata.get("method", "")
            args = op.metadata.get("args", [])
            kwargs = op.metadata.get("kwargs", {})

            self.rpc_bridge.execute(model, method, *args, **kwargs)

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
            if checkpoint:
                checkpoint.record_operation(execution_id, op.id, OperationStatus.FAILED, str(exc))
            self.progress.report_operation_failed(result)

        return result

    def _execute_recompute(
        self,
        conn: psycopg.Connection,
        op: MigrationOperation,
        result: OperationResult,
        checkpoint: CheckpointManager | None,
        execution_id: str,
        start_time: float,
    ) -> OperationResult:
        """Recompute a stored field via RPC (if available) or SQL fallback."""
        try:
            model = op.model or op.metadata.get("model", "")
            field = op.field or op.metadata.get("field", "")

            if self.rpc_bridge and self.rpc_bridge.is_connected:
                self.rpc_bridge.recompute_fields(model, [field])
            elif op.sql and op.sql.strip() and not op.sql.startswith("--"):
                conn.execute(op.sql)
            else:
                logger.warning(
                    "No RPC bridge and no SQL fallback for recompute %s.%s, skipping",
                    model, field,
                )
                result.status = OperationStatus.SKIPPED
                result.completed_at = datetime.now(timezone.utc)
                result.duration_ms = (time.monotonic() - start_time) * 1000
                self.progress.report_operation_complete(result)
                return result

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
            if checkpoint:
                checkpoint.record_operation(execution_id, op.id, OperationStatus.FAILED, str(exc))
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
