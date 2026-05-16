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
    total = data.get("operations_total", 0)
    completed = data.get("operations_completed", 0)
    progress_pct = (completed / total * 100) if total > 0 else 0

    return {
        "id": execution_id,
        "plan_id": data.get("plan_id", ""),
        "mode": data.get("mode", ""),
        "status": data.get("status", ""),
        "progress_pct": round(progress_pct, 1),
        "error": data.get("error", ""),
        "operations_total": total,
        "operations_completed": completed,
        "operations_failed": data.get("operations_failed", 0),
        "operations_skipped": data.get("operations_skipped", 0),
        "started_at": data.get("started_at", ""),
        "completed_at": data.get("completed_at", ""),
        "results": data.get("results", []),
        "data": data,
    }


@router.get("/{execution_id}/logs")
async def get_execution_logs(execution_id: str) -> list[str]:
    """Get execution logs from operation results."""
    data = _get_workspace().get_execution_raw(execution_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Execution not found")
    logs: list[str] = []
    for r in data.get("results", []):
        status = r.get("status", "")
        op_id = r.get("operation_id", "")
        retries = r.get("retries", 0)
        retry_tag = f" (retried {retries}x)" if retries > 0 else ""
        if status == "success":
            rows = r.get("rows_affected")
            duration = r.get("duration_ms")
            msg = f"[OK] {op_id}{retry_tag}"
            if rows is not None:
                msg += f" ({rows} rows)"
            if duration is not None:
                msg += f" [{duration:.0f}ms]"
            logs.append(msg)
        elif status == "failed":
            logs.append(f"[FAILED] {op_id}{retry_tag}: {r.get('error', 'unknown error')}")
            sql = r.get("sql_executed", "")
            if sql:
                logs.append(f"  SQL: {sql[:500]}")
        elif status == "skipped":
            logs.append(f"[SKIP] {op_id}")
    if data.get("error"):
        logs.append(f"[ERROR] {data['error']}")
    return logs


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

        # Poll for updates and stream progress
        last_completed = 0
        for _ in range(600):  # max 5 minutes
            data = _get_workspace().get_execution_raw(execution_id)
            if data is None:
                break

            completed = data.get("operations_completed", 0)
            total = data.get("operations_total", 0)
            current_status = data.get("status", "")

            # Send progress update when operations complete
            if completed > last_completed:
                progress_pct = round((completed / total * 100) if total > 0 else 0, 1)
                yield f"data: {json.dumps({'progress': progress_pct, 'completed': completed, 'total': total})}\n\n"
                last_completed = completed

            if current_status in ("completed", "failed", "rolled_back"):
                yield f"data: {json.dumps({'status': 'done', 'final_status': current_status})}\n\n"
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
