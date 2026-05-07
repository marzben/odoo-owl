"""API routes for schema analysis."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile, File

from odoo_shift.core.models import SchemaDiff

router = APIRouter()


def _get_workspace():
    from odoo_shift.web.app import workspace_manager
    return workspace_manager


@router.get("/")
async def list_analyses() -> list[dict]:
    """List all loaded analyses."""
    return _get_workspace().list_analyses()


@router.post("/upload")
async def upload_analysis(file: UploadFile = File(...)) -> dict:
    """Upload an analysis JSON file."""
    content = await file.read()
    try:
        data = json.loads(content)
        diff = SchemaDiff.model_validate(data)
        ws = _get_workspace()
        analysis_id = ws.save_analysis(diff)
        return {"id": analysis_id, "total_changes": diff.total_changes}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{analysis_id}")
async def get_analysis(analysis_id: str) -> dict:
    """Get a specific analysis."""
    data = _get_workspace().get_analysis_raw(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return {
        "id": analysis_id,
        "source_version": data.get("source_version", ""),
        "target_version": data.get("target_version", ""),
        "total_changes": len(data.get("model_changes", []))
        + len(data.get("field_changes", []))
        + len(data.get("table_changes", [])),
        "data": data,
    }


@router.get("/{analysis_id}/models")
async def get_model_changes(analysis_id: str) -> list:
    """Get model changes for an analysis."""
    data = _get_workspace().get_analysis_raw(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return data.get("model_changes", [])


@router.get("/{analysis_id}/fields")
async def get_field_changes(
    analysis_id: str, model: str | None = None
) -> list:
    """Get field changes, optionally filtered by model."""
    data = _get_workspace().get_analysis_raw(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    changes = data.get("field_changes", [])
    if model:
        changes = [c for c in changes if c.get("model") == model]
    return changes
