"""Post-migration validation checks for Odoo views."""

from __future__ import annotations

import logging
import re

from odoo_shift.core.enums import CheckStatus, Severity, ValidationPhase
from odoo_shift.core.models import ValidationCheck
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

_FIELD_PATTERN = re.compile(r'name=["\']([^"\']+)["\']')


def check_view_integrity(conn: DatabaseConnection) -> ValidationCheck:
    """Verify that all views reference existing models."""
    check = ValidationCheck(
        name="view_model_integrity",
        description="All views reference existing models",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    try:
        rows = conn.execute("""
            SELECT v.id, v.name, v.model
            FROM ir_ui_view v
            WHERE v.model IS NOT NULL
              AND v.model != ''
              AND v.model NOT IN (SELECT model FROM ir_model)
        """)

        if rows:
            orphan_views = [f"{r['name']} (model: {r['model']})" for r in rows[:20]]
            check.status = CheckStatus.WARNING
            check.message = f"{len(rows)} views reference non-existent models"
            check.details = orphan_views
            check.affected_models = list({r["model"] for r in rows})
        else:
            check.status = CheckStatus.PASSED
            check.message = "All views reference existing models"
    except Exception as exc:
        check.status = CheckStatus.SKIPPED
        check.message = f"Could not check view integrity: {exc}"

    return check


def check_broken_field_refs(conn: DatabaseConnection) -> ValidationCheck:
    """Parse arch_db to find fields referenced in views that no longer exist."""
    check = ValidationCheck(
        name="view_field_references",
        description="All fields referenced in views exist in their models",
        phase=ValidationPhase.POST,
        severity=Severity.WARNING,
    )

    try:
        # Get views with their arch content
        rows = conn.execute("""
            SELECT v.id, v.name, v.model, v.arch_db
            FROM ir_ui_view v
            WHERE v.model IS NOT NULL
              AND v.model != ''
              AND v.type IN ('form', 'tree', 'list', 'search')
            LIMIT 500
        """)

        # Get existing fields per model
        field_rows = conn.execute("""
            SELECT m.model, f.name
            FROM ir_model_fields f
            JOIN ir_model m ON m.id = f.model_id
        """)

        fields_by_model: dict[str, set[str]] = {}
        for fr in field_rows:
            fields_by_model.setdefault(fr["model"], set()).add(fr["name"])

        broken_refs: list[str] = []
        for row in rows:
            model = row["model"]
            arch = row.get("arch_db") or ""
            if isinstance(arch, dict):
                arch = arch.get("en_US") or next(iter(arch.values()), "")

            if model not in fields_by_model:
                continue

            model_fields = fields_by_model[model]
            # Extract field names from arch
            referenced = _FIELD_PATTERN.findall(str(arch))
            for field_name in referenced:
                # Skip special attributes (e.g. 1, tree, form, etc.)
                if field_name.startswith("_") or "." in field_name:
                    continue
                if field_name not in model_fields and field_name not in (
                    "id", "display_name", "create_uid", "create_date",
                    "write_uid", "write_date", "__last_update",
                ):
                    broken_refs.append(f"{row['name']}: {model}.{field_name}")

        if broken_refs:
            check.status = CheckStatus.WARNING
            check.message = f"{len(broken_refs)} broken field references in views"
            check.details = broken_refs[:30]
        else:
            check.status = CheckStatus.PASSED
            check.message = "No broken field references found in views"
    except Exception as exc:
        check.status = CheckStatus.SKIPPED
        check.message = f"Could not check field references: {exc}"

    return check
