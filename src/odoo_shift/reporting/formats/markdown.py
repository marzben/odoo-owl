"""Markdown report renderer."""

from __future__ import annotations

from datetime import datetime, timezone

from odoo_shift.core.models import MigrationExecution, MigrationPlan, SchemaDiff, ValidationReport


def render_markdown_report(
    *,
    analysis: SchemaDiff | None = None,
    plan: MigrationPlan | None = None,
    execution: MigrationExecution | None = None,
    validation: ValidationReport | None = None,
) -> str:
    """Render a Markdown report."""
    lines: list[str] = [
        "# Odoo Shift Migration Report",
        "",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
    ]

    if analysis:
        lines.extend(_render_analysis(analysis))
    if plan:
        lines.extend(_render_plan(plan))
    if execution:
        lines.extend(_render_execution(execution))
    if validation:
        lines.extend(_render_validation(validation))

    return "\n".join(lines)


def _render_analysis(diff: SchemaDiff) -> list[str]:
    lines = [
        f"## Schema Analysis ({diff.source_version.value} -> {diff.target_version.value})",
        "",
        f"| Metric | Count |",
        f"|--------|-------|",
        f"| Models Added | {diff.models_added} |",
        f"| Models Removed | {diff.models_removed} |",
        f"| Models Renamed | {diff.models_renamed} |",
        f"| Fields Added | {diff.fields_added} |",
        f"| Fields Removed | {diff.fields_removed} |",
        f"| Fields Renamed | {diff.fields_renamed} |",
        f"| Fields Type Changed | {diff.fields_type_changed} |",
        "",
        "### Model Changes",
        "",
        "| Model | Change | Fields Affected | Details |",
        "|-------|--------|-----------------|---------|",
    ]
    for mc in diff.model_changes:
        name = mc.new_name or mc.old_name or mc.model
        detail = ""
        if mc.change_type.value == "renamed":
            detail = f"{mc.old_name} -> {mc.new_name}"
        elif mc.details:
            detail = mc.details
        lines.append(f"| {name} | {mc.change_type.value} | {len(mc.field_changes)} | {detail} |")

    lines.extend(["", "### Field Changes", "", "| Model | Field | Change | Details |", "|-------|-------|--------|---------|"])
    for fc in diff.field_changes[:200]:
        detail = fc.details or ""
        if fc.change_type.value == "renamed" and fc.rename_score:
            detail = f"{fc.old_name} -> {fc.new_name} (score: {fc.rename_score:.2f})"
        lines.append(f"| {fc.model} | {fc.field_name} | {fc.change_type.value} | {detail} |")
    lines.append("")
    return lines


def _render_plan(plan: MigrationPlan) -> list[str]:
    lines = [
        f"## Migration Plan ({plan.source_version.value} -> {plan.target_version.value})",
        "",
        f"- **Total operations:** {plan.total_operations}",
        f"- **Destructive:** {plan.destructive_operations}",
        f"- **Require confirmation:** {plan.requires_confirmation}",
        "",
        "| # | Phase | Type | Description | Destructive |",
        "|---|-------|------|-------------|-------------|",
    ]
    for i, op in enumerate(plan.operations, 1):
        destr = "Yes" if op.destructive else ""
        lines.append(f"| {i} | {op.phase.value} | {op.type.value} | {op.description} | {destr} |")
    lines.append("")
    return lines


def _render_execution(exe: MigrationExecution) -> list[str]:
    lines = [
        "## Execution Results",
        "",
        f"- **Mode:** {exe.mode.value}",
        f"- **Status:** {exe.status.value}",
        f"- **Progress:** {exe.progress_pct:.1f}%",
        "",
        "| Operation | Status | Duration | Rows | Error |",
        "|-----------|--------|----------|------|-------|",
    ]
    for r in exe.results:
        dur = f"{r.duration_ms:.0f}ms" if r.duration_ms else ""
        lines.append(f"| {r.operation_id} | {r.status.value} | {dur} | {r.rows_affected or ''} | {r.error or ''} |")
    lines.append("")
    return lines


def _render_validation(report: ValidationReport) -> list[str]:
    lines = [
        f"## Validation ({report.phase.value})",
        "",
        f"{report.summary()}",
        "",
        "| Check | Status | Severity | Message |",
        "|-------|--------|----------|---------|",
    ]
    for c in report.checks:
        lines.append(f"| {c.name} | {c.status.value} | {c.severity.value} | {c.message} |")
    lines.append("")
    return lines
