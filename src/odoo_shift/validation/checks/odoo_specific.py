"""Odoo-specific validation checks."""

from __future__ import annotations

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import ValidationCheck
from odoo_shift.db.connection import DatabaseConnection


def check_base_module_installed(db: DatabaseConnection) -> ValidationCheck:
    """Verify the base module is installed and has correct version."""
    check = ValidationCheck(
        name="base_module_installed",
        description="Verify base module is installed",
        phase=ValidationPhase.PRE,
        severity=Severity.CRITICAL,
    )

    result = db.execute(
        "SELECT state, latest_version FROM ir_module_module WHERE name = 'base'"
    )

    if not result:
        check.status = CheckStatus.FAILED
        check.message = "Base module not found in ir_module_module"
        return check

    row = result[0]
    if row["state"] != "installed":
        check.status = CheckStatus.FAILED
        check.message = f"Base module state is '{row['state']}', expected 'installed'"
    else:
        check.status = CheckStatus.PASSED
        check.message = f"Base module installed (version: {row['latest_version']})"

    return check


def check_no_pending_upgrades(db: DatabaseConnection) -> ValidationCheck:
    """Check that no modules are in a pending upgrade state."""
    check = ValidationCheck(
        name="no_pending_upgrades",
        description="Check for modules in pending upgrade state",
        phase=ValidationPhase.PRE,
        severity=Severity.WARNING,
    )

    rows = db.execute("""
        SELECT name, state FROM ir_module_module
        WHERE state IN ('to upgrade', 'to install', 'to remove')
        ORDER BY name
    """)

    if rows:
        check.status = CheckStatus.WARNING
        check.message = f"{len(rows)} modules in pending state"
        check.details = [f"{r['name']}: {r['state']}" for r in rows]
        check.affected_models = [r["name"] for r in rows]
    else:
        check.status = CheckStatus.PASSED
        check.message = "No modules in pending state"

    return check


def check_cron_disabled(db: DatabaseConnection) -> ValidationCheck:
    """Recommend disabling cron jobs before migration."""
    check = ValidationCheck(
        name="cron_disabled",
        description="Check if cron jobs are disabled (recommended before migration)",
        phase=ValidationPhase.PRE,
        severity=Severity.WARNING,
    )

    rows = db.execute("""
        SELECT COUNT(*) AS cnt FROM ir_cron WHERE active = true
    """)

    active_count = rows[0]["cnt"] if rows else 0
    if active_count > 0:
        check.status = CheckStatus.WARNING
        check.message = f"{active_count} active cron jobs. Consider disabling before migration."
    else:
        check.status = CheckStatus.PASSED
        check.message = "No active cron jobs"

    return check


def check_admin_access(db: DatabaseConnection) -> ValidationCheck:
    """Verify admin user exists and is active."""
    check = ValidationCheck(
        name="admin_access",
        description="Verify admin user is accessible",
        phase=ValidationPhase.POST,
        severity=Severity.ERROR,
    )

    rows = db.execute("""
        SELECT u.id, u.login, u.active, p.name
        FROM res_users u
        JOIN res_partner p ON u.partner_id = p.id
        WHERE u.id = 2 OR u.login = 'admin'
        LIMIT 1
    """)

    if not rows:
        check.status = CheckStatus.FAILED
        check.message = "Admin user not found"
    elif not rows[0].get("active", False):
        check.status = CheckStatus.WARNING
        check.message = "Admin user exists but is inactive"
    else:
        check.status = CheckStatus.PASSED
        check.message = f"Admin user active: {rows[0]['login']}"

    return check
