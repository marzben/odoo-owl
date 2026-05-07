"""High-level database introspection utilities."""

from __future__ import annotations

from odoo_shift.core.models import (
    PgColumnInfo,
    PgConstraintInfo,
    PgIndexInfo,
)

from .connection import DatabaseConnection
from . import queries


class DatabaseIntrospector:
    """Provides structured access to PostgreSQL schema information."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def get_table_names(self) -> list[str]:
        rows = self.db.execute(queries.GET_TABLES)
        return [r["table_name"] for r in rows]

    def get_columns(self) -> dict[str, list[PgColumnInfo]]:
        """Return columns grouped by table name."""
        rows = self.db.execute(queries.GET_COLUMNS)
        result: dict[str, list[PgColumnInfo]] = {}
        for row in rows:
            col = PgColumnInfo(
                table_name=row["table_name"],
                column_name=row["column_name"],
                data_type=row["data_type"],
                is_nullable=bool(row.get("is_nullable", True)),
                column_default=row.get("column_default"),
                character_maximum_length=row.get("character_maximum_length"),
                numeric_precision=row.get("numeric_precision"),
            )
            result.setdefault(col.table_name, []).append(col)
        return result

    def get_indexes(self) -> list[PgIndexInfo]:
        rows = self.db.execute(queries.GET_INDEXES)
        return [
            PgIndexInfo(
                index_name=r["index_name"],
                table_name=r["table_name"],
                columns=r.get("columns") or [],
                is_unique=bool(r.get("is_unique", False)),
                index_definition=r.get("index_definition") or "",
            )
            for r in rows
        ]

    def get_constraints(self) -> list[PgConstraintInfo]:
        rows = self.db.execute(queries.GET_CONSTRAINTS)
        return [
            PgConstraintInfo(
                constraint_name=r["constraint_name"],
                table_name=r["table_name"],
                constraint_type=r["constraint_type"],
                columns=r.get("columns") or [],
                foreign_table=r.get("foreign_table"),
                foreign_columns=r.get("foreign_columns") or [],
                definition=r.get("definition") or "",
            )
            for r in rows
        ]

    def get_row_counts(self) -> dict[str, int]:
        rows = self.db.execute(queries.GET_TABLE_ROW_COUNTS)
        return {r["table_name"]: r["row_count"] for r in rows}

    def table_exists(self, table_name: str) -> bool:
        return bool(
            self.db.execute_scalar(queries.CHECK_TABLE_EXISTS, (table_name,))
        )

    def column_exists(self, table_name: str, column_name: str) -> bool:
        return bool(
            self.db.execute_scalar(
                queries.CHECK_COLUMN_EXISTS, (table_name, column_name)
            )
        )
