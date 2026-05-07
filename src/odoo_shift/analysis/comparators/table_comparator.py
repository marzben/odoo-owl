"""Compare raw PostgreSQL tables between source and target snapshots."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import ChangeType, Severity
from odoo_shift.core.models import DatabaseSnapshot, TableChange

logger = logging.getLogger(__name__)


class TableComparator:
    """Compares raw PostgreSQL tables between two snapshots.

    Provides a low-level view complementing the ORM-level comparators.
    Useful for detecting tables/columns that exist outside the ORM
    (custom SQL, legacy tables, m2m relation tables).
    """

    def __init__(
        self,
        known_table_renames: dict[str, str] | None = None,
    ) -> None:
        self.known_table_renames = known_table_renames or {}

    def compare(
        self, source: DatabaseSnapshot, target: DatabaseSnapshot
    ) -> list[TableChange]:
        changes: list[TableChange] = []

        src_tables = set(source.tables.keys())
        tgt_tables = set(target.tables.keys())

        renamed_src: set[str] = set()
        renamed_tgt: set[str] = set()

        # Known table renames
        for old_name, new_name in self.known_table_renames.items():
            if old_name in src_tables and new_name in tgt_tables:
                changes.append(TableChange(
                    table_name=new_name,
                    change_type=ChangeType.RENAMED,
                    severity=Severity.WARNING,
                    old_name=old_name,
                    new_name=new_name,
                    details=f"Known table rename: {old_name} -> {new_name}",
                ))
                renamed_src.add(old_name)
                renamed_tgt.add(new_name)

        # Removed tables
        for table in sorted(src_tables - tgt_tables - renamed_src):
            changes.append(TableChange(
                table_name=table,
                change_type=ChangeType.REMOVED,
                severity=Severity.WARNING,
                old_name=table,
                details=f"Table {table} removed",
            ))

        # Added tables
        for table in sorted(tgt_tables - src_tables - renamed_tgt):
            changes.append(TableChange(
                table_name=table,
                change_type=ChangeType.ADDED,
                severity=Severity.INFO,
                new_name=table,
                details=f"Table {table} added",
            ))

        # Column changes in shared tables
        for table in sorted(src_tables & tgt_tables - renamed_src):
            src_cols = {c.column_name: c for c in source.tables[table]}
            tgt_cols = {c.column_name: c for c in target.tables[table]}

            col_changes: list[dict] = []

            for col_name in sorted(set(src_cols) - set(tgt_cols)):
                col_changes.append({
                    "column": col_name,
                    "change": "removed",
                    "old_type": src_cols[col_name].data_type,
                })

            for col_name in sorted(set(tgt_cols) - set(src_cols)):
                col_changes.append({
                    "column": col_name,
                    "change": "added",
                    "new_type": tgt_cols[col_name].data_type,
                })

            for col_name in sorted(set(src_cols) & set(tgt_cols)):
                sc = src_cols[col_name]
                tc = tgt_cols[col_name]
                if sc.data_type != tc.data_type:
                    col_changes.append({
                        "column": col_name,
                        "change": "type_changed",
                        "old_type": sc.data_type,
                        "new_type": tc.data_type,
                    })
                if sc.is_nullable != tc.is_nullable:
                    col_changes.append({
                        "column": col_name,
                        "change": "nullable_changed",
                        "old": sc.is_nullable,
                        "new": tc.is_nullable,
                    })

            if col_changes:
                changes.append(TableChange(
                    table_name=table,
                    change_type=ChangeType.MODIFIED,
                    severity=Severity.INFO,
                    column_changes=col_changes,
                    details=f"{len(col_changes)} column change(s)",
                ))

        logger.info("Table comparison: %d changes", len(changes))
        return changes
