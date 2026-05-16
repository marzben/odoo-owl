"""Persistence layer using JSON files in oshift_workspace/."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from odoo_shift.core.models import (
    DatabaseSnapshot,
    MigrationExecution,
    MigrationPlan,
    SchemaDiff,
    ValidationReport,
)

logger = logging.getLogger(__name__)

ARTIFACT_DIRS = ("snapshots", "analyses", "plans", "executions", "validations", "scripts")


def _read_json_cached(path: Path) -> dict[str, Any] | None:
    """Read and parse a JSON file with mtime-based caching."""
    if not path.exists():
        return None
    return _read_json_with_mtime(str(path), path.stat().st_mtime_ns)


@lru_cache(maxsize=64)
def _read_json_with_mtime(path_str: str, _mtime_ns: int) -> dict[str, Any]:
    """LRU-cached JSON read; cache is invalidated when mtime changes."""
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def _generate_id(prefix: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    short_uuid = uuid.uuid4().hex[:6]
    return f"{prefix}_{ts}_{short_uuid}"


class WorkspaceManager:
    """Manages JSON file persistence in a workspace directory."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def initialize(self) -> None:
        """Create workspace directory structure."""
        self.root.mkdir(parents=True, exist_ok=True)
        for subdir in ARTIFACT_DIRS:
            (self.root / subdir).mkdir(exist_ok=True)
        logger.info("Workspace initialized at %s", self.root)

    # ── Snapshots ─────────────────────────────────────────

    def save_snapshot(self, snapshot: DatabaseSnapshot, snapshot_id: str | None = None, label: str | None = None) -> str:
        snap_id = snapshot_id or _generate_id("snap")
        path = self.root / "snapshots" / f"{snap_id}.json"
        path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
        if label:
            meta_path = self.root / "snapshots" / f"{snap_id}.meta.json"
            meta_path.write_text(json.dumps({"label": label}), encoding="utf-8")
        return snap_id

    def list_snapshots(self) -> list[dict[str, Any]]:
        results = []
        snap_dir = self.root / "snapshots"
        for p in sorted(snap_dir.glob("*.json")):
            if p.name.endswith(".meta.json"):
                continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                label = ""
                meta_path = snap_dir / f"{p.stem}.meta.json"
                if meta_path.exists():
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    label = meta.get("label", "")
                results.append({
                    "id": p.stem,
                    "label": label,
                    "version": data.get("version", ""),
                    "database_name": data.get("database_name", ""),
                    "timestamp": data.get("timestamp", ""),
                })
            except Exception:
                logger.warning("Skipping invalid snapshot file: %s", p.name)
        return results

    def get_snapshot(self, snapshot_id: str) -> DatabaseSnapshot | None:
        path = self.root / "snapshots" / f"{snapshot_id}.json"
        if not path.exists():
            return None
        return DatabaseSnapshot.model_validate_json(path.read_text(encoding="utf-8"))

    def get_snapshot_raw(self, snapshot_id: str) -> dict[str, Any] | None:
        path = self.root / "snapshots" / f"{snapshot_id}.json"
        return _read_json_cached(path)

    # ── Analyses ──────────────────────────────────────────

    def save_analysis(self, diff: SchemaDiff, analysis_id: str | None = None) -> str:
        aid = analysis_id or _generate_id("analysis")
        path = self.root / "analyses" / f"{aid}.json"
        path.write_text(diff.model_dump_json(indent=2), encoding="utf-8")
        return aid

    def save_analysis_raw(self, data: dict[str, Any], analysis_id: str | None = None) -> str:
        aid = analysis_id or _generate_id("analysis")
        path = self.root / "analyses" / f"{aid}.json"
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return aid

    def list_analyses(self) -> list[dict[str, Any]]:
        results = []
        for p in sorted((self.root / "analyses").glob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                total = (
                    len(data.get("model_changes", []))
                    + len(data.get("field_changes", []))
                    + len(data.get("table_changes", []))
                    + len(data.get("menu_changes", []))
                    + len(data.get("action_changes", []))
                    + len(data.get("security_changes", []))
                    + len(data.get("view_changes", []))
                    + len(data.get("selection_changes", []))
                    + len(data.get("computed_field_changes", []))
                )
                results.append({
                    "id": p.stem,
                    "source_version": data.get("source_version", ""),
                    "target_version": data.get("target_version", ""),
                    "total_changes": total,
                    "timestamp": data.get("timestamp", ""),
                })
            except Exception:
                logger.warning("Skipping invalid analysis file: %s", p.name)
        return results

    def get_analysis(self, analysis_id: str) -> SchemaDiff | None:
        path = self.root / "analyses" / f"{analysis_id}.json"
        if not path.exists():
            return None
        return SchemaDiff.model_validate_json(path.read_text(encoding="utf-8"))

    def get_analysis_raw(self, analysis_id: str) -> dict[str, Any] | None:
        path = self.root / "analyses" / f"{analysis_id}.json"
        return _read_json_cached(path)

    # ── Plans ─────────────────────────────────────────────

    def save_plan(self, plan: MigrationPlan, plan_id: str | None = None) -> str:
        pid = plan_id or plan.id or _generate_id("plan")
        path = self.root / "plans" / f"{pid}.json"
        path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        return pid

    def save_plan_raw(self, data: dict[str, Any], plan_id: str | None = None) -> str:
        pid = plan_id or data.get("id") or _generate_id("plan")
        path = self.root / "plans" / f"{pid}.json"
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return pid

    def list_plans(self) -> list[dict[str, Any]]:
        results = []
        for p in sorted((self.root / "plans").glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                results.append({
                    "id": p.stem,
                    "source_version": data.get("source_version", ""),
                    "target_version": data.get("target_version", ""),
                    "total_operations": len(data.get("operations", [])),
                    "destructive_operations": sum(
                        1 for op in data.get("operations", []) if op.get("destructive")
                    ),
                    "created_at": datetime.fromtimestamp(
                        p.stat().st_mtime, tz=timezone.utc
                    ).isoformat(),
                })
            except Exception:
                logger.warning("Skipping invalid plan file: %s", p.name)
        return results

    def get_plan(self, plan_id: str) -> MigrationPlan | None:
        path = self.root / "plans" / f"{plan_id}.json"
        if not path.exists():
            return None
        return MigrationPlan.model_validate_json(path.read_text(encoding="utf-8"))

    def get_plan_raw(self, plan_id: str) -> dict[str, Any] | None:
        path = self.root / "plans" / f"{plan_id}.json"
        return _read_json_cached(path)

    # ── Executions ────────────────────────────────────────

    def save_execution(self, execution: MigrationExecution, execution_id: str | None = None) -> str:
        eid = execution_id or execution.id or _generate_id("exec")
        path = self.root / "executions" / f"{eid}.json"
        path.write_text(execution.model_dump_json(indent=2), encoding="utf-8")
        return eid

    def save_execution_raw(self, data: dict[str, Any], execution_id: str | None = None) -> str:
        eid = execution_id or data.get("id") or _generate_id("exec")
        path = self.root / "executions" / f"{eid}.json"
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return eid

    def list_executions(self) -> list[dict[str, Any]]:
        results = []
        for p in sorted((self.root / "executions").glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                total = data.get("operations_total", 0)
                completed = data.get("operations_completed", 0)
                results.append({
                    "id": p.stem,
                    "plan_id": data.get("plan_id", ""),
                    "mode": data.get("mode", ""),
                    "status": data.get("status", ""),
                    "progress_pct": round((completed / total * 100) if total > 0 else 0, 1),
                })
            except Exception:
                logger.warning("Skipping invalid execution file: %s", p.name)
        return results

    def get_execution(self, execution_id: str) -> MigrationExecution | None:
        path = self.root / "executions" / f"{execution_id}.json"
        if not path.exists():
            return None
        return MigrationExecution.model_validate_json(path.read_text(encoding="utf-8"))

    def get_execution_raw(self, execution_id: str) -> dict[str, Any] | None:
        path = self.root / "executions" / f"{execution_id}.json"
        return _read_json_cached(path)

    # ── Validations ───────────────────────────────────────

    def save_validation(self, report: ValidationReport, validation_id: str | None = None) -> str:
        vid = validation_id or _generate_id("val")
        path = self.root / "validations" / f"{vid}.json"
        path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return vid

    def list_validations(self) -> list[dict[str, Any]]:
        results = []
        for p in sorted((self.root / "validations").glob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                results.append({
                    "id": p.stem,
                    "phase": data.get("phase", ""),
                    "timestamp": data.get("timestamp", ""),
                    "total_checks": len(data.get("checks", [])),
                    "passed": sum(1 for c in data.get("checks", []) if c.get("status") == "passed"),
                    "failures": sum(1 for c in data.get("checks", []) if c.get("status") == "failed"),
                })
            except Exception:
                logger.warning("Skipping invalid validation file: %s", p.name)
        return results

    def get_validation(self, validation_id: str) -> ValidationReport | None:
        path = self.root / "validations" / f"{validation_id}.json"
        if not path.exists():
            return None
        return ValidationReport.model_validate_json(path.read_text(encoding="utf-8"))

    def get_validation_raw(self, validation_id: str) -> dict[str, Any] | None:
        path = self.root / "validations" / f"{validation_id}.json"
        return _read_json_cached(path)
