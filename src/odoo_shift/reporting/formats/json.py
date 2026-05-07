"""JSON report renderer."""

from __future__ import annotations

import json

from odoo_shift.core.models import MigrationExecution, MigrationPlan, SchemaDiff, ValidationReport


def render_json_report(
    *,
    analysis: SchemaDiff | None = None,
    plan: MigrationPlan | None = None,
    execution: MigrationExecution | None = None,
    validation: ValidationReport | None = None,
) -> str:
    """Render a JSON report."""
    data: dict = {}

    if analysis:
        data["analysis"] = json.loads(analysis.model_dump_json())
    if plan:
        data["plan"] = json.loads(plan.model_dump_json())
    if execution:
        data["execution"] = json.loads(execution.model_dump_json())
    if validation:
        data["validation"] = json.loads(validation.model_dump_json())

    return json.dumps(data, indent=2, ensure_ascii=False)
