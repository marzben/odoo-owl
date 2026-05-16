"""Validation engine that orchestrates pre/post migration checks."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from odoo_shift.core.enums import CheckStatus, ValidationPhase
from odoo_shift.core.events import Event, EventBus, EventType
from odoo_shift.core.models import (
    DatabaseSnapshot,
    MigrationPlan,
    ValidationCheck,
    ValidationReport,
)
from odoo_shift.db.connection import DatabaseConnection

from .checks.pre_checks import (
    check_duplicate_xmlids,
    check_foreign_key_integrity,
    check_null_required_fields,
)
from .checks.post_checks import (
    check_constraints_valid,
    check_ir_model_coherence,
    check_row_counts,
    check_xmlids_intact,
)
from .checks.data_integrity import (
    check_not_null_violations,
    check_sequence_consistency,
)
from .checks.odoo_specific import (
    check_admin_access,
    check_base_module_installed,
    check_cron_disabled,
    check_no_pending_upgrades,
)
from .checks.view_checks import (
    check_view_integrity,
    check_broken_field_refs,
)
from .checks.security_checks import (
    check_access_rights_complete,
    check_record_rules_valid,
)
from .checks.menu_checks import (
    check_menu_actions_exist,
    check_orphan_menus,
)

logger = logging.getLogger(__name__)


class ValidationEngine:
    """Runs pre- and post-migration validation checks."""

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self.bus = event_bus or EventBus()

    def run_pre_checks(
        self,
        db: DatabaseConnection,
    ) -> ValidationReport:
        """Run all pre-migration checks."""
        self.bus.emit(Event(
            type=EventType.VALIDATION_STARTED,
            message="Running pre-migration checks",
        ))

        checks: list[ValidationCheck] = []

        # Odoo-specific checks
        checks.append(check_base_module_installed(db))
        checks.append(check_no_pending_upgrades(db))
        checks.append(check_cron_disabled(db))

        # Data integrity
        checks.append(check_duplicate_xmlids(db))
        checks.append(check_null_required_fields(db))
        checks.append(check_foreign_key_integrity(db))

        report = self._build_report(ValidationPhase.PRE, db.dsn, checks)

        self.bus.emit(Event(
            type=EventType.VALIDATION_COMPLETED,
            message=report.summary(),
        ))

        return report

    def run_post_checks(
        self,
        db: DatabaseConnection,
        plan: MigrationPlan | None = None,
        pre_snapshot: DatabaseSnapshot | None = None,
    ) -> ValidationReport:
        """Run all post-migration checks."""
        self.bus.emit(Event(
            type=EventType.VALIDATION_STARTED,
            message="Running post-migration checks",
        ))

        checks: list[ValidationCheck] = []

        # Structural
        checks.append(check_constraints_valid(db))
        checks.append(check_ir_model_coherence(db))

        # Data integrity
        checks.append(check_not_null_violations(db))
        checks.append(check_sequence_consistency(db))
        checks.append(check_row_counts(db, pre_snapshot))
        checks.append(check_xmlids_intact(db, plan))

        # Odoo-specific
        checks.append(check_admin_access(db))

        # View integrity
        checks.append(check_view_integrity(db))
        checks.append(check_broken_field_refs(db))

        # Security completeness
        checks.append(check_access_rights_complete(db))
        checks.append(check_record_rules_valid(db))

        # Menu integrity
        checks.append(check_menu_actions_exist(db))
        checks.append(check_orphan_menus(db))

        report = self._build_report(ValidationPhase.POST, db.dsn, checks)

        self.bus.emit(Event(
            type=EventType.VALIDATION_COMPLETED,
            message=report.summary(),
        ))

        return report

    def _build_report(
        self, phase: ValidationPhase, dsn: str, checks: list[ValidationCheck]
    ) -> ValidationReport:
        return ValidationReport(
            phase=phase,
            database_url=dsn,
            checks=checks,
            total_checks=len(checks),
            passed=sum(1 for c in checks if c.status == CheckStatus.PASSED),
            warnings=sum(1 for c in checks if c.status == CheckStatus.WARNING),
            failures=sum(1 for c in checks if c.status == CheckStatus.FAILED),
            skipped=sum(1 for c in checks if c.status == CheckStatus.SKIPPED),
        )
