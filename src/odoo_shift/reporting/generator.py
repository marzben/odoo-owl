"""Report generation engine."""

from __future__ import annotations

from pathlib import Path

from odoo_shift.core.models import MigrationExecution, MigrationPlan, SchemaDiff, ValidationReport

from .formats.html import render_html_report
from .formats.json import render_json_report
from .formats.markdown import render_markdown_report


_RENDERERS = {
    "html": render_html_report,
    "json": render_json_report,
    "markdown": render_markdown_report,
    "md": render_markdown_report,
}


def generate_report(
    *,
    fmt: str = "html",
    output_path: Path | None = None,
    analysis: SchemaDiff | None = None,
    plan: MigrationPlan | None = None,
    execution: MigrationExecution | None = None,
    validation: ValidationReport | None = None,
) -> str:
    """Generate a migration report in the specified format.

    Returns the rendered report content as a string.
    """
    renderer = _RENDERERS.get(fmt)
    if renderer is None:
        raise ValueError(f"Unknown report format: {fmt!r}. Available: {list(_RENDERERS)}")

    content = renderer(
        analysis=analysis,
        plan=plan,
        execution=execution,
        validation=validation,
    )

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")

    return content
