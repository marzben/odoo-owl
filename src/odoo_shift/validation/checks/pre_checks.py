"""Pre-migration validation checks."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import ValidationCheck
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)


def _safe_execute(db: DatabaseConnection, sql: str) -> list[dict] | None:
    """Execute a query safely, recovering from errors via savepoint."""
    conn = db.conn
    sp_name = "check_sp"
    try:
        conn.execute(f"SAVEPOINT {sp_name}")
        cur = conn.execute(sql)
        result = cur.fetchall() if cur.description else []
        conn.execute(f"RELEASE SAVEPOINT {sp_name}")
        return result
    except Exception as exc:
        logger.debug("Check query failed (recovering): %s", exc)
        try:
            conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
        except Exception:
            pass
        return None


def check_foreign_key_integrity(db: DatabaseConnection) -> ValidationCheck:
    """Check for orphaned foreign key references."""
    check = ValidationCheck(
        name="foreign_key_integrity",
        description="Check for orphaned foreign key references",
        phase=ValidationPhase.PRE,
        severity=Severity.ERROR,
    )

    rows = db.execute("""
        SELECT
            c.conname,
            t.relname AS table_name,
            a.attname AS column_name,
            ft.relname AS foreign_table,
            fa.attname AS foreign_column
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_class ft ON ft.oid = c.confrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = c.conkey[1]
        JOIN pg_attribute fa ON fa.attrelid = ft.oid AND fa.attnum = c.confkey[1]
        WHERE c.contype = 'f' AND n.nspname = 'public'
          AND array_length(c.conkey, 1) = 1
        LIMIT 50
    """)

    orphan_count = 0
    details: list[str] = []

    for row in rows:
        table = row["table_name"]
        column = row["column_name"]
        foreign_table = row["foreign_table"]
        foreign_column = row["foreign_column"]
        result = _safe_execute(db, f"""
            SELECT COUNT(*) AS cnt
            FROM "{table}" src
            LEFT JOIN "{foreign_table}" tgt ON src."{column}" = tgt."{foreign_column}"
            WHERE src."{column}" IS NOT NULL AND tgt."{foreign_column}" IS NULL
        """)
        if result is None:
            continue
        cnt = result[0]["cnt"] if result else 0
        if cnt > 0:
            orphan_count += cnt
            details.append(f"{table}.{column} -> {foreign_table}.{foreign_column}: {cnt} orphans")

    if orphan_count > 0:
        check.status = CheckStatus.FAILED
        check.message = f"Found {orphan_count} orphaned FK references"
        check.details = details[:20]
    else:
        check.status = CheckStatus.PASSED
        check.message = "No orphaned FK references found"

    return check


def check_duplicate_xmlids(db: DatabaseConnection) -> ValidationCheck:
    """Check for duplicate XML IDs."""
    check = ValidationCheck(
        name="duplicate_xmlids",
        description="Check for duplicate ir_model_data records",
        phase=ValidationPhase.PRE,
        severity=Severity.WARNING,
    )

    rows = db.execute("""
        SELECT module, name, model, COUNT(*) AS cnt
        FROM ir_model_data
        GROUP BY module, name, model
        HAVING COUNT(*) > 1
        ORDER BY cnt DESC
        LIMIT 100
    """)

    if rows:
        check.status = CheckStatus.WARNING
        check.message = f"Found {len(rows)} duplicate XML ID groups"
        check.details = [
            f"{r['module']}.{r['name']} ({r['model']}): {r['cnt']} duplicates"
            for r in rows[:20]
        ]
    else:
        check.status = CheckStatus.PASSED
        check.message = "No duplicate XML IDs found"

    return check


def check_null_required_fields(db: DatabaseConnection) -> ValidationCheck:
    """Check for NULL values in fields marked as required."""
    check = ValidationCheck(
        name="null_required_fields",
        description="Check for NULL values in required fields",
        phase=ValidationPhase.PRE,
        severity=Severity.WARNING,
    )

    rows = db.execute("""
        SELECT f.model, f.name AS field_name
        FROM ir_model_fields f
        WHERE f.required = true AND f.store = true
          AND f.ttype NOT IN ('one2many', 'many2many')
        ORDER BY f.model, f.name
    """)

    issues: list[str] = []
    for row in rows[:100]:
        table = row["model"].replace(".", "_")
        field = row["field_name"]
        result = _safe_execute(db, f"""
            SELECT COUNT(*) AS cnt FROM "{table}"
            WHERE "{field}" IS NULL
        """)
        if result is None:
            continue
        if result and result[0]["cnt"] > 0:
            issues.append(f"{row['model']}.{field}: {result[0]['cnt']} NULL values")

    if issues:
        check.status = CheckStatus.WARNING
        check.message = f"Found {len(issues)} required fields with NULL values"
        check.details = issues[:20]
    else:
        check.status = CheckStatus.PASSED
        check.message = "No NULL values in required fields"

    return check


def get_all_pre_checks() -> list:
    """Return all pre-migration check functions."""
    return [
        check_foreign_key_integrity,
        check_duplicate_xmlids,
        check_null_required_fields,
    ]
