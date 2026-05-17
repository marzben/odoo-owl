"""FastAPI router for JS migration endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, UploadFile, File, Form
from pydantic import BaseModel

from odoo_shift.core.enums import OdooVersion
from odoo_shift.js_migrate.pipeline import JsMigrationPipeline
from odoo_shift.js_migrate.parsing.js_parser import parse_js_file
from odoo_shift.js_migrate.models import JsTransformResult

router = APIRouter()


class ParseRequest(BaseModel):
    content: str
    filename: str = "input.js"


class ParseResponse(BaseModel):
    module_name: str
    pattern: str
    parent_class: str
    class_name: str
    dependencies: list[str]
    events: dict[str, str]
    lifecycle_methods: list[str]
    template_name: str
    has_rpc: bool
    uses_do_action: bool


class TransformRequest(BaseModel):
    content: str
    filename: str = "input.js"
    source_version: str = "15.0"
    target_version: str = "16.0"


class TransformResponse(BaseModel):
    generated_code: str
    confidence: float
    needs_manual_review: bool
    warnings: list[str]
    review_notes: list[str]


class MigrateModuleResponse(BaseModel):
    module_name: str
    source_version: str
    target_version: str
    total_files: int
    auto_migrated: int
    needs_review: int
    failed: int
    success_rate: float
    results: list[dict]


@router.post("/parse", response_model=ParseResponse)
async def parse_file(request: ParseRequest) -> ParseResponse:
    """Parse a JavaScript file and return detected patterns."""
    info = parse_js_file(request.filename, request.content)
    return ParseResponse(
        module_name=info.module_name,
        pattern=info.pattern.value,
        parent_class=info.parent_class,
        class_name=info.class_name,
        dependencies=info.dependencies,
        events=info.events_hash,
        lifecycle_methods=[m.value for m in info.lifecycle_methods],
        template_name=info.template_name,
        has_rpc=info.has_rpc_calls,
        uses_do_action=info.uses_do_action,
    )


@router.post("/transform", response_model=TransformResponse)
async def transform_file(request: TransformRequest) -> TransformResponse:
    """Transform a file from source to target version."""
    src_ver = OdooVersion(request.source_version)
    tgt_ver = OdooVersion(request.target_version)

    pipeline = JsMigrationPipeline(src_ver, tgt_ver)
    result = pipeline.migrate_file(request.filename, request.content)

    return TransformResponse(
        generated_code=result.generated_code,
        confidence=result.confidence,
        needs_manual_review=result.needs_manual_review,
        warnings=result.warnings,
        review_notes=result.review_notes,
    )


@router.post("/migrate-module", response_model=MigrateModuleResponse)
async def migrate_module(
    source_version: str = Form("15.0"),
    target_version: str = Form("18.0"),
    module_zip: UploadFile = File(...),
) -> MigrateModuleResponse:
    """Migrate a complete module from an uploaded zip file."""
    import tempfile
    import zipfile

    src_ver = OdooVersion(source_version)
    tgt_ver = OdooVersion(target_version)

    # Extract zip to temp directory
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        zip_path = tmp_path / "module.zip"

        # Write uploaded file
        content = await module_zip.read()
        zip_path.write_bytes(content)

        # Extract
        extract_dir = tmp_path / "extracted"
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        # Find the module root (first directory with __manifest__.py)
        module_root = _find_module_root(extract_dir)
        if not module_root:
            module_root = extract_dir

        # Run pipeline
        pipeline = JsMigrationPipeline(src_ver, tgt_ver)
        report = pipeline.migrate_module(module_root, dry_run=True)

    return MigrateModuleResponse(
        module_name=report.module_name,
        source_version=report.source_version.value,
        target_version=report.target_version.value,
        total_files=report.total_files,
        auto_migrated=report.auto_migrated,
        needs_review=report.needs_review,
        failed=report.failed,
        success_rate=report.success_rate,
        results=[
            {
                "source_path": r.source_path,
                "transform_type": r.transform_type.value,
                "confidence": r.confidence,
                "needs_review": r.needs_manual_review,
                "warnings": r.warnings,
            }
            for r in report.results
        ],
    )


def _find_module_root(path: Path) -> Path | None:
    """Find the module root directory (contains __manifest__.py)."""
    for manifest in path.rglob("__manifest__.py"):
        return manifest.parent
    return None
