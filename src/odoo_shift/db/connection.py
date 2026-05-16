"""PostgreSQL connection management using psycopg 3."""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from typing import Any, Generator

import psycopg
from psycopg.rows import dict_row

from odoo_shift.core.exceptions import DatabaseError

logger = logging.getLogger(__name__)

_pool_lock = threading.Lock()
_pools: dict[str, Any] = {}  # DSN -> PooledConnectionManager (populated at runtime)


class DatabaseConnection:
    """Manages a PostgreSQL connection with psycopg 3."""

    def __init__(
        self,
        dsn: str,
        *,
        connect_timeout: int = 10,
        statement_timeout: int = 300_000,
        autocommit: bool = False,
    ) -> None:
        self.dsn = dsn
        self.connect_timeout = connect_timeout
        self.statement_timeout = statement_timeout
        self.autocommit = autocommit
        self._conn: psycopg.Connection | None = None

    def connect(self) -> psycopg.Connection:
        """Open a connection to PostgreSQL."""
        if self._conn is not None and not self._conn.closed:
            return self._conn
        try:
            self._conn = psycopg.connect(
                self.dsn,
                autocommit=self.autocommit,
                connect_timeout=self.connect_timeout,
                row_factory=dict_row,
            )
            if self.statement_timeout:
                self._conn.execute(
                    f"SET statement_timeout = {self.statement_timeout}"
                )
            logger.info("Connected to %s", self._redacted_dsn)
            return self._conn
        except psycopg.Error as exc:
            raise DatabaseError(f"Failed to connect: {exc}") from exc

    @property
    def conn(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            return self.connect()
        return self._conn

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()
            self._conn = None
            logger.info("Disconnected from %s", self._redacted_dsn)

    def execute(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        """Execute a query and return all rows as dicts."""
        try:
            cur = self.conn.execute(sql, params)
            if cur.description is None:
                return []
            return cur.fetchall()  # type: ignore[return-value]
        except psycopg.Error as exc:
            raise DatabaseError(f"Query failed: {exc}") from exc

    def execute_scalar(self, sql: str, params: Any = None) -> Any:
        """Execute a query and return the first column of the first row."""
        rows = self.execute(sql, params)
        if not rows:
            return None
        return next(iter(rows[0].values()))

    @contextmanager
    def transaction(
        self, *, isolation_level: str = "SERIALIZABLE"
    ) -> Generator[psycopg.Connection, None, None]:
        """Utilise le gestionnaire de transaction natif de psycopg 3."""
        conn = self.conn
        try:
            # On définit l'isolation level avant d'ouvrir le bloc transactionnel
            conn.execute(f"SET SESSION CHARACTERISTICS AS TRANSACTION ISOLATION LEVEL {isolation_level}")
            with conn.transaction():
                yield conn
        except Exception as exc:
            logger.error("Transaction rollback: %s", exc)
            raise


    @contextmanager
    def savepoint(self, name: str) -> Generator[psycopg.Connection, None, None]:
        """Context manager for a savepoint within a transaction.

        En cas de succès : RELEASE libère le savepoint.
        En cas d'erreur : ROLLBACK TO restaure l'état, pas de RELEASE
        (le savepoint sera nettoyé par le COMMIT/ROLLBACK de la transaction parente).
        """
        conn = self.conn
        conn.execute(f"SAVEPOINT {name}")
        try:
            yield conn
        except Exception:
            conn.execute(f"ROLLBACK TO SAVEPOINT {name}")
            raise
        else:
            conn.execute(f"RELEASE SAVEPOINT {name}")

    @property
    def _redacted_dsn(self) -> str:
        """Redact password from DSN for logging."""
        try:
            info = psycopg.conninfo.conninfo_to_dict(self.dsn)
            if "password" in info:
                info["password"] = "***"
            return " ".join(f"{k}={v}" for k, v in info.items() if v)
        except Exception:
            return "<dsn>"

    def __enter__(self) -> DatabaseConnection:
        self.connect()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class PooledConnectionManager:
    """Connection pool manager using psycopg_pool.

    Keyed singleton per DSN: calling ``get_pool(dsn)`` twice returns the
    same pool instance.  Designed for the web UI where multiple concurrent
    requests share a bounded set of connections.
    """

    def __init__(
        self,
        dsn: str,
        *,
        min_size: int = 2,
        max_size: int = 10,
        max_idle: float = 300.0,
        statement_timeout: int = 300_000,
    ) -> None:
        from psycopg_pool import ConnectionPool

        self.dsn = dsn
        self.statement_timeout = statement_timeout
        self._pool = ConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            max_idle=max_idle,
            kwargs={"autocommit": True, "row_factory": dict_row},
        )
        logger.info(
            "Connection pool created (min=%d, max=%d, max_idle=%.0fs)",
            min_size, max_size, max_idle,
        )

    @contextmanager
    def connection(self) -> Generator[psycopg.Connection, None, None]:
        """Checkout a connection from the pool (context manager)."""
        with self._pool.connection() as conn:
            if self.statement_timeout:
                conn.execute(f"SET statement_timeout = {self.statement_timeout}")
            yield conn

    def execute(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        """Execute a query using a pooled connection and return rows as dicts."""
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            if cur.description is None:
                return []
            return cur.fetchall()  # type: ignore[return-value]

    def close(self) -> None:
        """Shut down the pool and release all connections."""
        self._pool.close()
        logger.info("Connection pool closed")

    @staticmethod
    def get_pool(
        dsn: str,
        *,
        min_size: int = 2,
        max_size: int = 10,
        max_idle: float = 300.0,
    ) -> PooledConnectionManager:
        """Get or create a singleton pool for the given DSN."""
        with _pool_lock:
            if dsn not in _pools:
                _pools[dsn] = PooledConnectionManager(
                    dsn, min_size=min_size, max_size=max_size, max_idle=max_idle,
                )
            return _pools[dsn]

    @staticmethod
    def close_all_pools() -> None:
        """Shut down every pool (call on application shutdown)."""
        with _pool_lock:
            for pool in _pools.values():
                pool.close()
            _pools.clear()
