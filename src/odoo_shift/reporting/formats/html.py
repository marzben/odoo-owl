"""HTML report renderer."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from odoo_shift.core.models import MigrationExecution, MigrationPlan, SchemaDiff, ValidationReport


def render_html_report(
    *,
    analysis: SchemaDiff | None = None,
    plan: MigrationPlan | None = None,
    execution: MigrationExecution | None = None,
    validation: ValidationReport | None = None,
) -> str:
    """Render a full HTML report."""
    sections: list[str] = []

    if analysis:
        sections.append(_render_analysis_section(analysis))
    if plan:
        sections.append(_render_plan_section(plan))
    if execution:
        sections.append(_render_execution_section(execution))
    if validation:
        sections.append(_render_validation_section(validation))

    body = "\n".join(sections) if sections else "<p>No data provided.</p>"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Odoo Shift Migration Report</title>
<style>
  :root {{ --bg: #f8f9fa; --card: #fff; --border: #dee2e6; --primary: #0d6efd;
           --success: #198754; --warning: #ffc107; --danger: #dc3545; --info: #0dcaf0; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
         background: var(--bg); color: #212529; line-height: 1.6; padding: 2rem; }}
  .container {{ max-width: 1200px; margin: 0 auto; }}
  h1 {{ margin-bottom: 0.5rem; }} h2 {{ margin: 1.5rem 0 0.75rem; border-bottom: 2px solid var(--primary); padding-bottom: 0.3rem; }}
  h3 {{ margin: 1rem 0 0.5rem; }}
  .meta {{ color: #6c757d; font-size: 0.9rem; margin-bottom: 1.5rem; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 1.25rem; margin-bottom: 1rem; }}
  .stats {{ display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1rem; }}
  .stat {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 1rem; min-width: 140px; text-align: center; }}
  .stat .value {{ font-size: 1.8rem; font-weight: bold; }} .stat .label {{ font-size: 0.85rem; color: #6c757d; }}
  table {{ width: 100%; border-collapse: collapse; margin: 0.5rem 0; }}
  th, td {{ padding: 0.5rem 0.75rem; border: 1px solid var(--border); text-align: left; font-size: 0.9rem; }}
  th {{ background: #e9ecef; font-weight: 600; }}
  .badge {{ display: inline-block; padding: 0.15rem 0.5rem; border-radius: 4px; font-size: 0.8rem; font-weight: 500; color: #fff; }}
  .badge-added {{ background: var(--success); }} .badge-removed {{ background: var(--danger); }}
  .badge-renamed {{ background: var(--primary); }} .badge-modified {{ background: var(--warning); color: #212529; }}
  .badge-passed {{ background: var(--success); }} .badge-failed {{ background: var(--danger); }}
  .badge-warning {{ background: var(--warning); color: #212529; }} .badge-skipped {{ background: #6c757d; }}
  .badge-info {{ background: var(--info); color: #212529; }}
  .severity-critical {{ color: var(--danger); font-weight: bold; }}
  .severity-error {{ color: var(--danger); }} .severity-warning {{ color: #b45309; }}
</style>
</head>
<body>
<div class="container">
  <h1>Odoo Shift Migration Report</h1>
  <p class="meta">Generated on {now}</p>
  {body}
</div>
</body>
</html>"""


def _render_analysis_section(diff: SchemaDiff) -> str:
    rows = ""
    for mc in diff.model_changes:
        badge = f'<span class="badge badge-{mc.change_type.value}">{mc.change_type.value}</span>'
        name = mc.new_name or mc.old_name or mc.model
        detail = ""
        if mc.change_type.value == "renamed":
            detail = f"{mc.old_name} &rarr; {mc.new_name}"
        elif mc.details:
            detail = mc.details
        rows += f"<tr><td>{name}</td><td>{badge}</td><td>{len(mc.field_changes)}</td><td>{detail}</td></tr>\n"

    field_rows = ""
    for fc in diff.field_changes[:200]:  # cap for large diffs
        badge = f'<span class="badge badge-{fc.change_type.value}">{fc.change_type.value}</span>'
        detail = fc.details or ""
        if fc.change_type.value == "renamed":
            detail = f"{fc.old_name} &rarr; {fc.new_name} (score: {fc.rename_score:.2f})" if fc.rename_score else ""
        field_rows += f"<tr><td>{fc.model}</td><td>{fc.field_name}</td><td>{badge}</td><td>{detail}</td></tr>\n"

    return f"""
<h2>Schema Analysis</h2>
<p>{diff.source_version.value} &rarr; {diff.target_version.value}</p>
<div class="stats">
  <div class="stat"><div class="value">{diff.models_added}</div><div class="label">Models Added</div></div>
  <div class="stat"><div class="value">{diff.models_removed}</div><div class="label">Models Removed</div></div>
  <div class="stat"><div class="value">{diff.models_renamed}</div><div class="label">Models Renamed</div></div>
  <div class="stat"><div class="value">{diff.fields_added}</div><div class="label">Fields Added</div></div>
  <div class="stat"><div class="value">{diff.fields_removed}</div><div class="label">Fields Removed</div></div>
  <div class="stat"><div class="value">{diff.fields_renamed}</div><div class="label">Fields Renamed</div></div>
</div>
<h3>Model Changes</h3>
<table><tr><th>Model</th><th>Change</th><th>Fields Affected</th><th>Details</th></tr>
{rows}</table>
<h3>Field Changes (top 200)</h3>
<table><tr><th>Model</th><th>Field</th><th>Change</th><th>Details</th></tr>
{field_rows}</table>"""


def _render_plan_section(plan: MigrationPlan) -> str:
    rows = ""
    for op in plan.operations:
        destr = "Yes" if op.destructive else ""
        rows += (
            f"<tr><td>{op.id}</td><td>{op.phase.value}</td>"
            f"<td>{op.type.value}</td><td>{op.description}</td>"
            f"<td>{destr}</td></tr>\n"
        )
    return f"""
<h2>Migration Plan</h2>
<p>{plan.source_version.value} &rarr; {plan.target_version.value} &mdash; {plan.total_operations} operations</p>
<div class="stats">
  <div class="stat"><div class="value">{plan.total_operations}</div><div class="label">Total Ops</div></div>
  <div class="stat"><div class="value">{plan.destructive_operations}</div><div class="label">Destructive</div></div>
  <div class="stat"><div class="value">{plan.requires_confirmation}</div><div class="label">Need Confirm</div></div>
</div>
<table><tr><th>ID</th><th>Phase</th><th>Type</th><th>Description</th><th>Destructive</th></tr>
{rows}</table>"""


def _render_execution_section(exe: MigrationExecution) -> str:
    rows = ""
    for r in exe.results:
        status_class = "passed" if r.status.value == "success" else r.status.value
        badge = f'<span class="badge badge-{status_class}">{r.status.value}</span>'
        dur = f"{r.duration_ms:.0f}ms" if r.duration_ms else ""
        err = r.error or ""
        rows += f"<tr><td>{r.operation_id}</td><td>{badge}</td><td>{dur}</td><td>{r.rows_affected or ''}</td><td>{err}</td></tr>\n"
    return f"""
<h2>Execution Results</h2>
<p>Mode: {exe.mode.value} &mdash; Status: {exe.status.value} &mdash; Progress: {exe.progress_pct:.1f}%</p>
<table><tr><th>Operation</th><th>Status</th><th>Duration</th><th>Rows</th><th>Error</th></tr>
{rows}</table>"""


def _render_validation_section(report: ValidationReport) -> str:
    rows = ""
    for c in report.checks:
        badge = f'<span class="badge badge-{c.status.value}">{c.status.value}</span>'
        rows += f"<tr><td>{c.name}</td><td>{badge}</td><td class='severity-{c.severity.value}'>{c.severity.value}</td><td>{c.message}</td></tr>\n"
    return f"""
<h2>Validation Report ({report.phase.value})</h2>
<p>{report.summary()}</p>
<table><tr><th>Check</th><th>Status</th><th>Severity</th><th>Message</th></tr>
{rows}</table>"""
