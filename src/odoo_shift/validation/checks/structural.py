"""Structural validation checks (table/column existence, types)."""

from __future__ import annotations

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import DatabaseSnapshot, ValidationCheck
from odoo_shift.db.connection import DatabaseConnection


def check_expected_tables_exist(
    db: DatabaseConnection, target_snapshot: DatabaseSnapshot
) -> ValidationCheck:
    """Verify all tables expected by the target version exist."""
    check = ValidationCheck(
        name="expected_tables_exist",
        description="Verify target-version tables exist in migrated database",
        phase=ValidationPhase.POST,
        severity=Severity.ERROR,
    )

    rows = db.execute("""
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
    """)
    existing = {r["table_name"] for r in rows}

    missing = []
    for table_name in target_snapshot.table_names:
        if table_name not in existing:
            missing.append(table_name)

    if missing:
        check.status = CheckStatus.FAILED
        check.message = f"{len(missing)} expected tables are missing"
        check.details = sorted(missing)[:30]
        check.affected_tables = sorted(missing)
    else:
        check.status = CheckStatus.PASSED
        check.message = "All expected tables exist"

    return check


def check_no_orphan_tables(db: DatabaseConnection) -> ValidationCheck:
    """Check for tables not registered in ir_model (potential leftovers)."""
    check = ValidationCheck(
        name="no_orphan_tables",
        description="Check for tables not registered in ir_model",
        phase=ValidationPhase.POST,
        severity=Severity.INFO,
    )

    rows = db.execute("""
        SELECT t.table_name
        FROM information_schema.tables t
        WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
          AND NOT EXISTS (
              SELECT 1 FROM ir_model m
              WHERE REPLACE(m.model, '.', '_') = t.table_name
          )
          AND t.table_name NOT LIKE 'ir_%'
          AND t.table_name NOT IN (
              'base_registry_signaling', 'base_cache_signaling',
              'wkf_instance', 'wkf_workitem', 'wkf_triggers'
          )
        ORDER BY t.table_name
    """)

    if rows:
        tables = [r["table_name"] for r in rows]
        check.status = CheckStatus.WARNING
        check.message = f"{len(tables)} tables not registered in ir_model"
        check.details = tables[:30]
    else:
        check.status = CheckStatus.PASSED
        check.message = "No orphan tables detected"

    return check
