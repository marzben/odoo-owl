"""PostgreSQL transaction and savepoint management for safe migration execution."""

from __future__ import annotations

import logging

import psycopg

from odoo_shift.core.exceptions import DatabaseError, RollbackError

logger = logging.getLogger(__name__)


class TransactionManager:
    """Manages a PostgreSQL transaction with savepoint support.

    Provides:
    - Global SERIALIZABLE transaction
    - Named savepoints per operation
    - Rollback to savepoint on failure
    - Full rollback for dry-run mode
    """

    def __init__(self, conn: psycopg.Connection, isolation_level: str = "SERIALIZABLE") -> None:
        self.conn = conn
        self.isolation_level = isolation_level
        self._in_transaction = False
        self._savepoint_counter = 0

    def begin(self) -> None:
        """Begin a new transaction with the configured isolation level."""
        if self._in_transaction:
            return
        try:
            self.conn.execute(f"BEGIN ISOLATION LEVEL {self.isolation_level}")
            self._in_transaction = True
            logger.info("Transaction started (isolation: %s)", self.isolation_level)
        except psycopg.Error as exc:
            raise DatabaseError(f"Failed to begin transaction: {exc}") from exc

    def commit(self) -> None:
        """Commit the current transaction."""
        if not self._in_transaction:
            return
        try:
            self.conn.execute("COMMIT")
            self._in_transaction = False
            logger.info("Transaction committed")
        except psycopg.Error as exc:
            raise DatabaseError(f"Failed to commit: {exc}") from exc

    def rollback(self) -> None:
        """Rollback the entire transaction."""
        if not self._in_transaction:
            return
        try:
            self.conn.execute("ROLLBACK")
            self._in_transaction = False
            logger.info("Transaction rolled back")
        except psycopg.Error as exc:
            raise RollbackError(f"Failed to rollback: {exc}") from exc

    def savepoint(self, name: str | None = None) -> str:
        """Create a savepoint. Returns the savepoint name."""
        if not self._in_transaction:
            self.begin()
        if name is None:
            self._savepoint_counter += 1
            name = f"sp_{self._savepoint_counter:04d}"
        try:
            self.conn.execute(f"SAVEPOINT {name}")
            logger.debug("Savepoint created: %s", name)
            return name
        except psycopg.Error as exc:
            raise DatabaseError(f"Failed to create savepoint {name}: {exc}") from exc

    def rollback_to_savepoint(self, name: str) -> None:
        """Rollback to a named savepoint."""
        try:
            self.conn.execute(f"ROLLBACK TO SAVEPOINT {name}")
            logger.info("Rolled back to savepoint: %s", name)
        except psycopg.Error as exc:
            raise RollbackError(
                f"Failed to rollback to savepoint {name}: {exc}"
            ) from exc

    def release_savepoint(self, name: str) -> None:
        """Release a savepoint after successful operation."""
        try:
            self.conn.execute(f"RELEASE SAVEPOINT {name}")
            logger.debug("Savepoint released: %s", name)
        except psycopg.Error as exc:
            # Non-critical, just log
            logger.warning("Failed to release savepoint %s: %s", name, exc)

    @property
    def is_active(self) -> bool:
        return self._in_transaction
