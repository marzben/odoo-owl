"""API routes for migration plans."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, UploadFile, File

from odoo_shift.core.models import MigrationPlan

router = APIRouter()


def _get_workspace():
    from odoo_shift.web.app import workspace_manager
    return workspace_manager


@router.get("/")
async def list_plans() -> list[dict]:
    """List all loaded plans."""
    return _get_workspace().list_plans()


@router.post("/upload")
async def upload_plan(file: UploadFile = File(...)) -> dict:
    """Upload a plan JSON file."""
    content = await file.read()
    try:
        data = json.loads(content)
        plan = MigrationPlan.model_validate(data)
        ws = _get_workspace()
        plan_id = ws.save_plan(plan)
        return {"id": plan_id, "total_operations": plan.total_operations}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{plan_id}")
async def get_plan(plan_id: str) -> dict:
    """Get a specific plan."""
    data = _get_workspace().get_plan_raw(plan_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return {
        "id": plan_id,
        "source_version": data.get("source_version", ""),
        "target_version": data.get("target_version", ""),
        "total_operations": len(data.get("operations", [])),
        "destructive_operations": sum(
            1 for op in data.get("operations", []) if op.get("destructive")
        ),
        "data": data,
    }


@router.get("/{plan_id}/operations")
async def get_operations(plan_id: str, phase: str | None = None) -> list:
    """Get operations for a plan, optionally filtered by phase."""
    data = _get_workspace().get_plan_raw(plan_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    ops = data.get("operations", [])
    if phase:
        ops = [o for o in ops if o.get("phase") == phase]
    return ops
