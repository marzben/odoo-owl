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


class MenuInfo(BaseModel):
    """Information about an Odoo menu (ir.ui.menu)."""

    id: int
    name: str
    parent_id: int | None = None
    action_type: str | None = None
    action_id: int | None = None
    sequence: int = 10
    group_ids: list[int] = Field(default_factory=list)
    xmlid: str | None = None


class ActionInfo(BaseModel):
    """Information about an Odoo action."""

    id: int
    name: str
    type: str  # act_window, server, report
    res_model: str | None = None
    view_mode: str | None = None
    domain: str | None = None
    context: str | None = None
    xmlid: str | None = None


class SecurityRule(BaseModel):
    """Information about an access right or record rule."""

    id: int
    name: str
    model: str
    group_xmlid: str | None = None
    perm_read: bool = False
    perm_write: bool = False
    perm_create: bool = False
    perm_unlink: bool = False
    domain_force: str | None = None
    global_rule: bool = False


class SelectionOption(BaseModel):
    """A single selection field option."""

    field_model: str
    field_name: str
    value: str
    label: str
    sequence: int = 0


class ComputedFieldInfo(BaseModel):
    """Information about a computed field and its dependencies."""

    model: str
    field: str
    compute: str | None = None
    depends: list[str] = Field(default_factory=list)
    related: str | None = None
    store: bool = False
    readonly: bool = False


class CronInfo(BaseModel):
    """Information about a scheduled action (ir.cron)."""

    id: int
    name: str
    model: str
    code: str | None = None
    interval_type: str = "months"
    interval_number: int = 1
    active: bool = True
    xmlid: str | None = None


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
    views: list[ViewInfo] = Field(default_factory=list)

    # Enriched ORM-level info
    menus: list[MenuInfo] = Field(default_factory=list)
    actions: list[ActionInfo] = Field(default_factory=list)
    security_rules: list[SecurityRule] = Field(default_factory=list)
    access_rights: list[SecurityRule] = Field(default_factory=list)
    selection_options: list[SelectionOption] = Field(default_factory=list)
    computed_fields: list[ComputedFieldInfo] = Field(default_factory=list)
    crons: list[CronInfo] = Field(default_factory=list)
    translations: dict[str, dict] = Field(default_factory=dict)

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


class MenuChange(BaseModel):
    """A change detected in menus."""

    xmlid: str | None = None
    change_type: str  # added, removed, moved, action_changed, groups_changed
    old_value: dict | None = None
    new_value: dict | None = None


class ActionChange(BaseModel):
    """A change detected in actions."""

    xmlid: str | None = None
    change_type: str  # added, removed, model_changed, view_mode_changed
    details: str = ""


class SecurityChange(BaseModel):
    """A change detected in security rules or access rights."""

    xmlid: str | None = None
    model: str
    change_type: str  # added, removed, permission_changed, domain_changed
    details: str = ""
    severity: str = "info"


class ViewChange(BaseModel):
    """A change detected in views."""

    xmlid: str | None = None
    model: str
    change_type: str  # field_added, field_removed, attr_changed, xpath_broken
    details: str = ""


class SelectionChange(BaseModel):
    """A change detected in selection field options."""

    model: str
    field: str
    change_type: str  # option_added, option_removed, option_renamed
    old_value: str | None = None
    new_value: str | None = None


class ComputedFieldChange(BaseModel):
    """A change detected in computed fields."""

    model: str
    field: str
    change_type: str  # depends_changed, store_changed, compute_changed
    needs_recompute: bool = False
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

    # Extended changes
    menu_changes: list[MenuChange] = Field(default_factory=list)
    action_changes: list[ActionChange] = Field(default_factory=list)
    security_changes: list[SecurityChange] = Field(default_factory=list)
    view_changes: list[ViewChange] = Field(default_factory=list)
    selection_changes: list[SelectionChange] = Field(default_factory=list)
    computed_field_changes: list[ComputedFieldChange] = Field(default_factory=list)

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
            + len(self.menu_changes)
            + len(self.action_changes)
            + len(self.security_changes)
            + len(self.view_changes)
            + len(self.selection_changes)
            + len(self.computed_field_changes)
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
