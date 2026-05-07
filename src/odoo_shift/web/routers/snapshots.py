"""API routes for database snapshots."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, UploadFile, File

from odoo_shift.core.models import DatabaseSnapshot

router = APIRouter()


def _get_workspace():
    from odoo_shift.web.app import workspace_manager
    return workspace_manager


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
    # Get label from metadata sidecar
    label = ""
    meta_path = ws.root / "snapshots" / f"{snapshot_id}.meta.json"
    if meta_path.exists():
        import json as _json
        meta = _json.loads(meta_path.read_text(encoding="utf-8"))
        label = meta.get("label", "")
    return {
        "id": snapshot_id,
        "label": label,
        "version": data.get("version", ""),
        "database_name": data.get("database_name", ""),
        "timestamp": data.get("timestamp", ""),
        "models_count": len(data.get("models", {})),
        "modules_count": len(data.get("modules", {})),
        "tables_count": len(data.get("tables", {})),
    }
