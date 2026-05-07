"""Tests for core Pydantic models."""

import json
from datetime import datetime, timezone

from odoo_shift.core.enums import (
    ChangeType,
    CheckStatus,
    ExecutionMode,
    ExecutionStatus,
    MigrationPhase,
    OdooVersion,
    OperationStatus,
    OperationType,
    Severity,
    ValidationPhase,
)
from odoo_shift.core.models import (
    DatabaseSnapshot,
    FieldChange,
    MigrationExecution,
    MigrationOperation,
    MigrationPlan,
    ModelChange,
    OdooFieldInfo,
    OdooModelInfo,
    OperationResult,
    SchemaDiff,
    ValidationCheck,
    ValidationReport,
)


def test_odoo_version_enum():
    assert OdooVersion.V15.value == "15.0"
    assert OdooVersion.V15.major == 15
    assert OdooVersion("16.0") == OdooVersion.V16


def test_database_snapshot_serialization():
    snap = DatabaseSnapshot(
        version=OdooVersion.V15,
        database_name="test_db",
        models={
            "res.partner": OdooModelInfo(
                name="Contact",
                model="res.partner",
                table_name="res_partner",
                fields={
                    "name": OdooFieldInfo(name="name", model="res.partner", ttype="char"),
                    "email": OdooFieldInfo(name="email", model="res.partner", ttype="char"),
                },
            )
        },
    )

    json_str = snap.model_dump_json()
    loaded = DatabaseSnapshot.model_validate_json(json_str)

    assert loaded.version == OdooVersion.V15
    assert loaded.database_name == "test_db"
    assert "res.partner" in loaded.models
    assert "name" in loaded.models["res.partner"].fields
    assert loaded.model_names == {"res.partner"}


def test_schema_diff_total_changes():
    diff = SchemaDiff(
        source_version=OdooVersion.V15,
        target_version=OdooVersion.V16,
        model_changes=[
            ModelChange(model="test.model", change_type=ChangeType.ADDED),
        ],
        field_changes=[
            FieldChange(model="res.partner", field_name="email", change_type=ChangeType.REMOVED),
            FieldChange(model="res.partner", field_name="phone", change_type=ChangeType.ADDED),
        ],
    )
    assert diff.total_changes == 3


def test_migration_plan_operations_by_phase():
    plan = MigrationPlan(
        source_version=OdooVersion.V15,
        target_version=OdooVersion.V16,
        operations=[
            MigrationOperation(
                id="op1", type=OperationType.RENAME_TABLE,
                phase=MigrationPhase.SCHEMA_MIGRATION,
                description="Rename table", sql="ALTER TABLE...",
            ),
            MigrationOperation(
                id="op2", type=OperationType.MOVE_DATA,
                phase=MigrationPhase.DATA_MIGRATION,
                description="Move data", sql="INSERT INTO...",
            ),
            MigrationOperation(
                id="op3", type=OperationType.VACUUM,
                phase=MigrationPhase.POST_MIGRATION,
                description="Vacuum", sql="VACUUM...",
            ),
        ],
    )

    by_phase = plan.operations_by_phase()
    assert len(by_phase[MigrationPhase.SCHEMA_MIGRATION]) == 1
    assert len(by_phase[MigrationPhase.DATA_MIGRATION]) == 1
    assert len(by_phase[MigrationPhase.POST_MIGRATION]) == 1


def test_migration_execution_progress():
    exe = MigrationExecution(
        id="test",
        operations_total=10,
        operations_completed=3,
    )
    assert exe.progress_pct == 30.0


def test_validation_report_summary():
    report = ValidationReport(
        phase=ValidationPhase.PRE,
        total_checks=4,
        passed=2,
        warnings=1,
        failures=1,
        skipped=0,
    )
    assert not report.is_clean
    assert "2 passed" in report.summary()
    assert "1 failed" in report.summary()


def test_field_change_with_rename():
    fc = FieldChange(
        model="res.partner",
        field_name="new_field",
        change_type=ChangeType.RENAMED,
        old_name="old_field",
        new_name="new_field",
        rename_score=0.85,
    )
    assert fc.rename_score == 0.85
    assert fc.old_name == "old_field"


def test_operation_result():
    result = OperationResult(
        operation_id="op1",
        status=OperationStatus.SUCCESS,
        duration_ms=123.45,
        rows_affected=42,
    )
    assert result.status == OperationStatus.SUCCESS
    assert result.rows_affected == 42
