"""Odoo Shift CLI application using Typer + Rich."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from odoo_shift import __version__
from odoo_shift.core.enums import ExecutionMode, OdooVersion, ValidationPhase
from odoo_shift.core.events import Event, EventBus
from odoo_shift.core.exceptions import ShiftError
from odoo_shift.core.models import DatabaseSnapshot, MigrationPlan, SchemaDiff
from odoo_shift.config.settings import load_settings

app = typer.Typer(
    name="oshift",
    help="Odoo Shift - CLI tool for Odoo database migration using schema comparison.",
    add_completion=False,
)
console = Console()


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


def _make_event_bus() -> EventBus:
    """Create an event bus that prints progress to the console."""
    bus = EventBus()

    def _handler(event: Event) -> None:
        if event.message:
            console.print(f"  [dim]{event.message}[/dim]")

    bus.on_all(_handler)
    return bus


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"Odoo Shift v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose output"),
    version: bool = typer.Option(False, "--version", "-V", callback=_version_callback, help="Show version"),
) -> None:
    """Odoo Shift - CLI tool for Odoo database migration."""
    _setup_logging(verbose)


# ──────────────────────────────────────────────
# SNAPSHOT command
# ──────────────────────────────────────────────

@app.command()
def snapshot(
    db_url: str = typer.Argument(..., help="PostgreSQL connection URL"),
    version: str = typer.Option(None, "--version", "-v", help="Odoo version (e.g. 15.0). Auto-detected if omitted."),
    output: Path = typer.Option("snapshot.json", "--output", "-o", help="Output file path"),
) -> None:
    """Capture a complete database snapshot."""
    from odoo_shift.db.connection import DatabaseConnection
    from odoo_shift.analysis.snapshot import capture_snapshot

    console.print(f"[bold]Capturing snapshot from database...[/bold]")
    bus = _make_event_bus()

    odoo_ver = OdooVersion(version) if version else None

    with DatabaseConnection(db_url) as db:
        snap = capture_snapshot(db, version=odoo_ver, event_bus=bus)

    output.write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"[green]Snapshot saved to {output}[/green]")
    console.print(f"  Version: {snap.version.value}")
    console.print(f"  Models: {len(snap.models)}")
    console.print(f"  Tables: {len(snap.tables)}")
    console.print(f"  XML IDs: {len(snap.xmlids)}")


# ──────────────────────────────────────────────
# ANALYZE command
# ──────────────────────────────────────────────

@app.command()
def analyze(
    source_file: Path = typer.Argument(..., help="Source snapshot JSON file"),
    target_file: Path = typer.Argument(..., help="Target snapshot JSON file"),
    source_version: str = typer.Option(None, "--sv", help="Override source version"),
    target_version: str = typer.Option(None, "--tv", help="Override target version"),
    output: Path = typer.Option("analysis.json", "--output", "-o", help="Output file path"),
) -> None:
    """Analyze differences between two snapshots."""
    from odoo_shift.analysis.engine import AnalysisEngine
    from odoo_shift.versioning.registry import VersionRegistry

    console.print("[bold]Analyzing schema differences...[/bold]")

    source = DatabaseSnapshot.model_validate_json(source_file.read_text())
    target = DatabaseSnapshot.model_validate_json(target_file.read_text())

    if source_version:
        source.version = OdooVersion(source_version)
    if target_version:
        target.version = OdooVersion(target_version)

    settings = load_settings()
    bus = _make_event_bus()

    # Load known renames from version registry
    registry = VersionRegistry()
    try:
        known_model_renames = registry.get_aggregated_model_renames(source.version, target.version)
        known_field_renames = registry.get_aggregated_field_renames(source.version, target.version)
    except Exception as exc:
        console.print(f"[yellow]Warning: Could not load version-specific renames: {exc}[/yellow]")
        known_model_renames = {}
        known_field_renames = {}

    engine = AnalysisEngine(
        settings=settings,
        known_model_renames=known_model_renames,
        known_field_renames=known_field_renames,
        event_bus=bus,
    )

    diff = engine.analyze(source, target)

    output.write_text(diff.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"[green]Analysis saved to {output}[/green]")

    # Summary table
    table = Table(title="Analysis Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Count", justify="right")
    table.add_row("Models Added", str(diff.models_added))
    table.add_row("Models Removed", str(diff.models_removed))
    table.add_row("Models Renamed", str(diff.models_renamed))
    table.add_row("Fields Added", str(diff.fields_added))
    table.add_row("Fields Removed", str(diff.fields_removed))
    table.add_row("Fields Renamed", str(diff.fields_renamed))
    table.add_row("Fields Type Changed", str(diff.fields_type_changed))
    table.add_row("[bold]Total Changes[/bold]", f"[bold]{diff.total_changes}[/bold]")
    console.print(table)


# ──────────────────────────────────────────────
# PLAN command
# ──────────────────────────────────────────────

@app.command()
def plan(
    analysis_file: Path = typer.Argument(..., help="Analysis JSON file"),
    output: Path = typer.Option("plan.json", "--output", "-o", help="Output file path"),
    source_snapshot: Optional[Path] = typer.Option(None, "--source-snapshot", "-s", help="Source snapshot (filters SQL views)"),
    interactive: bool = typer.Option(False, "--interactive", "-i", help="Review operations interactively"),
) -> None:
    """Generate a migration plan from an analysis."""
    from odoo_shift.planning.planner import MigrationPlanner

    console.print("[bold]Generating migration plan...[/bold]")
    bus = _make_event_bus()

    diff = SchemaDiff.model_validate_json(analysis_file.read_text())

    # Load source tables to filter out SQL views
    real_tables: set[str] | None = None
    if source_snapshot:
        snap = DatabaseSnapshot.model_validate_json(source_snapshot.read_text())
        real_tables = set(snap.tables.keys()) if isinstance(snap.tables, dict) else None

    planner = MigrationPlanner(event_bus=bus)
    migration_plan = planner.generate_plan(diff, source_tables=real_tables)

    if interactive:
        # Show operations that need confirmation
        confirm_ops = [op for op in migration_plan.operations if op.requires_confirmation]
        if confirm_ops:
            console.print(f"\n[yellow]{len(confirm_ops)} operations require confirmation:[/yellow]")
            for op in confirm_ops:
                console.print(f"\n  [bold]{op.id}[/bold]: {op.description}")
                console.print(f"  SQL: [dim]{op.sql[:200]}...[/dim]" if len(op.sql) > 200 else f"  SQL: [dim]{op.sql}[/dim]")
                if not typer.confirm("  Include this operation?", default=True):
                    migration_plan.operations.remove(op)
                    migration_plan.total_operations -= 1
                    if op.destructive:
                        migration_plan.destructive_operations -= 1
                    migration_plan.requires_confirmation -= 1

    output.write_text(migration_plan.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"[green]Plan saved to {output}[/green]")
    console.print(f"  Total operations: {migration_plan.total_operations}")
    console.print(f"  Destructive: {migration_plan.destructive_operations}")
    console.print(f"  Require confirmation: {migration_plan.requires_confirmation}")


# ──────────────────────────────────────────────
# MIGRATE command
# ──────────────────────────────────────────────

@app.command()
def migrate(
    plan_file: Path = typer.Argument(..., help="Migration plan JSON file"),
    db_url: str = typer.Option(..., "--db", help="Target database URL"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Execute then rollback (no actual changes)"),
    explain: bool = typer.Option(False, "--explain", help="Show SQL without executing"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt"),
    resume: str = typer.Option(None, "--resume", help="Resume from execution ID"),
    on_failure: str = typer.Option("abort", "--on-failure", help="Action on failure: abort, skip"),
    parallel: bool = typer.Option(False, "--parallel", help="Execute independent operations in parallel (LIVE mode only)"),
    max_workers: int = typer.Option(4, "--max-workers", help="Max parallel threads (used with --parallel)"),
    scripts_dir: Optional[Path] = typer.Option(None, "--scripts", help="Directory with custom migration scripts"),
    rpc_url: Optional[str] = typer.Option(None, "--rpc-url", help="Odoo RPC URL (e.g. http://localhost:8069)"),
    rpc_db: Optional[str] = typer.Option(None, "--rpc-db", help="Odoo database name for RPC"),
    rpc_user: str = typer.Option("admin", "--rpc-user", help="Odoo RPC user"),
    rpc_password: str = typer.Option("admin", "--rpc-password", help="Odoo RPC password"),
) -> None:
    """Execute a migration plan against a database."""
    from odoo_shift.db.connection import DatabaseConnection
    from odoo_shift.execution.executor import MigrationExecutor
    from odoo_shift.execution.rpc_bridge import OdooRpcBridge

    migration_plan = MigrationPlan.model_validate_json(plan_file.read_text())
    bus = _make_event_bus()

    mode = ExecutionMode.DRY_RUN if dry_run else ExecutionMode.EXPLAIN if explain else ExecutionMode.LIVE

    if mode == ExecutionMode.LIVE and not yes:
        console.print(f"[bold red]WARNING: About to execute {migration_plan.total_operations} operations on {db_url}[/bold red]")
        console.print(f"  Destructive operations: {migration_plan.destructive_operations}")
        if parallel:
            console.print("  [yellow]Parallel mode: global rollback is NOT available[/yellow]")
        if not typer.confirm("Proceed?", default=False):
            raise typer.Abort()

    # Setup RPC bridge if configured
    rpc_bridge = None
    if rpc_url and rpc_db:
        rpc_bridge = OdooRpcBridge(rpc_url, rpc_db, rpc_user, rpc_password)
        if rpc_bridge.connect():
            console.print(f"[green]RPC connected to {rpc_url} (db={rpc_db})[/green]")
        else:
            console.print("[yellow]RPC connection failed, continuing without RPC[/yellow]")
            rpc_bridge = None

    # Load custom scripts if provided
    if scripts_dir and scripts_dir.exists():
        from odoo_shift.scripts.registry import ScriptRegistry
        script_registry = ScriptRegistry()
        script_registry.discover_from_path(scripts_dir)
        console.print(f"[green]Loaded scripts from {scripts_dir}[/green]")

    console.print(f"[bold]Executing migration (mode: {mode.value}{', parallel' if parallel else ''})...[/bold]")

    with DatabaseConnection(db_url, autocommit=True) as db:
        executor = MigrationExecutor(db, event_bus=bus, rpc_bridge=rpc_bridge)
        execution = executor.execute(
            migration_plan,
            mode=mode,
            resume_execution_id=resume,
            on_failure=on_failure,
            parallel=parallel,
            max_workers=max_workers,
        )

    # Summary
    status_color = "green" if execution.status.value == "completed" else "red"
    console.print(f"\n[{status_color}]Status: {execution.status.value}[/{status_color}]")
    console.print(f"  Completed: {execution.operations_completed}/{execution.operations_total}")
    console.print(f"  Failed: {execution.operations_failed}")
    console.print(f"  Skipped: {execution.operations_skipped}")

    if execution.error:
        console.print(f"  [red]Error: {execution.error}[/red]")


# ──────────────────────────────────────────────
# VALIDATE command
# ──────────────────────────────────────────────

@app.command()
def validate(
    db_url: str = typer.Argument(..., help="Database URL to validate"),
    phase: str = typer.Option("pre", "--phase", "-p", help="Validation phase: pre or post"),
    plan_file: Optional[Path] = typer.Option(None, "--plan", help="Migration plan (for post checks)"),
    pre_snapshot: Optional[Path] = typer.Option(None, "--pre-snapshot", help="Pre-migration snapshot (for post checks)"),
) -> None:
    """Run validation checks on a database."""
    from odoo_shift.db.connection import DatabaseConnection
    from odoo_shift.validation.engine import ValidationEngine

    vphase = ValidationPhase(phase)
    bus = _make_event_bus()

    console.print(f"[bold]Running {vphase.value} validation checks...[/bold]")

    engine = ValidationEngine(event_bus=bus)

    with DatabaseConnection(db_url) as db:
        if vphase == ValidationPhase.PRE:
            report = engine.run_pre_checks(db)
        else:
            p = MigrationPlan.model_validate_json(plan_file.read_text()) if plan_file else None
            snap = DatabaseSnapshot.model_validate_json(pre_snapshot.read_text()) if pre_snapshot else None
            report = engine.run_post_checks(db, plan=p, pre_snapshot=snap)

    # Display results
    table = Table(title=f"Validation Report ({vphase.value})")
    table.add_column("Check", style="cyan")
    table.add_column("Status")
    table.add_column("Severity")
    table.add_column("Message")

    for check in report.checks:
        status_style = {
            "passed": "green",
            "warning": "yellow",
            "failed": "red",
            "skipped": "dim",
        }.get(check.status.value, "")
        table.add_row(
            check.name,
            f"[{status_style}]{check.status.value}[/{status_style}]",
            check.severity.value,
            check.message,
        )

    console.print(table)
    console.print(f"\n{report.summary()}")

    if not report.is_clean:
        raise typer.Exit(code=1)


# ──────────────────────────────────────────────
# REPORT command
# ──────────────────────────────────────────────

@app.command()
def report(
    analysis_file: Optional[Path] = typer.Option(None, "--analysis", "-a", help="Analysis JSON file"),
    plan_file: Optional[Path] = typer.Option(None, "--plan", help="Plan JSON file"),
    fmt: str = typer.Option("html", "--format", "-f", help="Report format: html, json, markdown"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output file path"),
    serve: bool = typer.Option(False, "--serve", help="Open web interface"),
) -> None:
    """Generate or view a migration report."""
    if serve:
        _start_web()
        return

    from odoo_shift.reporting.generator import generate_report

    diff = SchemaDiff.model_validate_json(analysis_file.read_text()) if analysis_file else None
    p = MigrationPlan.model_validate_json(plan_file.read_text()) if plan_file else None

    if output is None:
        ext = {"html": ".html", "json": ".json", "markdown": ".md", "md": ".md"}.get(fmt, ".html")
        output = Path(f"report{ext}")

    content = generate_report(fmt=fmt, output_path=output, analysis=diff, plan=p)
    console.print(f"[green]Report saved to {output}[/green]")


# ──────────────────────────────────────────────
# PIPELINE command
# ──────────────────────────────────────────────

@app.command()
def pipeline(
    source_db: str = typer.Option(..., "--source-db", help="Source database URL"),
    target_db: str = typer.Option(..., "--target-db", help="Target database URL"),
    source_version: str = typer.Option(..., "--source-version", help="Source Odoo version (e.g. 15.0)"),
    target_version: str = typer.Option(..., "--target-version", help="Target Odoo version (e.g. 18.0)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Execute plan in dry-run mode"),
    output_dir: Path = typer.Option(Path("./pipeline_results"), "--output-dir", help="Output directory for artifacts"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt"),
) -> None:
    """Run a complete migration pipeline: snapshot -> analyze -> plan -> execute -> validate."""
    from odoo_shift.db.connection import DatabaseConnection
    from odoo_shift.analysis.snapshot import capture_snapshot
    from odoo_shift.analysis.engine import AnalysisEngine
    from odoo_shift.planning.planner import MigrationPlanner
    from odoo_shift.execution.executor import MigrationExecutor
    from odoo_shift.validation.engine import ValidationEngine
    from odoo_shift.versioning.registry import VersionRegistry
    from odoo_shift.core.models import PipelineResult

    bus = _make_event_bus()
    settings = load_settings()

    src_ver = OdooVersion(source_version)
    tgt_ver = OdooVersion(target_version)

    result = PipelineResult(source_version=src_ver, target_version=tgt_ver)

    output_dir.mkdir(parents=True, exist_ok=True)

    mode = ExecutionMode.DRY_RUN if dry_run else ExecutionMode.LIVE

    if mode == ExecutionMode.LIVE and not yes:
        console.print(f"[bold red]WARNING: Pipeline will execute LIVE migration from {source_version} to {target_version}[/bold red]")
        if not typer.confirm("Proceed?", default=False):
            raise typer.Abort()

    try:
        # Step 1: Snapshot source
        console.print("[bold]Step 1/5: Capturing source database snapshot...[/bold]")
        with DatabaseConnection(source_db) as db:
            source_snap = capture_snapshot(db, version=src_ver, event_bus=bus)
        src_snap_path = output_dir / "snapshot_source.json"
        src_snap_path.write_text(source_snap.model_dump_json(indent=2), encoding="utf-8")
        result.snapshot_source_file = str(src_snap_path)
        console.print(f"  [green]Source snapshot: {src_snap_path}[/green]")

        # Step 2: Snapshot target
        console.print("[bold]Step 2/5: Capturing target database snapshot...[/bold]")
        with DatabaseConnection(target_db) as db:
            target_snap = capture_snapshot(db, version=tgt_ver, event_bus=bus)
        tgt_snap_path = output_dir / "snapshot_target.json"
        tgt_snap_path.write_text(target_snap.model_dump_json(indent=2), encoding="utf-8")
        result.snapshot_target_file = str(tgt_snap_path)
        console.print(f"  [green]Target snapshot: {tgt_snap_path}[/green]")

        # Step 3: Analyze (multi-hop via registry)
        console.print("[bold]Step 3/5: Analyzing schema differences...[/bold]")
        registry = VersionRegistry()
        try:
            known_model_renames = registry.get_aggregated_model_renames(src_ver, tgt_ver)
            known_field_renames = registry.get_aggregated_field_renames(src_ver, tgt_ver)
        except Exception as exc:
            console.print(f"[yellow]Warning: Could not load version-specific renames: {exc}[/yellow]")
            known_model_renames = {}
            known_field_renames = {}

        engine = AnalysisEngine(
            settings=settings,
            known_model_renames=known_model_renames,
            known_field_renames=known_field_renames,
            event_bus=bus,
        )
        diff = engine.analyze(source_snap, target_snap)
        analysis_path = output_dir / "analysis.json"
        analysis_path.write_text(diff.model_dump_json(indent=2), encoding="utf-8")
        result.analysis_file = str(analysis_path)
        console.print(f"  [green]Analysis: {analysis_path} ({diff.total_changes} changes)[/green]")

        # Step 4: Plan + Execute
        console.print("[bold]Step 4/5: Generating and executing migration plan...[/bold]")
        planner = MigrationPlanner(version_registry=registry, event_bus=bus)
        real_tables = set(source_snap.tables.keys()) if isinstance(source_snap.tables, dict) else None
        migration_plan = planner.generate_plan(diff, source_tables=real_tables)
        plan_path = output_dir / "plan.json"
        plan_path.write_text(migration_plan.model_dump_json(indent=2), encoding="utf-8")
        result.plan_file = str(plan_path)
        console.print(f"  [green]Plan: {plan_path} ({migration_plan.total_operations} ops)[/green]")

        console.print(f"  Executing migration (mode: {mode.value})...")
        with DatabaseConnection(target_db, autocommit=True) as db:
            executor = MigrationExecutor(db, event_bus=bus)
            execution = executor.execute(migration_plan, mode=mode)
        result.execution = execution

        status_color = "green" if execution.status.value == "completed" else "red"
        console.print(f"  [{status_color}]Execution: {execution.status.value}[/{status_color}]")
        console.print(f"    Completed: {execution.operations_completed}/{execution.operations_total}")

        # Step 5: Post-migration validation
        console.print("[bold]Step 5/5: Running post-migration validation...[/bold]")
        validator = ValidationEngine(event_bus=bus)
        with DatabaseConnection(target_db) as db:
            report = validator.run_post_checks(db, plan=migration_plan, pre_snapshot=source_snap)
        result.validation = report
        console.print(f"  {report.summary()}")

        result.success = execution.status.value == "completed" and report.is_clean

    except ShiftError as exc:
        result.errors.append(str(exc))
        console.print(f"[red]Pipeline error: {exc}[/red]")
    except Exception as exc:
        result.errors.append(str(exc))
        console.print(f"[red]Unexpected error: {exc}[/red]")
    finally:
        result.completed_at = datetime.now(timezone.utc)

    # Save pipeline result
    result_path = output_dir / "pipeline_result.json"
    result_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")

    # Final summary
    if result.success:
        console.print(f"\n[bold green]Pipeline completed successfully![/bold green]")
    else:
        console.print(f"\n[bold red]Pipeline completed with errors.[/bold red]")
        for err in result.errors:
            console.print(f"  [red]{err}[/red]")

    console.print(f"  Results: {result_path}")

    if not result.success:
        raise typer.Exit(code=1)


# ──────────────────────────────────────────────
# GENERATE-SCRIPTS command
# ──────────────────────────────────────────────

@app.command(name="generate-scripts")
def generate_scripts(
    analysis_file: Path = typer.Argument(..., help="Analysis JSON file"),
    output: Path = typer.Option(Path("./migration_scripts"), "--output", "-o", help="Output directory for generated scripts"),
) -> None:
    """Generate migration script skeletons from an analysis."""
    from odoo_shift.scripts.auto_generator import ScriptAutoGenerator

    console.print("[bold]Generating migration script skeletons...[/bold]")

    diff = SchemaDiff.model_validate_json(analysis_file.read_text())

    generator = ScriptAutoGenerator()
    generated = generator.generate(diff, output)

    if generated:
        console.print(f"[green]Generated {len(generated)} script files in {output}/[/green]")
        for path in generated:
            console.print(f"  {path.name}")
    else:
        console.print("[yellow]No scripts generated (no changes that require scripts)[/yellow]")


# ──────────────────────────────────────────────
# WEB command
# ──────────────────────────────────────────────

@app.command()
def web(
    host: str = typer.Option("127.0.0.1", "--host", help="Host to bind"),
    port: int = typer.Option(8080, "--port", help="Port to bind"),
) -> None:
    """Start the web interface."""
    _start_web(host, port)


def _start_web(host: str = "127.0.0.1", port: int = 8080) -> None:
    import uvicorn
    console.print(f"[bold]Starting Odoo Shift web interface on http://{host}:{port}[/bold]")
    uvicorn.run("odoo_shift.web.app:app", host=host, port=port, reload=False)


# ──────────────────────────────────────────────
# JS-MIGRATE command
# ──────────────────────────────────────────────

@app.command(name="js-migrate")
def js_migrate(
    path: Path = typer.Argument(..., help="Module directory or single JS/XML/SCSS file to migrate"),
    source_version: str = typer.Option(..., "--from", help="Source Odoo version (e.g. 15.0)"),
    target_version: str = typer.Option(..., "--to", help="Target Odoo version (e.g. 18.0)"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output directory (default: <path>_migrated/)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview changes without writing files"),
) -> None:
    """Migrate Odoo JS/OWL frontend code between versions.

    Transforms legacy JavaScript (Widget.extend, odoo.define) to OWL components,
    migrates QWeb templates, SCSS (Bootstrap 4→5), and __manifest__.py assets.
    Supports multi-hop migration (e.g. v12 → v18).
    """
    from odoo_shift.js_migrate.pipeline import JsMigrationPipeline
    from odoo_shift.js_migrate.report import format_report_text

    src_ver = OdooVersion(source_version)
    tgt_ver = OdooVersion(target_version)

    pipeline = JsMigrationPipeline(src_ver, tgt_ver)

    if path.is_file():
        # Single file migration
        console.print(f"[bold]Migrating file: {path.name} ({src_ver.value} → {tgt_ver.value})[/bold]")
        content = path.read_text(encoding="utf-8")
        result = pipeline.migrate_file(str(path), content)

        if dry_run:
            console.print(f"\n[dim]--- Transformed output ({result.confidence:.0%} confidence) ---[/dim]")
            console.print(result.generated_code)
        else:
            out_path = output or path.parent / f"{path.stem}_migrated{path.suffix}"
            out_path.write_text(result.generated_code, encoding="utf-8")
            console.print(f"[green]Written to {out_path}[/green]")

        if result.warnings:
            console.print(f"\n[yellow]Warnings:[/yellow]")
            for w in result.warnings:
                console.print(f"  - {w}")

    elif path.is_dir():
        # Module migration
        console.print(f"[bold]Migrating module: {path.name} ({src_ver.value} → {tgt_ver.value})[/bold]")

        out_dir = output or Path(f"{path}_migrated")
        if not dry_run:
            out_dir.mkdir(parents=True, exist_ok=True)

        report = pipeline.migrate_module(path, out_dir, dry_run=dry_run)

        console.print(format_report_text(report))

        if not dry_run:
            console.print(f"\n[green]Migrated files written to {out_dir}/[/green]")
    else:
        console.print(f"[red]Error: {path} does not exist[/red]")
        raise typer.Exit(code=1)
