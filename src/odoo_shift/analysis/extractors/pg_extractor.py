"""Extract PostgreSQL schema information (tables, columns, indexes, constraints)."""

from __future__ import annotations

import logging

from odoo_shift.core.models import PgColumnInfo, PgConstraintInfo, PgIndexInfo
from odoo_shift.db.connection import DatabaseConnection
from odoo_shift.db.introspection import DatabaseIntrospector

logger = logging.getLogger(__name__)


class PgExtractor:
    """Reads raw PostgreSQL schema information."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db
        self._introspector = DatabaseIntrospector(db)

    def extract_tables_and_columns(self) -> dict[str, list[PgColumnInfo]]:
        """Extract all tables with their columns."""
        logger.info("Extracting PostgreSQL tables and columns...")
        columns = self._introspector.get_columns()
        logger.info("Extracted %d tables", len(columns))
        return columns

    def extract_indexes(self) -> list[PgIndexInfo]:
        """Extract all indexes."""
        logger.info("Extracting PostgreSQL indexes...")
        indexes = self._introspector.get_indexes()
        logger.info("Extracted %d indexes", len(indexes))
        return indexes

    def extract_constraints(self) -> list[PgConstraintInfo]:
        """Extract all constraints."""
        logger.info("Extracting PostgreSQL constraints...")
        constraints = self._introspector.get_constraints()
        logger.info("Extracted %d constraints", len(constraints))
        return constraints

    def extract_all(
        self,
    ) -> tuple[dict[str, list[PgColumnInfo]], list[PgIndexInfo], list[PgConstraintInfo]]:
        """Extract all PostgreSQL schema information."""
        tables = self.extract_tables_and_columns()
        indexes = self.extract_indexes()
        constraints = self.extract_constraints()
        return tables, indexes, constraints
