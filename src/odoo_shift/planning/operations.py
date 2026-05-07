"""Factory for creating MigrationOperation instances from schema changes."""

from __future__ import annotations

import logging
from itertools import count

from odoo_shift.core.enums import (
    ChangeType,
    MigrationPhase,
    OperationType,
    Severity,
)
from odoo_shift.core.models import FieldChange, MigrationOperation, ModelChange, TableChange
from odoo_shift.utils.naming import model_to_table
from odoo_shift.utils.odoo_types import pg_type_for_ttype

from . import sql_generator as sql

logger = logging.getLogger(__name__)

_counter = count(1)


def _next_id(prefix: str) -> str:
    return f"{prefix}_{next(_counter):04d}"


def operations_for_model_rename(change: ModelChange) -> list[MigrationOperation]:
    """Generate operations for a model rename."""
    if not change.old_name or not change.new_name:
        return []
    if change.old_name == change.new_name:
        return []

    old_table = change.old_table or model_to_table(change.old_name)
    new_table = change.new_table or model_to_table(change.new_name)
    ops: list[MigrationOperation] = []

    if old_table != new_table:
        ops.append(MigrationOperation(
            id=_next_id("rename_table"),
            type=OperationType.RENAME_TABLE,
            phase=MigrationPhase.SCHEMA_MIGRATION,
            description=f"Rename table {old_table} -> {new_table}",
            severity=Severity.WARNING,
            sql=sql.sql_rename_table(old_table, new_table),
            rollback_sql=sql.sql_rename_table_rollback(old_table, new_table),
            model=change.new_name,
            table=new_table,
        ))

    # Update ir_model references
    ops.append(MigrationOperation(
        id=_next_id("update_ir_model"),
        type=OperationType.UPDATE_IR_MODEL,
        phase=MigrationPhase.DATA_MIGRATION,
        description=f"Update ir_model refs: {change.old_name} -> {change.new_name}",
        severity=Severity.WARNING,
        sql=sql.sql_update_ir_model(change.old_name, change.new_name),
        rollback_sql=sql.sql_update_ir_model(change.new_name, change.old_name),
        model=change.new_name,
        depends_on=[ops[0].id] if ops else [],
    ))

    # Update XML IDs
    ops.append(MigrationOperation(
        id=_next_id("update_xmlid"),
        type=OperationType.UPDATE_XMLID,
        phase=MigrationPhase.DATA_MIGRATION,
        description=f"Update XML IDs for model rename: {change.old_name} -> {change.new_name}",
        severity=Severity.INFO,
        sql=sql.sql_update_xmlids(change.old_name, change.new_name),
        rollback_sql=sql.sql_update_xmlids(change.new_name, change.old_name),
        model=change.new_name,
        depends_on=[ops[-1].id],
    ))

    return ops


def operations_for_field_rename(change: FieldChange) -> list[MigrationOperation]:
    """Generate operations for a field rename.

    Skips many2many and one2many fields which don't have physical columns
    (they use relation tables instead).
    """
    if not change.old_name or not change.new_name:
        return []

    # Skip no-op renames (same name)
    if change.old_name == change.new_name:
        return []

    # many2many/one2many fields don't have a column in the table
    src_ttype = None
    if change.source_field:
        src_ttype = change.source_field.ttype
    elif change.old_ttype:
        src_ttype = change.old_ttype
    if src_ttype in ("many2many", "one2many"):
        return []

    table = model_to_table(change.model)
    return [MigrationOperation(
        id=_next_id("rename_col"),
        type=OperationType.RENAME_COLUMN,
        phase=MigrationPhase.SCHEMA_MIGRATION,
        description=f"Rename column {table}.{change.old_name} -> {change.new_name}",
        severity=Severity.WARNING,
        sql=sql.sql_rename_column(table, change.old_name, change.new_name),
        rollback_sql=sql.sql_rename_column_rollback(table, change.old_name, change.new_name),
        model=change.model,
        field=change.new_name,
        table=table,
        column=change.new_name,
    )]


def operations_for_field_added(change: FieldChange) -> list[MigrationOperation]:
    """Generate operations for an added field.

    Always add columns as nullable first. If the field is required,
    a separate SET NOT NULL would be needed after data is populated.
    During migration, existing rows don't have data for the new column,
    so NOT NULL would always fail.
    """
    if not change.target_field:
        return []

    table = model_to_table(change.model)
    tgt = change.target_field
    pg_type = pg_type_for_ttype(tgt.ttype) or "text"

    # Always add as nullable - NOT NULL on existing tables with data will fail
    return [MigrationOperation(
        id=_next_id("add_col"),
        type=OperationType.ADD_COLUMN,
        phase=MigrationPhase.SCHEMA_MIGRATION,
        description=f"Add column {table}.{tgt.name} ({pg_type})",
        severity=Severity.INFO,
        sql=sql.sql_add_column(table, tgt.name, pg_type, nullable=True),
        rollback_sql=sql.sql_drop_column(table, tgt.name),
        model=change.model,
        field=tgt.name,
        table=table,
        column=tgt.name,
    )]


def operations_for_field_removed(change: FieldChange) -> list[MigrationOperation]:
    """Generate operations for a removed field (dropped column).

    Skips many2many/one2many (no physical column to drop).
    """
    # many2many/one2many don't have a column in the table
    src_ttype = None
    if change.source_field:
        src_ttype = change.source_field.ttype
    if src_ttype in ("many2many", "one2many"):
        return []

    table = model_to_table(change.model)
    return [MigrationOperation(
        id=_next_id("drop_col"),
        type=OperationType.DROP_COLUMN,
        phase=MigrationPhase.POST_MIGRATION,
        description=f"Drop column {table}.{change.field_name}",
        severity=Severity.WARNING,
        sql=sql.sql_drop_column(table, change.field_name),
        rollback_sql=None,  # Cannot restore dropped column data
        model=change.model,
        field=change.field_name,
        table=table,
        column=change.field_name,
        destructive=True,
        requires_confirmation=True,
    )]


def operations_for_type_change(change: FieldChange) -> list[MigrationOperation]:
    """Generate operations for a field type change."""
    if not change.old_column_type or not change.new_column_type:
        return []

    table = model_to_table(change.model)
    new_pg = change.new_column_type
    using = f'"{change.field_name}"::{new_pg}'

    return [MigrationOperation(
        id=_next_id("alter_type"),
        type=OperationType.ALTER_COLUMN_TYPE,
        phase=MigrationPhase.SCHEMA_MIGRATION,
        description=f"Change type of {table}.{change.field_name}: {change.old_column_type} -> {new_pg}",
        severity=Severity.ERROR,
        sql=sql.sql_alter_column_type(table, change.field_name, new_pg, using=using),
        rollback_sql=sql.sql_alter_column_type(
            table, change.field_name, change.old_column_type,
            using=f'"{change.field_name}"::{change.old_column_type}',
        ),
        model=change.model,
        field=change.field_name,
        table=table,
        column=change.field_name,
        destructive=True,
    )]
