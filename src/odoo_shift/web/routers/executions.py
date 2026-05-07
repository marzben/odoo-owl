"""API routes for migration executions."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

router = APIRouter()


def _get_workspace():
    from odoo_shift.web.app import workspace_manager
    return workspace_manager


@router.get("/")
async def list_executions() -> list[dict]:
    """List all executions."""
    return _get_workspace().list_executions()


@router.get("/{execution_id}")
async def get_execution(execution_id: str) -> dict:
    """Get execution details."""
    data = _get_workspace().get_execution_raw(execution_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Execution not found")
    return {
        "id": execution_id,
        "plan_id": data.get("plan_id", ""),
        "mode": data.get("mode", ""),
        "status": data.get("status", ""),
        "progress_pct": data.get("progress_pct", 0),
        "data": data,
    }


@router.get("/{execution_id}/logs")
async def get_execution_logs(execution_id: str) -> list[str]:
    """Get execution logs (placeholder for backward compat)."""
    return []


@router.get("/{execution_id}/stream")
async def stream_execution_logs(execution_id: str) -> StreamingResponse:
    """Stream execution logs via Server-Sent Events."""

    async def event_generator():
        # Check if execution exists
        data = _get_workspace().get_execution_raw(execution_id)
        if data is None:
            yield f"data: {json.dumps({'error': 'Execution not found'})}\n\n"
            return

        status = data.get("status", "")
        if status in ("completed", "failed", "rolled_back"):
            yield f"data: {json.dumps({'status': 'done'})}\n\n"
            return

        # Poll for updates
        for _ in range(600):  # max 5 minutes
            data = _get_workspace().get_execution_raw(execution_id)
            if data and data.get("status") in ("completed", "failed", "rolled_back"):
                yield f"data: {json.dumps({'status': 'done'})}\n\n"
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
    )
