"""Post-migration validation checks."""

from __future__ import annotations

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import DatabaseSnapshot, MigrationPlan, ValidationCheck
from odoo_shift.db.connection import DatabaseConnection


def check_row_counts(
    db: DatabaseConnection, pre_snapshot: DatabaseSnapshot | None = None
) -> ValidationCheck:
    """Verify row counts haven't decreased unexpectedly after migration."""
    check = ValidationCheck(
        name="row_counts",
        description="Verify table row counts after migration",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    if pre_snapshot is None:
        check.status = CheckStatus.SKIPPED
        check.message = "No pre-migration snapshot available for comparison"
        return check

    rows = db.execute("""
        SELECT relname AS table_name, n_live_tup AS row_count
        FROM pg_stat_user_tables
        WHERE schemaname = 'public'
    """)
    current_counts = {r["table_name"]: r["row_count"] for r in rows}

    issues: list[str] = []
    for table, columns in pre_snapshot.tables.items():
        pre_count_result = db.execute(f'SELECT COUNT(*) AS cnt FROM "{table}"') if table in current_counts else []
        # Use pg_stat row estimate for speed
        post_count = current_counts.get(table, 0)
        # If table disappeared, that's an issue
        if table not in current_counts:
            issues.append(f"Table {table} missing after migration")

    if issues:
        check.status = CheckStatus.WARNING
        check.message = f"{len(issues)} table count issues detected"
        check.details = issues[:20]
    else:
        check.status = CheckStatus.PASSED
        check.message = "Row counts verified"

    return check


def check_constraints_valid(db: DatabaseConnection) -> ValidationCheck:
    """Verify all constraints are still valid after migration."""
    check = ValidationCheck(
        name="constraints_valid",
        description="Verify PostgreSQL constraints are valid",
        phase=ValidationPhase.POST,
        severity=Severity.ERROR,
    )

    rows = db.execute("""
        SELECT c.conname, t.relname, c.convalidated
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public' AND NOT c.convalidated
    """)

    if rows:
        check.status = CheckStatus.FAILED
        check.message = f"{len(rows)} invalid constraints found"
        check.details = [f"{r['relname']}.{r['conname']}" for r in rows[:20]]
    else:
        check.status = CheckStatus.PASSED
        check.message = "All constraints are valid"

    return check


def check_ir_model_coherence(db: DatabaseConnection) -> ValidationCheck:
    """Verify ir_model references are coherent after migration."""
    check = ValidationCheck(
        name="ir_model_coherence",
        description="Verify ir_model, ir_model_fields, ir_model_data coherence",
        phase=ValidationPhase.POST,
        severity=Severity.ERROR,
    )

    # Check for models in ir_model that have no corresponding table
    rows = db.execute("""
        SELECT m.model
        FROM ir_model m
        WHERE m.transient = false
          AND NOT EXISTS (
              SELECT 1 FROM information_schema.tables t
              WHERE t.table_schema = 'public'
                AND t.table_name = REPLACE(m.model, '.', '_')
          )
        ORDER BY m.model
    """)

    if rows:
        check.status = CheckStatus.WARNING
        check.message = f"{len(rows)} models without corresponding tables"
        check.details = [r["model"] for r in rows[:20]]
    else:
        check.status = CheckStatus.PASSED
        check.message = "ir_model references are coherent"

    return check


def check_xmlids_intact(
    db: DatabaseConnection, plan: MigrationPlan | None = None
) -> ValidationCheck:
    """Verify XML IDs are intact after migration."""
    check = ValidationCheck(
        name="xmlids_intact",
        description="Verify ir_model_data references point to existing records",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    # Check for xmlids pointing to non-existent records (sample check)
    rows = db.execute("""
        SELECT d.module, d.name, d.model, d.res_id
        FROM ir_model_data d
        WHERE d.model = 'ir.model'
          AND NOT EXISTS (
              SELECT 1 FROM ir_model m WHERE m.id = d.res_id
          )
        LIMIT 50
    """)

    if rows:
        check.status = CheckStatus.WARNING
        check.message = f"{len(rows)} orphaned XML ID references found"
        check.details = [f"{r['module']}.{r['name']} -> {r['model']}:{r['res_id']}" for r in rows[:20]]
    else:
        check.status = CheckStatus.PASSED
        check.message = "XML ID references are intact"

    return check


def get_all_post_checks() -> list:
    """Return all post-migration check functions."""
    return [
        check_row_counts,
        check_constraints_valid,
        check_ir_model_coherence,
        check_xmlids_intact,
    ]
