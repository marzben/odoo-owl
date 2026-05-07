"""Detect and resolve conflicting migration operations."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import OperationType
from odoo_shift.core.exceptions import ConflictError
from odoo_shift.core.models import MigrationOperation

logger = logging.getLogger(__name__)


class ConflictResolver:
    """Detects and resolves conflicts between migration operations.

    Conflicts include:
    - Two operations targeting the same column
    - Rename + drop on the same entity
    - Circular renames
    """

    def check_conflicts(
        self, operations: list[MigrationOperation]
    ) -> list[str]:
        """Check for conflicts and return a list of warning messages."""
        warnings: list[str] = []

        # Group by target (table.column)
        by_target: dict[str, list[MigrationOperation]] = {}
        for op in operations:
            if op.table and op.column:
                key = f"{op.table}.{op.column}"
                by_target.setdefault(key, []).append(op)

        # Check for multiple operations on the same column
        for key, ops in by_target.items():
            if len(ops) > 1:
                op_types = [op.type.value for op in ops]
                # Rename + drop is a conflict
                if OperationType.RENAME_COLUMN.value in op_types and OperationType.DROP_COLUMN.value in op_types:
                    warnings.append(
                        f"Conflict on {key}: both RENAME and DROP. "
                        f"The DROP will be removed (rename takes precedence)."
                    )
                elif len(set(op_types)) > 1:
                    warnings.append(
                        f"Multiple operations on {key}: {op_types}. "
                        f"Review for potential conflicts."
                    )

        # Check for circular table renames
        renames: dict[str, str] = {}
        for op in operations:
            if op.type == OperationType.RENAME_TABLE and op.table:
                old = op.metadata.get("old_table") or ""
                new = op.table
                if old:
                    renames[old] = new

        for start, end in renames.items():
            current = end
            visited = {start}
            while current in renames:
                if current in visited:
                    warnings.append(f"Circular rename detected involving: {visited}")
                    break
                visited.add(current)
                current = renames[current]

        return warnings

    def resolve(
        self, operations: list[MigrationOperation]
    ) -> list[MigrationOperation]:
        """Remove conflicting operations, keeping the most important one."""
        by_target: dict[str, list[MigrationOperation]] = {}
        for op in operations:
            if op.table and op.column:
                key = f"{op.table}.{op.column}"
                by_target.setdefault(key, []).append(op)

        remove_ids: set[str] = set()

        for key, ops in by_target.items():
            if len(ops) <= 1:
                continue
            has_rename = any(op.type == OperationType.RENAME_COLUMN for op in ops)
            if has_rename:
                # Remove drops that conflict with renames
                for op in ops:
                    if op.type == OperationType.DROP_COLUMN:
                        remove_ids.add(op.id)
                        logger.info(
                            "Resolved conflict: removed DROP %s (rename takes precedence)", key
                        )

        return [op for op in operations if op.id not in remove_ids]
