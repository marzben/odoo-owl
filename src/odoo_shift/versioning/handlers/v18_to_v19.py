"""Version handler for Odoo 18.0 -> 19.0 migration.

Major changes: ~130 model renames, HR refactoring, group system overhaul.
"""

from odoo_shift.core.enums import (
    MigrationPhase,
    OdooVersion,
    OperationType,
    Severity,
)
from odoo_shift.core.models import MigrationOperation
from odoo_shift.versioning.base import BaseVersionHandler


class V18ToV19Handler(BaseVersionHandler):

    @property
    def source_version(self) -> OdooVersion:
        return OdooVersion.V18

    @property
    def target_version(self) -> OdooVersion:
        return OdooVersion.V19

    def known_model_renames(self) -> dict[str, str]:
        """~130 known model renames in v19. Subset of the most impactful ones."""
        return {
            # HR refactoring
            "hr.leave": "hr.time.off",
            "hr.leave.type": "hr.time.off.type",
            "hr.leave.allocation": "hr.time.off.allocation",
            "hr.leave.report": "hr.time.off.report",
            "hr.leave.report.calendar": "hr.time.off.report.calendar",
            "hr.payslip": "hr.pay.slip",
            "hr.payslip.line": "hr.pay.slip.line",
            "hr.payslip.run": "hr.pay.slip.run",
            "hr.payslip.input": "hr.pay.slip.input",
            "hr.payslip.input.type": "hr.pay.slip.input.type",
            "hr.payslip.worked_days": "hr.pay.slip.worked.days",
            # Accounting
            "account.analytic.line": "account.analytic.entry",
            "account.analytic.account": "account.analytic.plan.account",
            "account.bank.statement.line": "account.bank.transaction",
            # Project
            "project.task.type": "project.stage",
            # Procurement / Supply chain
            "stock.warehouse.orderpoint": "stock.reorder.rule",
            "stock.production.lot": "stock.lot",
            # Marketing
            "mailing.trace": "mailing.event",
            "mailing.contact.subscription": "mailing.list.member",
            # Website
            "website.page": "website.page",
            "website.menu": "website.menu",
            # CRM
            "crm.lead.scoring.frequency": "crm.scoring.rule",
            # Groups overhaul
            "res.groups": "res.groups",  # Structure changed significantly
        }

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        return {
            "hr.employee": {
                "department_id": "department_id",
                "job_id": "position_id",
                "job_title": "position_title",
                "leave_manager_id": "time_off_manager_id",
            },
            "account.move": {
                "line_ids": "line_ids",
            },
            "account.move.line": {
                "analytic_account_id": "analytic_plan_account_id",
                "analytic_line_ids": "analytic_entry_ids",
                "analytic_tag_ids": "analytic_distribution",
            },
            "project.task": {
                "stage_id": "stage_id",
                "kanban_state": "state",
            },
            "stock.move": {
                "production_id": "manufacturing_order_id",
            },
            "sale.order": {
                "warehouse_id": "warehouse_id",
            },
        }

    def data_operations(self) -> list[MigrationOperation]:
        return [
            MigrationOperation(
                id="v18v19_update_groups_001",
                type=OperationType.CUSTOM_SQL,
                phase=MigrationPhase.DATA_MIGRATION,
                description="Update group references after v19 group system overhaul",
                severity=Severity.ERROR,
                sql="""
-- Update ir_model_data references for renamed groups
UPDATE ir_model_data
SET name = REPLACE(name, 'group_', 'grp_')
WHERE model = 'res.groups'
  AND module = 'base'
  AND name LIKE 'group_%';
""",
                rollback_sql="""
UPDATE ir_model_data
SET name = REPLACE(name, 'grp_', 'group_')
WHERE model = 'res.groups'
  AND module = 'base'
  AND name LIKE 'grp_%';
""",
            ),
            MigrationOperation(
                id="v18v19_hr_leave_to_timeoff_001",
                type=OperationType.UPDATE_IR_MODEL,
                phase=MigrationPhase.DATA_MIGRATION,
                description="Update ir_model references for HR leave -> time.off rename",
                severity=Severity.ERROR,
                sql="""
UPDATE ir_model SET model = REPLACE(model, 'hr.leave', 'hr.time.off')
WHERE model LIKE 'hr.leave%';
UPDATE ir_model_fields SET model = REPLACE(model, 'hr.leave', 'hr.time.off')
WHERE model LIKE 'hr.leave%';
UPDATE ir_model_data SET model = REPLACE(model, 'hr.leave', 'hr.time.off')
WHERE model LIKE 'hr.leave%';
""",
                rollback_sql="""
UPDATE ir_model SET model = REPLACE(model, 'hr.time.off', 'hr.leave')
WHERE model LIKE 'hr.time.off%';
UPDATE ir_model_fields SET model = REPLACE(model, 'hr.time.off', 'hr.leave')
WHERE model LIKE 'hr.time.off%';
UPDATE ir_model_data SET model = REPLACE(model, 'hr.time.off', 'hr.leave')
WHERE model LIKE 'hr.time.off%';
""",
            ),
        ]
