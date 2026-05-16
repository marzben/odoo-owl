"""API routes for pipeline operations (snapshot, analyze, plan, migrate, validate)."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Request schemas ───────────────────────────────────

class SnapshotRequest(BaseModel):
    db_url: str
    version: str | None = None
    label: str | None = None


class AnalyzeRequest(BaseModel):
    source_snapshot_id: str
    target_snapshot_id: str


class PlanRequest(BaseModel):
    analysis_id: str
    source_snapshot_id: str | None = None


class MigrateRequest(BaseModel):
    plan_id: str
    db_url: str
    mode: str = "dry_run"
    on_failure: str = "abort"


class ValidateRequest(BaseModel):
    db_url: str
    phase: str = "pre"
    plan_id: str | None = None
    pre_snapshot_id: str | None = None


class QuickAnalyzeRequest(BaseModel):
    source_db_url: str
    target_db_url: str
    source_version: str | None = None
    target_version: str | None = None
    source_label: str | None = None
    target_label: str | None = None


# ── Helpers ───────────────────────────────────────────

def _get_workspace():
    from odoo_shift.web.app import workspace_manager
    return workspace_manager


def _get_task_manager():
    from odoo_shift.web.app import task_manager
    return task_manager


# ── Synchronous pipeline functions (run in thread) ────

def _run_snapshot(db_url: str, version: str | None, event_bus, label: str | None = None) -> str:
    from odoo_shift.db.connection import PooledConnectionManager, DatabaseConnection
    from odoo_shift.analysis.snapshot import capture_snapshot
    from odoo_shift.core.enums import OdooVersion

    odoo_ver = OdooVersion(version) if version else None
    pool = PooledConnectionManager.get_pool(db_url)
    with pool.connection() as conn:
        # Wrap pooled connection into a lightweight DatabaseConnection interface
        db = DatabaseConnection(db_url)
        db._conn = conn
        snap = capture_snapshot(db, version=odoo_ver, event_bus=event_bus)

    ws = _get_workspace()
    snap_id = ws.save_snapshot(snap, label=label)
    return snap_id


def _run_analyze(source_id: str, target_id: str, event_bus) -> str:
    from odoo_shift.analysis.engine import AnalysisEngine

    ws = _get_workspace()
    source = ws.get_snapshot(source_id)
    target = ws.get_snapshot(target_id)
    if source is None or target is None:
        raise ValueError("Source or target snapshot not found")

    engine = AnalysisEngine(event_bus=event_bus)
    diff = engine.analyze(source, target)
    analysis_id = ws.save_analysis(diff)
    return analysis_id


def _run_plan(analysis_id: str, source_snapshot_id: str | None, event_bus) -> str:
    from odoo_shift.planning.planner import MigrationPlanner

    ws = _get_workspace()
    diff = ws.get_analysis(analysis_id)
    if diff is None:
        raise ValueError("Analysis not found")

    source_tables: set[str] | None = None
    if source_snapshot_id:
        snap = ws.get_snapshot(source_snapshot_id)
        if snap:
            source_tables = snap.table_names

    planner = MigrationPlanner(event_bus=event_bus)
    plan = planner.generate_plan(diff, source_tables=source_tables)
    plan_id = ws.save_plan(plan)
    return plan_id


def _run_migrate(plan_id: str, db_url: str, mode: str, on_failure: str, event_bus) -> str:
    from odoo_shift.execution.executor import MigrationExecutor
    from odoo_shift.db.connection import PooledConnectionManager, DatabaseConnection
    from odoo_shift.core.enums import ExecutionMode

    ws = _get_workspace()
    plan = ws.get_plan(plan_id)
    if plan is None:
        raise ValueError("Plan not found")

    exec_mode = ExecutionMode(mode)

    pool = PooledConnectionManager.get_pool(db_url)
    with pool.connection() as conn:
        db = DatabaseConnection(db_url, autocommit=True)
        db._conn = conn
        executor = MigrationExecutor(db, event_bus=event_bus)
        execution = executor.execute(plan, mode=exec_mode, on_failure=on_failure)

    exec_id = ws.save_execution(execution)
    return exec_id


def _run_validate(db_url: str, phase: str, plan_id: str | None, pre_snapshot_id: str | None, event_bus) -> str:
    from odoo_shift.validation.engine import ValidationEngine
    from odoo_shift.db.connection import PooledConnectionManager, DatabaseConnection
    from odoo_shift.core.enums import ValidationPhase

    ws = _get_workspace()
    vphase = ValidationPhase(phase)
    engine = ValidationEngine(event_bus=event_bus)

    plan = ws.get_plan(plan_id) if plan_id else None
    pre_snap = ws.get_snapshot(pre_snapshot_id) if pre_snapshot_id else None

    pool = PooledConnectionManager.get_pool(db_url)
    with pool.connection() as conn:
        db = DatabaseConnection(db_url)
        db._conn = conn
        if vphase == ValidationPhase.PRE:
            report = engine.run_pre_checks(db)
        else:
            report = engine.run_post_checks(db, plan=plan, pre_snapshot=pre_snap)

    val_id = ws.save_validation(report)
    return val_id


def _run_quick_analyze(
    source_db_url: str,
    target_db_url: str,
    source_version: str | None,
    target_version: str | None,
    source_label: str | None,
    target_label: str | None,
    event_bus,
) -> str:
    """Chain: snapshot source → snapshot target → analyze."""
    from odoo_shift.db.connection import PooledConnectionManager, DatabaseConnection
    from odoo_shift.analysis.snapshot import capture_snapshot
    from odoo_shift.analysis.engine import AnalysisEngine
    from odoo_shift.core.enums import OdooVersion

    ws = _get_workspace()

    # Step 1: snapshot source
    event_bus.emit("info", "Step 1/3: Capturing source database snapshot...")
    src_ver = OdooVersion(source_version) if source_version else None
    src_pool = PooledConnectionManager.get_pool(source_db_url)
    with src_pool.connection() as conn:
        db = DatabaseConnection(source_db_url)
        db._conn = conn
        source_snap = capture_snapshot(db, version=src_ver, event_bus=event_bus)
    source_id = ws.save_snapshot(source_snap, label=source_label or "Source")
    event_bus.emit("info", f"Source snapshot saved: {source_id}")

    # Step 2: snapshot target
    event_bus.emit("info", "Step 2/3: Capturing target database snapshot...")
    tgt_ver = OdooVersion(target_version) if target_version else None
    tgt_pool = PooledConnectionManager.get_pool(target_db_url)
    with tgt_pool.connection() as conn:
        db = DatabaseConnection(target_db_url)
        db._conn = conn
        target_snap = capture_snapshot(db, version=tgt_ver, event_bus=event_bus)
    target_id = ws.save_snapshot(target_snap, label=target_label or "Target")
    event_bus.emit("info", f"Target snapshot saved: {target_id}")

    # Step 3: analyze
    event_bus.emit("info", "Step 3/3: Analyzing schema differences...")
    engine = AnalysisEngine(event_bus=event_bus)
    diff = engine.analyze(source_snap, target_snap)
    analysis_id = ws.save_analysis(diff)
    event_bus.emit("info", f"Analysis complete: {analysis_id}")

    return analysis_id


# ── Endpoints ─────────────────────────────────────────

@router.post("/snapshot")
async def start_snapshot(req: SnapshotRequest) -> dict:
    tm = _get_task_manager()
    task_info = tm.create_task("snapshot")
    await tm.run_in_background(
        task_info, _run_snapshot, req.db_url, req.version, task_info.bridge.bus, req.label
    )
    return {"task_id": task_info.id}


@router.post("/quick-analyze")
async def start_quick_analyze(req: QuickAnalyzeRequest) -> dict:
    tm = _get_task_manager()
    task_info = tm.create_task("analyze")
    await tm.run_in_background(
        task_info,
        _run_quick_analyze,
        req.source_db_url,
        req.target_db_url,
        req.source_version,
        req.target_version,
        req.source_label,
        req.target_label,
        task_info.bridge.bus,
    )
    return {"task_id": task_info.id}


@router.post("/analyze")
async def start_analyze(req: AnalyzeRequest) -> dict:
    tm = _get_task_manager()
    task_info = tm.create_task("analyze")
    await tm.run_in_background(
        task_info, _run_analyze, req.source_snapshot_id, req.target_snapshot_id, task_info.bridge.bus
    )
    return {"task_id": task_info.id}


@router.post("/plan")
async def start_plan(req: PlanRequest) -> dict:
    tm = _get_task_manager()
    task_info = tm.create_task("plan")
    await tm.run_in_background(
        task_info, _run_plan, req.analysis_id, req.source_snapshot_id, task_info.bridge.bus
    )
    return {"task_id": task_info.id}


@router.post("/migrate")
async def start_migrate(req: MigrateRequest) -> dict:
    tm = _get_task_manager()
    if tm.migration_running:
        raise HTTPException(status_code=409, detail="A migration is already running")
    task_info = tm.create_task("migrate")
    await tm.run_in_background(
        task_info, _run_migrate, req.plan_id, req.db_url, req.mode, req.on_failure, task_info.bridge.bus
    )
    return {"task_id": task_info.id}


@router.post("/validate")
async def start_validate(req: ValidateRequest) -> dict:
    tm = _get_task_manager()
    task_info = tm.create_task("validate")
    await tm.run_in_background(
        task_info, _run_validate, req.db_url, req.phase, req.plan_id, req.pre_snapshot_id, task_info.bridge.bus
    )
    return {"task_id": task_info.id}


@router.get("/{task_id}/stream")
async def stream_task(task_id: str) -> StreamingResponse:
    """Stream task events via Server-Sent Events."""
    tm = _get_task_manager()
    task_info = tm.get_task(task_id)
    if task_info is None:
        raise HTTPException(status_code=404, detail="Task not found")

    async def event_generator():
        bridge = task_info.bridge
        if bridge is None:
            yield f"data: {json.dumps({'type': '__done__', 'message': 'No bridge'})}\n\n"
            return

        while True:
            try:
                msg = await bridge.queue.get()
            except Exception:
                break
            yield f"data: {json.dumps(msg)}\n\n"
            if msg.get("type") == "__done__":
                break

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
    )


@router.get("/")
async def list_operations() -> list[dict[str, Any]]:
    """List all background tasks."""
    return _get_task_manager().list_tasks()
