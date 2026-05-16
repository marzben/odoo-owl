"""Pydantic models used throughout Odoo OWL."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from .enums import (
    ChangeType,
    CheckStatus,
    ExecutionMode,
    ExecutionStatus,
    FieldTtype,
    MatchConfidence,
    MigrationPhase,
    OdooVersion,
    OperationStatus,
    OperationType,
    Severity,
    ValidationPhase,
)


# ──────────────────────────────────────────────
# Snapshot models
# ──────────────────────────────────────────────

class PgColumnInfo(BaseModel):
    """Raw PostgreSQL column information."""

    table_name: str
    column_name: str
    data_type: str
    is_nullable: bool = True
    column_default: str | None = None
    character_maximum_length: int | None = None
    numeric_precision: int | None = None


class PgIndexInfo(BaseModel):
    """PostgreSQL index information."""

    index_name: str
    table_name: str
    columns: list[str] = Field(default_factory=list)
    is_unique: bool = False
    index_definition: str = ""


class PgConstraintInfo(BaseModel):
    """PostgreSQL constraint information."""

    constraint_name: str
    table_name: str
    constraint_type: str  # p=primary, f=foreign, u=unique, c=check
    columns: list[str] = Field(default_factory=list)
    foreign_table: str | None = None
    foreign_columns: list[str] = Field(default_factory=list)
    definition: str = ""


class OdooFieldInfo(BaseModel):
    """Information about an Odoo field from ir.model.fields."""

    id: int = 0
    name: str
    model: str
    ttype: str
    relation: str | None = None
    relation_field: str | None = None
    required: bool = False
    stored: bool = True
    index: bool = False
    readonly: bool = False
    translate: bool = False
    compute: str | None = None
    related: str | None = None
    selection_keys: list[str] = Field(default_factory=list)
    column_name: str | None = None
    column_type: str | None = None
    modules: list[str] = Field(default_factory=list)
    xmlids: list[str] = Field(default_factory=list)


class ViewInfo(BaseModel):
    """Information about an Odoo view (ir.ui.view)."""

    id: int = 0
    name: str = ""
    model: str = ""
    type: str = ""
    priority: int = 16
    xmlid: str = ""
    arch_snippet: str = ""


class OdooModelInfo(BaseModel):
    """Information about an Odoo model from ir.model."""

    id: int = 0
    name: str
    model: str
    table_name: str
    transient: bool = False
    modules: list[str] = Field(default_factory=list)
    fields: dict[str, OdooFieldInfo] = Field(default_factory=dict)
    inherit: list[str] = Field(default_factory=list)
    xmlids: list[str] = Field(default_factory=list)
    views: list[ViewInfo] = Field(default_factory=list)



class XmlIdInfo(BaseModel):
    """Information about an XML ID (ir.model.data record)."""

    module: str
    name: str
    model: str
    res_id: int
    noupdate: bool = False

    @property
    def complete_id(self) -> str:
        return f"{self.module}.{self.name}"


class OdooModuleInfo(BaseModel):
    """Information about an installed Odoo module."""

    name: str
    state: str  # installed, uninstalled, to upgrade, etc.
    latest_version: str | None = None
    author: str | None = None
    category: str | None = None


class DatabaseSnapshot(BaseModel):
    """Snapshot complet d'un schéma de base de données Odoo."""

    version: OdooVersion
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    database_name: str = ""

    # ORM-level info
    models: dict[str, OdooModelInfo] = Field(default_factory=dict)
    modules: dict[str, OdooModuleInfo] = Field(default_factory=dict)
    xmlids: list[XmlIdInfo] = Field(default_factory=list)
    views: list[ViewInfo] = Field(default_factory=list)  # AJOUT : Liste des vues extraites

    # PostgreSQL-level info
    tables: dict[str, list[PgColumnInfo]] = Field(default_factory=dict)
    indexes: list[PgIndexInfo] = Field(default_factory=list)
    constraints: list[PgConstraintInfo] = Field(default_factory=list)

    @property
    def model_names(self) -> set[str]:
        return set(self.models.keys())

    @property
    def table_names(self) -> set[str]:
        return set(self.tables.keys())

    # Utilitaire pour récupérer rapidement les vues d'un modèle spécifique
    def get_views_for_model(self, model_name: str) -> list[ViewInfo]:
        return [v for v in self.views if v.model == model_name]



# ──────────────────────────────────────────────
# Analysis / Diff models
# ──────────────────────────────────────────────

class FieldChange(BaseModel):
    """A change detected in a single field."""

    model: str
    field_name: str
    change_type: ChangeType
    severity: Severity = Severity.INFO
    confidence: MatchConfidence = MatchConfidence.EXACT

    # For renames
    old_name: str | None = None
    new_name: str | None = None
    rename_score: float | None = None

    # For type changes
    old_ttype: str | None = None
    new_ttype: str | None = None
    old_column_type: str | None = None
    new_column_type: str | None = None

    # For other modifications
    old_value: Any = None
    new_value: Any = None
    attribute: str | None = None

    source_field: OdooFieldInfo | None = None
    target_field: OdooFieldInfo | None = None

    details: str = ""


class ModelChange(BaseModel):
    """A change detected at the model level."""

    model: str
    change_type: ChangeType
    severity: Severity = Severity.INFO
    confidence: MatchConfidence = MatchConfidence.EXACT

    old_name: str | None = None
    new_name: str | None = None
    rename_score: float | None = None

    old_table: str | None = None
    new_table: str | None = None

    field_changes: list[FieldChange] = Field(default_factory=list)
    details: str = ""


class TableChange(BaseModel):
    """A change detected at the raw PostgreSQL table level."""

    table_name: str
    change_type: ChangeType
    severity: Severity = Severity.INFO

    old_name: str | None = None
    new_name: str | None = None

    column_changes: list[dict[str, Any]] = Field(default_factory=list)
    details: str = ""


class SchemaDiff(BaseModel):
    """Complete schema diff between source and target snapshots."""

    source_version: OdooVersion
    target_version: OdooVersion
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    model_changes: list[ModelChange] = Field(default_factory=list)
    field_changes: list[FieldChange] = Field(default_factory=list)
    table_changes: list[TableChange] = Field(default_factory=list)

    # Summary stats
    models_added: int = 0
    models_removed: int = 0
    models_renamed: int = 0
    fields_added: int = 0
    fields_removed: int = 0
    fields_renamed: int = 0
    fields_type_changed: int = 0

    @property
    def total_changes(self) -> int:
        return (
            len(self.model_changes)
            + len(self.field_changes)
            + len(self.table_changes)
        )


# ──────────────────────────────────────────────
# Migration plan models
# ──────────────────────────────────────────────

class MigrationOperation(BaseModel):
    """A single migration operation with SQL and rollback."""

    id: str
    type: OperationType
    phase: MigrationPhase
    description: str
    severity: Severity = Severity.INFO

    sql: str
    rollback_sql: str | None = None

    # Dependencies (operation IDs)
    depends_on: list[str] = Field(default_factory=list)

    # Context
    model: str | None = None
    field: str | None = None
    table: str | None = None
    column: str | None = None

    # Flags
    destructive: bool = False
    requires_confirmation: bool = False
    estimated_rows: int | None = None

    metadata: dict[str, Any] = Field(default_factory=dict)


class MigrationPlan(BaseModel):
    """Complete migration plan with ordered operations."""

    id: str = ""
    source_version: OdooVersion
    target_version: OdooVersion
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    operations: list[MigrationOperation] = Field(default_factory=list)
    execution_order: list[str] = Field(default_factory=list)
    parallel_groups: list[list[str]] = Field(default_factory=list)

    # Stats
    total_operations: int = 0
    destructive_operations: int = 0
    requires_confirmation: int = 0

    # Source analysis
    analysis_id: str | None = None

    metadata: dict[str, Any] = Field(default_factory=dict)

    def operations_by_phase(self) -> dict[MigrationPhase, list[MigrationOperation]]:
        by_phase: dict[MigrationPhase, list[MigrationOperation]] = {}
        for op in self.operations:
            by_phase.setdefault(op.phase, []).append(op)
        return by_phase


# ──────────────────────────────────────────────
# Execution models
# ──────────────────────────────────────────────

class OperationResult(BaseModel):
    """Result of executing a single operation."""

    operation_id: str
    status: OperationStatus
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_ms: float | None = None
    rows_affected: int | None = None
    error: str | None = None
    sql_executed: str | None = None
    retries: int = 0


class MigrationExecution(BaseModel):
    """Record of a migration execution."""

    id: str = ""
    plan_id: str = ""
    mode: ExecutionMode = ExecutionMode.DRY_RUN
    status: ExecutionStatus = ExecutionStatus.PENDING
    started_at: datetime | None = None
    completed_at: datetime | None = None

    database_url: str = ""
    results: list[OperationResult] = Field(default_factory=list)

    operations_total: int = 0
    operations_completed: int = 0
    operations_failed: int = 0
    operations_skipped: int = 0

    error: str | None = None

    @property
    def progress_pct(self) -> float:
        if self.operations_total == 0:
            return 0.0
        return (self.operations_completed / self.operations_total) * 100


# ──────────────────────────────────────────────
# Validation models
# ──────────────────────────────────────────────

class ValidationCheck(BaseModel):
    """Result of a single validation check."""

    name: str
    description: str
    phase: ValidationPhase
    status: CheckStatus = CheckStatus.PASSED
    severity: Severity = Severity.INFO
    message: str = ""
    details: list[str] = Field(default_factory=list)
    affected_tables: list[str] = Field(default_factory=list)
    affected_models: list[str] = Field(default_factory=list)


class ValidationReport(BaseModel):
    """Complete validation report."""

    phase: ValidationPhase
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    database_url: str = ""

    checks: list[ValidationCheck] = Field(default_factory=list)

    total_checks: int = 0
    passed: int = 0
    warnings: int = 0
    failures: int = 0
    skipped: int = 0

    @property
    def is_clean(self) -> bool:
        return self.failures == 0

    def summary(self) -> str:
        return (
            f"{self.phase.value}: {self.passed} passed, "
            f"{self.warnings} warnings, {self.failures} failed, "
            f"{self.skipped} skipped"
        )


# ──────────────────────────────────────────────
# Pipeline models
# ──────────────────────────────────────────────

class PipelineResult(BaseModel):
    """Result of a full multi-hop pipeline execution."""

    source_version: OdooVersion
    target_version: OdooVersion
    started_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    completed_at: datetime | None = None
    success: bool = False

    snapshot_source_file: str = ""
    snapshot_target_file: str = ""
    analysis_file: str = ""
    plan_file: str = ""
    execution: MigrationExecution | None = None
    validation: ValidationReport | None = None

    errors: list[str] = Field(default_factory=list)
