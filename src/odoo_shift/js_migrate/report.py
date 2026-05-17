"""Migration report generation and formatting."""

from __future__ import annotations

from .models import JsMigrationReport, JsTransformResult


def format_report_text(report: JsMigrationReport) -> str:
    """Format a migration report as human-readable text."""
    lines: list[str] = []

    lines.append("=" * 60)
    lines.append("JS/OWL MIGRATION REPORT")
    lines.append("=" * 60)
    lines.append(f"Module: {report.module_name}")
    lines.append(f"Migration: {report.source_version.value} → {report.target_version.value}")
    lines.append(f"Total files: {report.total_files}")
    lines.append("")
    lines.append("SUMMARY")
    lines.append("-" * 40)
    lines.append(f"  Auto-migrated (confidence >= 80%): {report.auto_migrated}")
    lines.append(f"  Needs review  (50% <= conf < 80%): {report.needs_review}")
    lines.append(f"  Failed        (confidence < 50%) : {report.failed}")
    lines.append(f"  Success rate: {report.success_rate:.0%}")
    lines.append("")

    if report.results:
        lines.append("FILE DETAILS")
        lines.append("-" * 40)
        for result in report.results:
            status = _confidence_indicator(result.confidence)
            lines.append(f"  {status} {result.source_path} ({result.confidence:.0%})")
            if result.warnings:
                for w in result.warnings[:3]:
                    lines.append(f"      ! {w}")
            if result.review_notes:
                for n in result.review_notes[:2]:
                    lines.append(f"      * {n}")
        lines.append("")

    lines.append("=" * 60)
    return "\n".join(lines)


def format_report_json(report: JsMigrationReport) -> str:
    """Format a migration report as JSON."""
    return report.model_dump_json(indent=2)


def _confidence_indicator(confidence: float) -> str:
    """Return a text indicator for the confidence level."""
    if confidence >= 0.8:
        return "[OK]"
    elif confidence >= 0.5:
        return "[!!]"
    return "[XX]"
