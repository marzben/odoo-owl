"""API routes for schema analysis."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse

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


@router.get("/{analysis_id}/full")
async def get_analysis_full(analysis_id: str) -> dict:
    """Get rich computed statistics from an analysis."""
    ws = _get_workspace()
    data = ws.get_analysis_raw(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Analysis not found")

    model_changes = data.get("model_changes", [])
    field_changes = data.get("field_changes", [])
    table_changes = data.get("table_changes", [])

    # --- Counts ---
    model_changes_count = len(model_changes)
    field_changes_count = len(field_changes)
    table_changes_count = len(table_changes)
    total_changes = model_changes_count + field_changes_count + table_changes_count

    # --- Models by change_type and severity ---
    models_by_change_type: Counter = Counter()
    models_by_severity: Counter = Counter()
    model_list = []
    for mc in model_changes:
        ct = mc.get("change_type", "unknown")
        models_by_change_type[ct] += 1
        sev = mc.get("severity", "info")
        models_by_severity[sev] += 1
        model_list.append({
            "model": mc.get("model", ""),
            "change_type": ct,
            "severity": sev,
            "confidence": mc.get("confidence", ""),
            "old_name": mc.get("old_name", ""),
            "new_name": mc.get("new_name", ""),
            "rename_score": mc.get("rename_score"),
            "old_table": mc.get("old_table", ""),
            "new_table": mc.get("new_table", ""),
            "field_changes_count": mc.get("field_changes_count", 0),
            "details": mc.get("details", ""),
        })

    # --- Fields by change_type and severity ---
    fields_by_change_type: Counter = Counter()
    fields_by_severity: Counter = Counter()
    field_list = []
    for fc in field_changes:
        ct = fc.get("change_type", "unknown")
        fields_by_change_type[ct] += 1
        sev = fc.get("severity", "info")
        fields_by_severity[sev] += 1
        field_list.append({
            "model": fc.get("model", ""),
            "field_name": fc.get("field_name", ""),
            "change_type": ct,
            "severity": sev,
            "confidence": fc.get("confidence", ""),
            "old_name": fc.get("old_name", ""),
            "new_name": fc.get("new_name", ""),
            "old_ttype": fc.get("old_ttype", ""),
            "new_ttype": fc.get("new_ttype", ""),
            "details": fc.get("details", ""),
        })

    # --- Tables by change_type ---
    tables_by_change_type: Counter = Counter()
    table_list = []
    for tc in table_changes:
        ct = tc.get("change_type", "unknown")
        tables_by_change_type[ct] += 1
        table_list.append({
            "table_name": tc.get("table_name", ""),
            "change_type": ct,
            "severity": tc.get("severity", "info"),
            "old_name": tc.get("old_name", ""),
            "new_name": tc.get("new_name", ""),
            "column_changes_count": tc.get("column_changes_count", 0),
            "details": tc.get("details", ""),
        })

    return {
        "id": analysis_id,
        "source_version": data.get("source_version", ""),
        "target_version": data.get("target_version", ""),
        "timestamp": data.get("timestamp", ""),

        # Pre-existing stats from JSON
        "models_added": data.get("models_added", 0),
        "models_removed": data.get("models_removed", 0),
        "models_renamed": data.get("models_renamed", 0),
        "fields_added": data.get("fields_added", 0),
        "fields_removed": data.get("fields_removed", 0),
        "fields_renamed": data.get("fields_renamed", 0),
        "fields_type_changed": data.get("fields_type_changed", 0),

        # Computed counts
        "total_changes": total_changes,
        "model_changes_count": model_changes_count,
        "field_changes_count": field_changes_count,
        "table_changes_count": table_changes_count,

        # Distributions
        "models_by_change_type": dict(models_by_change_type),
        "models_by_severity": dict(models_by_severity),
        "fields_by_change_type": dict(fields_by_change_type),
        "fields_by_severity": dict(fields_by_severity),
        "tables_by_change_type": dict(tables_by_change_type),

        # Lists
        "model_changes": model_list,
        "field_changes": field_list,
        "table_changes": table_list,
    }


@router.get("/{analysis_id}/raw")
async def get_analysis_raw(analysis_id: str):
    """Stream the raw analysis JSON file."""
    ws = _get_workspace()
    path = ws.root / "analyses" / f"{analysis_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Analysis not found")
    return FileResponse(
        path=str(path),
        media_type="application/json",
        filename=f"{analysis_id}.json",
    )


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
