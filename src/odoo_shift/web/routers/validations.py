"""API routes for validation reports."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter()


def _get_workspace():
    from odoo_shift.web.app import workspace_manager
    return workspace_manager


@router.get("/")
async def list_validations() -> list[dict]:
    """List all validation reports."""
    return _get_workspace().list_validations()


@router.get("/{validation_id}")
async def get_validation(validation_id: str) -> dict:
    """Get a specific validation report."""
    data = _get_workspace().get_validation_raw(validation_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Validation not found")
    checks = data.get("checks", [])
    return {
        "id": validation_id,
        "phase": data.get("phase", ""),
        "timestamp": data.get("timestamp", ""),
        "database_url": data.get("database_url", ""),
        "total_checks": len(checks),
        "passed": sum(1 for c in checks if c.get("status") == "passed"),
        "warnings": sum(1 for c in checks if c.get("status") == "warning"),
        "failures": sum(1 for c in checks if c.get("status") == "failed"),
        "checks": checks,
    }
