"""Tests for conflict resolution."""

from odoo_shift.core.enums import MigrationPhase, OperationType, Severity
from odoo_shift.core.models import MigrationOperation
from odoo_shift.planning.conflict_resolver import ConflictResolver


def _op(id: str, op_type: OperationType, table: str = "t", column: str = "c") -> MigrationOperation:
    return MigrationOperation(
        id=id,
        type=op_type,
        phase=MigrationPhase.SCHEMA_MIGRATION,
        description=f"op {id}",
        severity=Severity.INFO,
        sql="SELECT 1;",
        table=table,
        column=column,
    )


class TestConflictResolver:
    def setup_method(self):
        self.resolver = ConflictResolver()

    def test_rename_takes_precedence_over_drop(self):
        ops = [
            _op("1", OperationType.RENAME_COLUMN),
            _op("2", OperationType.DROP_COLUMN),
        ]
        warnings = self.resolver.check_conflicts(ops)
        assert len(warnings) > 0

        resolved = self.resolver.resolve(ops)
        assert len(resolved) == 1
        assert resolved[0].type == OperationType.RENAME_COLUMN

    def test_no_conflict(self):
        ops = [
            _op("1", OperationType.RENAME_COLUMN, table="t1", column="c1"),
            _op("2", OperationType.ADD_COLUMN, table="t2", column="c2"),
        ]
        warnings = self.resolver.check_conflicts(ops)
        assert len(warnings) == 0

        resolved = self.resolver.resolve(ops)
        assert len(resolved) == 2

    def test_multiple_ops_same_column_warning(self):
        ops = [
            _op("1", OperationType.RENAME_COLUMN),
            _op("2", OperationType.ALTER_COLUMN_TYPE),
        ]
        warnings = self.resolver.check_conflicts(ops)
        assert len(warnings) > 0
