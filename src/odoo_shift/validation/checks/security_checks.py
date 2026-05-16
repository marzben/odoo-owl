"""Post-migration validation checks for Odoo security."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import ValidationCheck
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)


def check_access_rights_complete(conn: DatabaseConnection) -> ValidationCheck:
    """Verify that each model has at least one ir.model.access record."""
    check = ValidationCheck(
        name="access_rights_complete",
        description="All models have at least one access right defined",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    try:
        rows = conn.execute("""
            SELECT m.model, m.name
            FROM ir_model m
            WHERE m.model NOT LIKE 'ir.%'
              AND m.model NOT LIKE 'base.%'
              AND m.transient = false
              AND NOT EXISTS (
                  SELECT 1 FROM ir_model_access a
                  WHERE a.model_id = m.id
              )
            ORDER BY m.model
            LIMIT 50
        """)

        if rows:
            models_without_acl = [f"{r['model']} ({r['name']})" for r in rows]
            check.status = CheckStatus.WARNING
            check.message = f"{len(rows)} models without access rights"
            check.details = models_without_acl
            check.affected_models = [r["model"] for r in rows]
        else:
            check.status = CheckStatus.PASSED
            check.message = "All models have access rights defined"
    except Exception as exc:
        check.status = CheckStatus.SKIPPED
        check.message = f"Could not check access rights: {exc}"

    return check


def check_record_rules_valid(conn: DatabaseConnection) -> ValidationCheck:
    """Verify that domain_force values in ir.rule are syntactically valid."""
    check = ValidationCheck(
        name="record_rules_valid",
        description="All record rule domains are syntactically valid",
        phase=ValidationPhase.POST,
        severity=Severity.ERROR,
    )

    try:
        rows = conn.execute("""
            SELECT r.id, r.name, r.domain_force, m.model
            FROM ir_rule r
            JOIN ir_model m ON m.id = r.model_id
            WHERE r.domain_force IS NOT NULL
              AND r.domain_force != ''
              AND r.domain_force != '[]'
        """)

        invalid_rules: list[str] = []
        for row in rows:
            domain = row.get("domain_force") or ""
            if isinstance(domain, dict):
                domain = str(domain)
            # Basic syntax check: should start with [ and end with ]
            domain_stripped = domain.strip()
            if domain_stripped and not (
                domain_stripped.startswith("[") and domain_stripped.endswith("]")
            ):
                invalid_rules.append(
                    f"{row['name']} ({row['model']}): {domain_stripped[:100]}"
                )

        if invalid_rules:
            check.status = CheckStatus.WARNING
            check.message = f"{len(invalid_rules)} record rules with potentially invalid domains"
            check.details = invalid_rules[:20]
        else:
            check.status = CheckStatus.PASSED
            check.message = "All record rule domains appear syntactically valid"
    except Exception as exc:
        check.status = CheckStatus.SKIPPED
        check.message = f"Could not check record rules: {exc}"

    return check
