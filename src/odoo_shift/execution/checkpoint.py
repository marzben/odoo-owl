"""Checkpoint system using SQLite for recovery across PostgreSQL rollbacks.

The checkpoint database is stored in a separate SQLite file so that checkpoint
state survives PostgreSQL transaction rollbacks. This allows resuming a
migration from the last successful operation.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from odoo_shift.core.enums import OperationStatus
from odoo_shift.core.exceptions import CheckpointError

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS checkpoints (
    execution_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    error TEXT,
    metadata TEXT,
    PRIMARY KEY (execution_id, operation_id)
);
CREATE TABLE IF NOT EXISTS executions (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    metadata TEXT
);
"""


class CheckpointManager:
    """Manages migration checkpoints in SQLite for crash recovery."""

    def __init__(self, db_path: str = ".owl_checkpoints.db") -> None:
        self.db_path = db_path
        self._conn: sqlite3.Connection | None = None

    def open(self) -> None:
        """Open the checkpoint database."""
        try:
            self._conn = sqlite3.connect(self.db_path)
            self._conn.executescript(_SCHEMA)
            self._conn.commit()
        except sqlite3.Error as exc:
            raise CheckpointError(f"Failed to open checkpoint DB: {exc}") from exc

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.open()
        return self._conn  # type: ignore[return-value]

    def record_execution_start(
        self, execution_id: str, plan_id: str, mode: str
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            "INSERT OR REPLACE INTO executions (id, plan_id, mode, status, started_at) "
            "VALUES (?, ?, ?, 'running', ?)",
            (execution_id, plan_id, mode, now),
        )
        self.conn.commit()

    def record_execution_end(
        self, execution_id: str, status: str, error: str | None = None
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            "UPDATE executions SET status = ?, completed_at = ? WHERE id = ?",
            (status, now, execution_id),
        )
        self.conn.commit()

    def record_operation(
        self,
        execution_id: str,
        operation_id: str,
        status: OperationStatus,
        error: str | None = None,
        metadata: dict | None = None, # Ajout de metadata
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(metadata) if metadata else None
        self.conn.execute(
            "INSERT OR REPLACE INTO checkpoints "
            "(execution_id, operation_id, status, completed_at, error, metadata) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (execution_id, operation_id, status.value, now, error, meta_json),
        )
        self.conn.commit()


    def get_completed_operations(self, execution_id: str) -> set[str]:
        """Get IDs of operations that completed successfully."""
        cursor = self.conn.execute(
            "SELECT operation_id FROM checkpoints "
            "WHERE execution_id = ? AND status = 'success'",
            (execution_id,),
        )
        return {row[0] for row in cursor.fetchall()}

    def get_last_execution(self, plan_id: str) -> dict | None:
        """Get the most recent execution for a plan."""
        cursor = self.conn.execute(
            "SELECT id, mode, status, started_at, completed_at "
            "FROM executions WHERE plan_id = ? ORDER BY started_at DESC LIMIT 1",
            (plan_id,),
        )
        row = cursor.fetchone()
        if row:
            return {
                "id": row[0],
                "mode": row[1],
                "status": row[2],
                "started_at": row[3],
                "completed_at": row[4],
            }
        return None

    def __enter__(self) -> CheckpointManager:
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
