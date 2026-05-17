"""Pydantic models for the JS migration module."""

from __future__ import annotations

from pydantic import BaseModel, Field

from odoo_shift.core.enums import OdooVersion

from .enums import ConfidenceLevel, JsModulePattern, LifecycleMethod, TransformType


class JsFileInfo(BaseModel):
    """Information extracted from parsing a legacy JavaScript file."""

    path: str
    module_name: str = ""
    pattern: JsModulePattern = JsModulePattern.PLAIN_SCRIPT
    parent_class: str = ""
    class_name: str = ""
    dependencies: list[str] = Field(default_factory=list)
    events_hash: dict[str, str] = Field(default_factory=dict)
    custom_events: dict[str, str] = Field(default_factory=dict)
    lifecycle_methods: list[LifecycleMethod] = Field(default_factory=list)
    template_name: str = ""
    has_rpc_calls: bool = False
    uses_do_action: bool = False
    method_bodies: dict[str, str] = Field(default_factory=dict)
    raw_content: str = ""


class QwebFileInfo(BaseModel):
    """Information extracted from parsing a QWeb template file."""

    path: str
    template_names: list[str] = Field(default_factory=list)
    has_t_widget: bool = False
    has_t_raw: bool = False
    has_widget_props: bool = False
    raw_content: str = ""


class ScssFileInfo(BaseModel):
    """Information extracted from parsing a SCSS file."""

    path: str
    bs4_classes: list[str] = Field(default_factory=list)
    raw_content: str = ""


class ManifestInfo(BaseModel):
    """Information extracted from parsing __manifest__.py."""

    path: str
    name: str = ""
    version: str = ""
    assets: dict[str, list[str]] = Field(default_factory=dict)
    has_qweb_key: bool = False
    qweb_files: list[str] = Field(default_factory=list)
    raw_content: str = ""


class JsTransformResult(BaseModel):
    """Result of transforming a single file."""

    source_path: str
    target_path: str = ""
    transform_type: TransformType
    generated_code: str = ""
    confidence: float = 0.0
    needs_manual_review: bool = False
    review_notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @property
    def confidence_level(self) -> ConfidenceLevel:
        if self.confidence >= 0.8:
            return ConfidenceLevel.HIGH
        elif self.confidence >= 0.5:
            return ConfidenceLevel.MEDIUM
        elif self.confidence > 0.0:
            return ConfidenceLevel.LOW
        return ConfidenceLevel.FAILED


class JsMigrationReport(BaseModel):
    """Report for an entire module migration."""

    source_version: OdooVersion
    target_version: OdooVersion
    module_name: str = ""
    total_files: int = 0
    auto_migrated: int = 0
    needs_review: int = 0
    failed: int = 0
    results: list[JsTransformResult] = Field(default_factory=list)

    @property
    def success_rate(self) -> float:
        if self.total_files == 0:
            return 0.0
        return self.auto_migrated / self.total_files
