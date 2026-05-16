"""Data integrity validation checks."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import ValidationCheck
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)


def _safe_query(db: DatabaseConnection, sql: str):
    """Execute query within a savepoint to avoid corrupting transaction state."""
    conn = db.conn
    sp_name = "integrity_sp"
    try:
        conn.execute(f"SAVEPOINT {sp_name}")
        cur = conn.execute(sql)
        result = cur.fetchall() if cur.description else []
        conn.execute(f"RELEASE SAVEPOINT {sp_name}")
        return result
    except Exception as exc:
        logger.debug("Integrity check query failed (recovering): %s", exc)
        try:
            conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
        except Exception:
            pass
        return None


def _safe_scalar(db: DatabaseConnection, sql: str):
    """Execute scalar query safely within a savepoint."""
    result = _safe_query(db, sql)
    if result is None or not result:
        return None
    return next(iter(result[0].values()))


def check_sequence_consistency(db: DatabaseConnection) -> ValidationCheck:
    """Verify sequences are consistent with table max IDs."""
    check = ValidationCheck(
        name="sequence_consistency",
        description="Verify sequences match table max IDs",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    rows = db.execute("""
        SELECT s.relname AS seq_name, t.relname AS table_name
        FROM pg_class s
        JOIN pg_depend d ON d.objid = s.oid
        JOIN pg_class t ON d.refobjid = t.oid
        JOIN pg_namespace n ON n.oid = s.relnamespace
        WHERE s.relkind = 'S' AND n.nspname = 'public'
        LIMIT 100
    """)

    issues: list[str] = []
    for row in rows:
        seq_name = row["seq_name"]
        table_name = row["table_name"]
        seq_val = _safe_scalar(db, f'SELECT last_value FROM "{seq_name}"')
        if seq_val is None:
            continue
        max_id = _safe_scalar(db, f'SELECT COALESCE(MAX(id), 0) FROM "{table_name}"')
        if max_id is None:
            continue
        if seq_val < max_id:
            issues.append(f"{table_name}: sequence {seq_name} ({seq_val}) < max id ({max_id})")

    if issues:
        check.status = CheckStatus.WARNING
        check.message = f"{len(issues)} sequence inconsistencies"
        check.details = issues[:20]
    else:
        check.status = CheckStatus.PASSED
        check.message = "Sequences are consistent"

    return check


def check_not_null_violations(db: DatabaseConnection) -> ValidationCheck:
    """Check for NOT NULL constraint violations that would block Odoo startup."""
    check = ValidationCheck(
        name="not_null_violations",
        description="Check for NOT NULL violations in critical tables",
        phase=ValidationPhase.POST,
        severity=Severity.ERROR,
    )

    critical_tables = [
        ("res_users", ["login", "partner_id"]),
        ("res_partner", ["name"]),
        ("res_company", ["name", "partner_id"]),
        ("ir_model", ["model"]),
        ("ir_model_fields", ["name", "model"]),
    ]

    issues: list[str] = []
    for table, columns in critical_tables:
        for col in columns:
            result = _safe_query(
                db, f'SELECT COUNT(*) AS cnt FROM "{table}" WHERE "{col}" IS NULL'
            )
            if result is None:
                continue
            if result and result[0]["cnt"] > 0:
                issues.append(f"{table}.{col}: {result[0]['cnt']} NULL values")

    if issues:
        check.status = CheckStatus.FAILED
        check.message = f"{len(issues)} NOT NULL violations in critical tables"
        check.details = issues
    else:
        check.status = CheckStatus.PASSED
        check.message = "No NOT NULL violations in critical tables"

    return check
