"""Tests for the migration planner."""

from odoo_shift.core.enums import (
    ChangeType,
    MigrationPhase,
    OdooVersion,
    OperationType,
    Severity,
)
from odoo_shift.core.models import (
    FieldChange,
    ModelChange,
    OdooFieldInfo,
    SchemaDiff,
)
from odoo_shift.planning.planner import MigrationPlanner


def test_plan_from_model_rename():
    diff = SchemaDiff(
        source_version=OdooVersion.V15,
        target_version=OdooVersion.V16,
        model_changes=[
            ModelChange(
                model="new.model",
                change_type=ChangeType.RENAMED,
                old_name="old.model",
                new_name="new.model",
                old_table="old_model",
                new_table="new_model",
            ),
        ],
        models_renamed=1,
    )

    planner = MigrationPlanner()
    plan = planner.generate_plan(diff)

    assert plan.total_operations > 0
    # Should have table rename + ir_model update + xmlid update
    op_types = {op.type for op in plan.operations}
    assert OperationType.RENAME_TABLE in op_types
    assert OperationType.UPDATE_IR_MODEL in op_types
    assert OperationType.UPDATE_XMLID in op_types


def test_plan_from_field_changes():
    diff = SchemaDiff(
        source_version=OdooVersion.V15,
        target_version=OdooVersion.V16,
        field_changes=[
            FieldChange(
                model="res.partner",
                field_name="new_email",
                change_type=ChangeType.RENAMED,
                old_name="email_addr",
                new_name="new_email",
            ),
            FieldChange(
                model="res.partner",
                field_name="phone2",
                change_type=ChangeType.ADDED,
                target_field=OdooFieldInfo(
                    name="phone2", model="res.partner", ttype="char"
                ),
            ),
            FieldChange(
                model="res.partner",
                field_name="fax",
                change_type=ChangeType.REMOVED,
            ),
        ],
        fields_renamed=1,
        fields_added=1,
        fields_removed=1,
    )

    planner = MigrationPlanner()
    plan = planner.generate_plan(diff)

    op_types = [op.type for op in plan.operations]
    assert OperationType.RENAME_COLUMN in op_types
    assert OperationType.ADD_COLUMN in op_types
    assert OperationType.DROP_COLUMN in op_types


def test_plan_has_execution_order():
    diff = SchemaDiff(
        source_version=OdooVersion.V15,
        target_version=OdooVersion.V16,
        model_changes=[
            ModelChange(
                model="test.model",
                change_type=ChangeType.RENAMED,
                old_name="old.model",
                new_name="test.model",
                old_table="old_model",
                new_table="test_model",
            ),
        ],
        models_renamed=1,
    )

    planner = MigrationPlanner()
    plan = planner.generate_plan(diff)

    assert len(plan.execution_order) > 0
    # Execution order should contain operation IDs
    op_ids = {op.id for op in plan.operations}
    for oid in plan.execution_order:
        assert oid in op_ids


def test_plan_empty_diff():
    diff = SchemaDiff(
        source_version=OdooVersion.V15,
        target_version=OdooVersion.V16,
    )

    planner = MigrationPlanner()
    plan = planner.generate_plan(diff)

    # May have version-specific operations from handlers, but no schema ops
    schema_ops = [op for op in plan.operations if op.phase == MigrationPhase.SCHEMA_MIGRATION]
    assert len(schema_ops) == 0


def test_plan_destructive_operations_counted():
    diff = SchemaDiff(
        source_version=OdooVersion.V15,
        target_version=OdooVersion.V16,
        field_changes=[
            FieldChange(
                model="res.partner",
                field_name="old_field",
                change_type=ChangeType.REMOVED,
            ),
        ],
        fields_removed=1,
    )

    planner = MigrationPlanner()
    plan = planner.generate_plan(diff)

    assert plan.destructive_operations > 0
