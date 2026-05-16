"""Post-migration validation checks for Odoo menus."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import ValidationCheck
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)


def check_menu_actions_exist(conn: DatabaseConnection) -> ValidationCheck:
    """Verify that each menu points to an existing action."""
    check = ValidationCheck(
        name="menu_actions_exist",
        description="All menus point to existing actions",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    try:
        # Menus with actions that reference non-existent window actions
        rows = conn.execute("""
            SELECT m.id, m.name, m.action
            FROM ir_ui_menu m
            WHERE m.action IS NOT NULL
              AND m.action != ''
              AND m.action LIKE 'ir.actions.act_window,%'
              AND CAST(split_part(m.action, ',', 2) AS integer)
                  NOT IN (SELECT id FROM ir_act_window)
        """)

        broken_menus: list[str] = []
        if rows:
            broken_menus = [f"{r['name']} (action: {r['action']})" for r in rows[:20]]

        if broken_menus:
            check.status = CheckStatus.WARNING
            check.message = f"{len(rows)} menus point to non-existent actions"
            check.details = broken_menus
        else:
            check.status = CheckStatus.PASSED
            check.message = "All menu actions exist"
    except Exception as exc:
        check.status = CheckStatus.SKIPPED
        check.message = f"Could not check menu actions: {exc}"

    return check


def check_orphan_menus(conn: DatabaseConnection) -> ValidationCheck:
    """Detect menus whose parent no longer exists."""
    check = ValidationCheck(
        name="orphan_menus",
        description="All menus have existing parents",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    try:
        rows = conn.execute("""
            SELECT m.id, m.name, m.parent_id
            FROM ir_ui_menu m
            WHERE m.parent_id IS NOT NULL
              AND m.parent_id NOT IN (SELECT id FROM ir_ui_menu)
        """)

        if rows:
            orphans = [f"{r['name']} (parent_id: {r['parent_id']})" for r in rows[:20]]
            check.status = CheckStatus.WARNING
            check.message = f"{len(rows)} orphan menus (parent does not exist)"
            check.details = orphans
        else:
            check.status = CheckStatus.PASSED
            check.message = "No orphan menus found"
    except Exception as exc:
        check.status = CheckStatus.SKIPPED
        check.message = f"Could not check orphan menus: {exc}"

    return check
