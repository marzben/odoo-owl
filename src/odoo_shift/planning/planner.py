"""Migration plan generator.

Phases (ordered):
1. PRE_VALIDATION
2. SCHEMA_MIGRATION (table renames > column renames > type changes > adds > creates)
3. DATA_MIGRATION (moves, transforms, translations, xmlids)
4. POST_MIGRATION (constraints, indexes, cleanup, VACUUM)
5. POST_VALIDATION
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict

from odoo_shift.core.enums import (
    ChangeType,
    MigrationPhase,
    OperationType,
    Severity,
)
from odoo_shift.core.events import Event, EventBus, EventType
from odoo_shift.core.models import (
    MigrationOperation,
    MigrationPlan,
    SchemaDiff,
)
from odoo_shift.utils.naming import model_to_table
from odoo_shift.versioning.registry import VersionRegistry
from odoo_shift.scripts.registry import ScriptRegistry
from odoo_shift.scripts.base_script import BaseMigrationScript

from .conflict_resolver import ConflictResolver
from .dependency_graph import DependencyGraph
from .operations import (
    operations_for_field_added,
    operations_for_field_removed,
    operations_for_field_rename,
    operations_for_model_rename,
    operations_for_type_change,
)
from . import sql_generator as sql

logger = logging.getLogger(__name__)


class MigrationPlanner:
    """Generates a complete migration plan from a SchemaDiff.

    Orchestrates:
    1. Convert schema changes to operations
    2. Add version-specific operations from handlers
    3. Build dependency graph
    4. Resolve conflicts
    5. Compute execution order via topological sort
    """

    def __init__(
        self,
        version_registry: VersionRegistry | None = None,
        event_bus: EventBus | None = None,
        script_registry: ScriptRegistry | None = None,
    ) -> None:
        self.registry = version_registry or VersionRegistry()
        self.bus = event_bus or EventBus()
        self.conflict_resolver = ConflictResolver()
        self.script_registry = script_registry or ScriptRegistry()

    def generate_plan(
        self, diff: SchemaDiff, source_tables: set[str] | None = None
    ) -> MigrationPlan:
        """Generate a migration plan from a schema diff.

        Args:
            diff: The schema diff to plan from.
            source_tables: Optional set of real table names in the source database.
                           Used to filter out operations on SQL views or non-existent tables.
        """
        self.bus.emit(Event(
            type=EventType.PLANNING_STARTED,
            message=f"Planning migration {diff.source_version.value} -> {diff.target_version.value}",
        ))

        all_ops: list[MigrationOperation] = []

        # Minimum score for a model rename to be trusted.
        # score=0 means it comes from known_renames (version handlers) → always trust.
        # score >= 0.80 means strong heuristic match → trust.
        # score < 0.80 means weak match → skip (likely false positive).
        MIN_RENAME_SCORE = 0.80

        # Build sets of tables that exist/will exist in source after renames
        # If source_tables was provided (real DB tables), use it as the base
        known_real_tables: set[str] = source_tables or set()
        available_tables: set[str] = set()
        renamed_table_map: dict[str, str] = {}  # new_table -> rename_op_id (filled later)

        # Filter trusted model renames
        trusted_renames: list = []
        for mc in diff.model_changes:
            if mc.change_type == ChangeType.RENAMED:
                score = mc.rename_score or 0
                # score=0 → known_rename (from version handler), always trusted
                if score == 0 or score >= MIN_RENAME_SCORE:
                    trusted_renames.append(mc)
                    old_t = mc.old_table or model_to_table(mc.old_name or "")
                    new_t = mc.new_table or model_to_table(mc.new_name or "")
                    available_tables.add(old_t)
                    available_tables.add(new_t)  # Will exist after rename
                else:
                    logger.info(
                        "Skipping low-confidence model rename: %s -> %s (score: %.3f)",
                        mc.old_name, mc.new_name, score,
                    )
            elif mc.change_type == ChangeType.REMOVED:
                old_t = mc.old_table or model_to_table(mc.model)
                available_tables.add(old_t)

        # Tables for models that have field changes but weren't added/removed/renamed
        renamed_new_models = {mc.new_name for mc in trusted_renames}
        changed_models = {mc.model for mc in diff.model_changes}
        for fc in diff.field_changes:
            table = model_to_table(fc.model)
            if fc.model not in changed_models and fc.model not in renamed_new_models:
                available_tables.add(table)
            elif fc.model in renamed_new_models:
                available_tables.add(table)

        # If we have real source tables, intersect to exclude SQL views
        if known_real_tables:
            available_tables = available_tables & known_real_tables
            # But re-add tables that will exist after renames
            for mc in trusted_renames:
                old_t = mc.old_table or model_to_table(mc.old_name or "")
                new_t = mc.new_table or model_to_table(mc.new_name or "")
                if old_t in known_real_tables:
                    available_tables.add(old_t)
                    available_tables.add(new_t)

        # 1. Generate operations from trusted model renames
        for mc in trusted_renames:
            ops = operations_for_model_rename(mc)
            all_ops.extend(ops)
            # Track rename ops for dependency linking
            new_t = mc.new_table or model_to_table(mc.new_name or "")
            for op in ops:
                if op.type == OperationType.RENAME_TABLE:
                    renamed_table_map[new_t] = op.id

        # 2. Generate operations from field changes
        # Skip field ops for tables that don't exist and won't be created by rename
        for fc in diff.field_changes:
            table = model_to_table(fc.model)
            if table not in available_tables:
                logger.debug("Skipping field op for non-existent table %s", table)
                continue
            if fc.change_type == ChangeType.RENAMED:
                ops = operations_for_field_rename(fc)
                # Add rename table dependency if needed
                if table in renamed_table_map:
                    for op in ops:
                        if renamed_table_map[table] not in op.depends_on:
                            op.depends_on.append(renamed_table_map[table])
                all_ops.extend(ops)
            elif fc.change_type == ChangeType.ADDED:
                ops = operations_for_field_added(fc)
                if table in renamed_table_map:
                    for op in ops:
                        if renamed_table_map[table] not in op.depends_on:
                            op.depends_on.append(renamed_table_map[table])
                all_ops.extend(ops)
            elif fc.change_type == ChangeType.REMOVED:
                ops = operations_for_field_removed(fc)
                if table in renamed_table_map:
                    for op in ops:
                        if renamed_table_map[table] not in op.depends_on:
                            op.depends_on.append(renamed_table_map[table])
                all_ops.extend(ops)
            elif fc.change_type == ChangeType.TYPE_CHANGED:
                ops = operations_for_type_change(fc)
                if table in renamed_table_map:
                    for op in ops:
                        if renamed_table_map[table] not in op.depends_on:
                            op.depends_on.append(renamed_table_map[table])
                all_ops.extend(ops)

        # 3. Add version-specific operations from handlers
        try:
            version_ops = self.registry.get_all_operations(
                diff.source_version, diff.target_version
            )
            all_ops.extend(version_ops)
        except Exception as exc:
            logger.warning("Could not load version-specific operations: %s", exc)

        # 4. Add migration script operations from registry
        self.script_registry.discover_builtins()
        scripts = self.script_registry.get_scripts(diff.source_version, diff.target_version)
        for script in scripts:
            # Check each phase method for non-default implementation
            for phase_name, mig_phase in [
                ("pre_migrate", MigrationPhase.PRE_VALIDATION),
                ("migrate", MigrationPhase.DATA_MIGRATION),
                ("post_migrate", MigrationPhase.POST_MIGRATION),
                ("end_migrate", MigrationPhase.POST_VALIDATION),
            ]:
                method = getattr(script, phase_name, None)
                if method and method.__func__ is not getattr(BaseMigrationScript, phase_name):
                    all_ops.append(MigrationOperation(
                        id=f"script_{script.module}_{phase_name}",
                        type=OperationType.PYTHON_SCRIPT,
                        phase=mig_phase,
                        description=f"Script {phase_name}: {script.module}",
                        severity=Severity.INFO,
                        sql="",
                        metadata={
                            "script_class": type(script),
                            "phase": phase_name,
                            "source_version": diff.source_version,
                            "target_version": diff.target_version,
                        },
                    ))

        # 4b. Add recompute operations for changed stored computed fields
        for change in diff.computed_field_changes:
            if change.needs_recompute:
                all_ops.append(MigrationOperation(
                    id=f"recompute_{change.model.replace('.', '_')}_{change.field}",
                    type=OperationType.RECOMPUTE_FIELD,
                    phase=MigrationPhase.POST_MIGRATION,
                    description=f"Recompute {change.model}.{change.field}",
                    severity=Severity.INFO,
                    sql=f"-- Recompute {change.model}.{change.field} via RPC or SQL",
                    model=change.model,
                    field=change.field,
                ))

        # 4c. Add security update operations
        for change in diff.security_changes:
            if change.change_type == "added":
                all_ops.append(MigrationOperation(
                    id=f"security_{change.model.replace('.', '_')}_{change.xmlid or 'new'}",
                    type=OperationType.UPDATE_SECURITY,
                    phase=MigrationPhase.POST_MIGRATION,
                    description=f"Security update: {change.details}",
                    severity=Severity.INFO,
                    sql=f"-- Security: {change.details}",
                    model=change.model,
                ))

        # 5. Add post-migration cleanup operations
        renamed_tables = set()
        for op in all_ops:
            if op.type == OperationType.RENAME_TABLE and op.table:
                renamed_tables.add(op.table)

        for table in sorted(renamed_tables):
            all_ops.append(MigrationOperation(
                id=f"vacuum_{table}",
                type=OperationType.VACUUM,
                phase=MigrationPhase.POST_MIGRATION,
                description=f"VACUUM ANALYZE {table}",
                severity=Severity.INFO,
                sql=sql.sql_vacuum(table),
                table=table,
            ))

        # 6. Resolve conflicts
        warnings = self.conflict_resolver.check_conflicts(all_ops)
        for w in warnings:
            logger.warning("Conflict: %s", w)
        all_ops = self.conflict_resolver.resolve(all_ops)

        # 7. Add phase-based dependencies
        all_ops = self._add_phase_dependencies(all_ops)

        # 8. Build dependency graph and compute execution order
        graph = DependencyGraph()
        for op in all_ops:
            graph.add_operation(op)

        execution_order = graph.get_execution_order()
        parallel_groups = graph.get_parallel_groups()

        # 9. Build plan
        plan = MigrationPlan(
            id=str(uuid.uuid4())[:8],
            source_version=diff.source_version,
            target_version=diff.target_version,
            operations=all_ops,
            execution_order=execution_order,
            parallel_groups=parallel_groups,
            total_operations=len(all_ops),
            destructive_operations=sum(1 for op in all_ops if op.destructive),
            requires_confirmation=sum(1 for op in all_ops if op.requires_confirmation),
        )

        self.bus.emit(Event(
            type=EventType.PLANNING_COMPLETED,
            message=f"Plan generated: {plan.total_operations} operations",
            data={"total": plan.total_operations, "destructive": plan.destructive_operations},
        ))

        return plan

    def _add_phase_dependencies(
        self, ops: list[MigrationOperation]
    ) -> list[MigrationOperation]:
        """Add implicit dependencies based on phase ordering.

        Operations in later phases depend on the last operation of the previous phase.
        Within SCHEMA_MIGRATION, ordering is: table renames > column renames > type changes > adds.
        """
        phase_order = [
            MigrationPhase.PRE_VALIDATION,
            MigrationPhase.SCHEMA_MIGRATION,
            MigrationPhase.DATA_MIGRATION,
            MigrationPhase.POST_MIGRATION,
            MigrationPhase.POST_VALIDATION,
        ]

        by_phase: dict[MigrationPhase, list[MigrationOperation]] = defaultdict(list)
        for op in ops:
            by_phase[op.phase].append(op)

        # Within schema migration, order by operation type priority
        schema_priority = {
            OperationType.RENAME_TABLE: 0,
            OperationType.RENAME_COLUMN: 1,
            OperationType.ALTER_COLUMN_TYPE: 2,
            OperationType.ADD_COLUMN: 3,
            OperationType.CREATE_TABLE: 4,
            OperationType.DROP_COLUMN: 5,
            OperationType.DROP_TABLE: 6,
        }

        schema_ops = by_phase.get(MigrationPhase.SCHEMA_MIGRATION, [])
        if schema_ops:
            schema_ops.sort(key=lambda o: schema_priority.get(o.type, 99))

        # Add cross-phase dependencies
        prev_phase_last: str | None = None
        for phase in phase_order:
            phase_ops = by_phase.get(phase, [])
            if not phase_ops:
                continue
            if prev_phase_last:
                # First op of this phase depends on last op of previous phase
                first_op = phase_ops[0]
                if prev_phase_last not in first_op.depends_on:
                    first_op.depends_on.append(prev_phase_last)
            prev_phase_last = phase_ops[-1].id

        return ops
