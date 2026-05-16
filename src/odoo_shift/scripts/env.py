"""Migration environment providing helpers for scripts."""

from __future__ import annotations

import logging
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    import psycopg
    from odoo_shift.core.enums import OdooVersion
    from odoo_shift.execution.rpc_bridge import OdooRpcBridge

logger = logging.getLogger(__name__)


class MigrationEnv:
    """Environment provided to each migration script.

    Combines direct SQL access with Odoo-aware helpers and optional RPC.
    Inspired by OpenUpgrade's helpers but usable without a running Odoo instance.
    """

    def __init__(
        self,
        conn: "psycopg.Connection",
        source_version: "OdooVersion",
        target_version: "OdooVersion",
        rpc_client: "OdooRpcBridge | None" = None,
    ) -> None:
        self.cr = conn
        self.source = source_version
        self.target = target_version
        self.rpc = rpc_client

    # ── SQL Helpers (direct PostgreSQL) ──────────────────────────

    def rename_column(self, table: str, old: str, new: str) -> None:
        """Rename a column if it exists."""
        if not self.column_exists(table, old):
            logger.debug("Column %s.%s does not exist, skipping rename", table, old)
            return
        self.cr.execute(
            f'ALTER TABLE "{table}" RENAME COLUMN "{old}" TO "{new}"'
        )
        logger.info("Renamed column %s.%s -> %s", table, old, new)

    def rename_table(self, old: str, new: str) -> None:
        """Rename a table if it exists."""
        if not self.table_exists(old):
            logger.debug("Table %s does not exist, skipping rename", old)
            return
        self.cr.execute(f'ALTER TABLE "{old}" RENAME TO "{new}"')
        logger.info("Renamed table %s -> %s", old, new)

    def add_column(self, table: str, column: str, col_type: str, default: Any = None) -> None:
        """Add a column if it doesn't already exist."""
        if self.column_exists(table, column):
            logger.debug("Column %s.%s already exists, skipping", table, column)
            return
        sql = f'ALTER TABLE "{table}" ADD COLUMN "{column}" {col_type}'
        if default is not None:
            sql += f" DEFAULT {default!r}"
        self.cr.execute(sql)
        logger.info("Added column %s.%s (%s)", table, column, col_type)

    def drop_column(self, table: str, column: str) -> None:
        """Drop a column if it exists."""
        if not self.column_exists(table, column):
            return
        self.cr.execute(
            f'ALTER TABLE "{table}" DROP COLUMN "{column}" CASCADE'
        )
        logger.info("Dropped column %s.%s", table, column)

    def column_exists(self, table: str, column: str) -> bool:
        """Check if a column exists."""
        result = self.cr.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = %s
                  AND column_name = %s
            )
            """,
            (table, column),
        )
        row = result.fetchone()
        return bool(row and row[0])

    def table_exists(self, table: str) -> bool:
        """Check if a table exists."""
        result = self.cr.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name = %s
            )
            """,
            (table,),
        )
        row = result.fetchone()
        return bool(row and row[0])

    # ── Odoo-aware helpers ──────────────────────────────────────

    def rename_xmlid(self, old_xmlid: str, new_xmlid: str) -> None:
        """Rename an XML ID (module.name)."""
        old_parts = old_xmlid.split(".", 1)
        new_parts = new_xmlid.split(".", 1)
        if len(old_parts) != 2 or len(new_parts) != 2:
            raise ValueError(f"Invalid xmlid format: {old_xmlid} or {new_xmlid}")

        self.cr.execute(
            """
            UPDATE ir_model_data
            SET module = %s, name = %s
            WHERE module = %s AND name = %s
            """,
            (new_parts[0], new_parts[1], old_parts[0], old_parts[1]),
        )
        logger.info("Renamed xmlid %s -> %s", old_xmlid, new_xmlid)

    def update_module_names(self, mapping: dict[str, str]) -> None:
        """Rename module references in ir_model_data and ir_module_module."""
        for old_name, new_name in mapping.items():
            self.cr.execute(
                "UPDATE ir_model_data SET module = %s WHERE module = %s",
                (new_name, old_name),
            )
            self.cr.execute(
                "UPDATE ir_module_module SET name = %s WHERE name = %s",
                (new_name, old_name),
            )
            logger.info("Module renamed: %s -> %s", old_name, new_name)

    def merge_models(self, source_model: str, target_model: str, field_mapping: dict[str, str]) -> None:
        """Merge data from one model's table into another with field mapping."""
        source_table = source_model.replace(".", "_")
        target_table = target_model.replace(".", "_")

        if not self.table_exists(source_table):
            logger.warning("Source table %s does not exist for merge", source_table)
            return

        src_cols = ", ".join(f'"{k}"' for k in field_mapping.keys())
        tgt_cols = ", ".join(f'"{v}"' for v in field_mapping.values())

        self.cr.execute(
            f'INSERT INTO "{target_table}" ({tgt_cols}) SELECT {src_cols} FROM "{source_table}"'
        )
        logger.info("Merged %s into %s", source_model, target_model)

    def map_values(self, table: str, column: str, mapping: dict[str, str]) -> None:
        """Map old values to new values in a column."""
        for old_val, new_val in mapping.items():
            self.cr.execute(
                f'UPDATE "{table}" SET "{column}" = %s WHERE "{column}" = %s',
                (new_val, old_val),
            )
        logger.info("Mapped values in %s.%s: %d mappings", table, column, len(mapping))

    def set_default(self, table: str, column: str, value: Any, where: str | None = None) -> None:
        """Set a default value on rows matching a condition."""
        sql = f'UPDATE "{table}" SET "{column}" = %s'
        if where:
            sql += f" WHERE {where}"
        self.cr.execute(sql, (value,))
        logger.info("Set default %s.%s = %r", table, column, value)

    # ── Recompute helpers (SQL-based) ───────────────────────────

    def recompute_stored_field(self, model: str, field: str, sql_expression: str) -> None:
        """Recompute a stored field using a SQL expression."""
        table = model.replace(".", "_")
        self.cr.execute(
            f'UPDATE "{table}" SET "{field}" = {sql_expression}'
        )
        logger.info("Recomputed %s.%s via SQL", model, field)

    def update_selection_values(self, model: str, field: str, mapping: dict[str, str]) -> None:
        """Update selection field values."""
        table = model.replace(".", "_")
        self.map_values(table, field, mapping)

    def migrate_translations(self, model: str, fields: list[str]) -> None:
        """Migrate translations from ir_translation to JSONB (v15->v16 pattern)."""
        table = model.replace(".", "_")
        for field in fields:
            # Check if ir_translation exists
            if not self.table_exists("ir_translation"):
                logger.debug("ir_translation not found, skipping translation migration")
                return
            self.cr.execute(f"""
                UPDATE "{table}" t
                SET "{field}" = (
                    SELECT jsonb_object_agg(tr.lang, tr.value)
                    FROM ir_translation tr
                    WHERE tr.name = %s
                      AND tr.res_id = t.id
                      AND tr.type = 'model'
                      AND tr.value != ''
                )
                WHERE EXISTS (
                    SELECT 1 FROM ir_translation tr2
                    WHERE tr2.name = %s
                      AND tr2.res_id = t.id
                      AND tr2.type = 'model'
                )
            """, (f"{model},{field}", f"{model},{field}"))
            logger.info("Migrated translations for %s.%s", model, field)

    # ── ORM via RPC (if Odoo is connected) ─────────────────────

    def odoo_recompute(self, model: str, fields: list[str]) -> None:
        """Recompute fields via RPC (requires connected Odoo instance)."""
        if not self.rpc:
            raise RuntimeError(
                "RPC not available. Use recompute_stored_field() for SQL-based recompute."
            )
        self.rpc.recompute_fields(model, fields)
        logger.info("Recomputed %s fields via RPC: %s", model, fields)

    def odoo_search_read(self, model: str, domain: list, fields: list[str]) -> list[dict]:
        """Proxy to env[model].search_read() via RPC."""
        if not self.rpc:
            raise RuntimeError("RPC not available")
        return self.rpc.search_read(model, domain, fields)

    def odoo_write(self, model: str, ids: list[int], vals: dict) -> bool:
        """Proxy to env[model].write() via RPC."""
        if not self.rpc:
            raise RuntimeError("RPC not available")
        return self.rpc.write(model, ids, vals)

    # ── Logging ────────────────────────────────────────────────

    def log(self, message: str, level: str = "info") -> None:
        """Log a message during migration."""
        getattr(logger, level, logger.info)(message)

    def warn(self, message: str) -> None:
        """Log a warning."""
        logger.warning(message)
