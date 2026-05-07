"""API routes for database snapshots."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse

from odoo_shift.core.models import DatabaseSnapshot

router = APIRouter()

_STANDARD_AUTHORS = {"odoo", "odoo s.a.", "odoo sa", "openerp", "openerp s.a.", "openerp sa"}


def _get_workspace():
    from odoo_shift.web.app import workspace_manager
    return workspace_manager


def _get_label(ws, snapshot_id: str) -> str:
    meta_path = ws.root / "snapshots" / f"{snapshot_id}.meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return meta.get("label", "")
    return ""


def _is_standard_module(author: str | None) -> bool:
    if not author:
        return False
    return any(std in author.lower() for std in _STANDARD_AUTHORS)


@router.get("/")
async def list_snapshots() -> list[dict]:
    """List all snapshots."""
    return _get_workspace().list_snapshots()


@router.post("/upload")
async def upload_snapshot(file: UploadFile = File(...)) -> dict:
    """Upload a snapshot JSON file."""
    content = await file.read()
    try:
        data = json.loads(content)
        snap = DatabaseSnapshot.model_validate(data)
        ws = _get_workspace()
        snap_id = ws.save_snapshot(snap)
        return {"id": snap_id, "version": snap.version.value, "database_name": snap.database_name}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{snapshot_id}")
async def get_snapshot(snapshot_id: str) -> dict:
    """Get a specific snapshot summary."""
    data = _get_workspace().get_snapshot_raw(snapshot_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    ws = _get_workspace()
    return {
        "id": snapshot_id,
        "label": _get_label(ws, snapshot_id),
        "version": data.get("version", ""),
        "database_name": data.get("database_name", ""),
        "timestamp": data.get("timestamp", ""),
        "models_count": len(data.get("models", {})),
        "modules_count": len(data.get("modules", {})),
        "tables_count": len(data.get("tables", {})),
    }


@router.get("/{snapshot_id}/full")
async def get_snapshot_full(snapshot_id: str) -> dict:
    """Get rich computed statistics from a snapshot."""
    ws = _get_workspace()
    data = ws.get_snapshot_raw(snapshot_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    models = data.get("models", {})
    modules = data.get("modules", {})
    tables = data.get("tables", {})
    views = data.get("views", [])
    indexes = data.get("indexes", [])
    constraints = data.get("constraints", [])
    xmlids = data.get("xmlids", [])

    # --- Modules: custom vs standard ---
    modules_custom = []
    modules_standard = []
    modules_installed = 0
    for name, mod in modules.items():
        entry = {
            "name": name,
            "state": mod.get("state", ""),
            "version": mod.get("latest_version", ""),
            "author": mod.get("author", ""),
            "category": mod.get("category", ""),
        }
        if mod.get("state") == "installed":
            modules_installed += 1
        if _is_standard_module(mod.get("author")):
            modules_standard.append(entry)
        else:
            modules_custom.append(entry)

    # --- Fields aggregation ---
    fields_count = 0
    fields_computed = 0
    fields_related = 0
    fields_required = 0
    fields_by_type: Counter = Counter()
    for model_data in models.values():
        for field_data in model_data.get("fields", {}).values():
            fields_count += 1
            ttype = field_data.get("ttype", "unknown")
            fields_by_type[ttype] += 1
            if field_data.get("compute"):
                fields_computed += 1
            if field_data.get("related"):
                fields_related += 1
            if field_data.get("required"):
                fields_required += 1

    # --- Models details ---
    models_transient = 0
    models_with_inherit = 0
    models_list = []
    for model_name, model_data in models.items():
        inherit = model_data.get("inherit", [])
        model_views = model_data.get("views", [])
        is_transient = model_data.get("transient", False)
        if is_transient:
            models_transient += 1
        if inherit:
            models_with_inherit += 1
        models_list.append({
            "model": model_data.get("model", model_name),
            "name": model_data.get("name", ""),
            "table_name": model_data.get("table_name", ""),
            "transient": is_transient,
            "fields_count": len(model_data.get("fields", {})),
            "views_count": len(model_views),
            "inherit": inherit,
            "modules": model_data.get("modules", []),
        })

    # --- Views ---
    views_by_type: Counter = Counter()
    views_inherited_count = 0
    views_list = []
    for v in views:
        vtype = v.get("type", "other")
        views_by_type[vtype] += 1
        if v.get("priority", 16) > 16:
            views_inherited_count += 1
        views_list.append({
            "name": v.get("name", ""),
            "model": v.get("model", ""),
            "type": vtype,
            "priority": v.get("priority", 16),
            "xmlid": v.get("xmlid", ""),
        })

    # --- Constraints ---
    fk_count = sum(1 for c in constraints if c.get("constraint_type") == "f")
    unique_count = sum(1 for c in constraints if c.get("constraint_type") == "u")
    check_count = sum(1 for c in constraints if c.get("constraint_type") == "c")

    return {
        "id": snapshot_id,
        "label": _get_label(ws, snapshot_id),
        "version": data.get("version", ""),
        "database_name": data.get("database_name", ""),
        "timestamp": data.get("timestamp", ""),
        # Counts
        "models_count": len(models),
        "modules_count": len(modules),
        "tables_count": len(tables),
        "fields_count": fields_count,
        "views_count": len(views),
        "indexes_count": len(indexes),
        "constraints_count": len(constraints),
        "xmlids_count": len(xmlids),
        # Modules
        "modules_installed": modules_installed,
        "modules_custom": sorted(modules_custom, key=lambda m: m["name"]),
        "modules_standard": sorted(modules_standard, key=lambda m: m["name"]),
        # Models
        "models_transient": models_transient,
        "models_with_inherit": models_with_inherit,
        "models_list": sorted(models_list, key=lambda m: m["model"]),
        # Fields
        "fields_computed": fields_computed,
        "fields_related": fields_related,
        "fields_required": fields_required,
        "fields_by_type": dict(fields_by_type.most_common()),
        # Views
        "views_by_type": dict(views_by_type.most_common()),
        "views_inherited_count": views_inherited_count,
        "views_list": views_list,
        # PG Schema
        "fk_count": fk_count,
        "unique_count": unique_count,
        "check_count": check_count,
    }


@router.get("/{snapshot_id}/raw")
async def get_snapshot_raw(snapshot_id: str):
    """Stream the raw snapshot JSON file."""
    ws = _get_workspace()
    path = ws.root / "snapshots" / f"{snapshot_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(
        path=str(path),
        media_type="application/json",
        filename=f"{snapshot_id}.json",
    )
