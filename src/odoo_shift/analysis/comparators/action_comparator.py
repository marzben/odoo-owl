"""Compare actions between two snapshots."""

from __future__ import annotations

import logging

from odoo_shift.core.models import DatabaseSnapshot, ActionChange

logger = logging.getLogger(__name__)


class ActionComparator:
    """Compare actions by XML ID between source and target snapshots."""

    def compare(self, source: DatabaseSnapshot, target: DatabaseSnapshot) -> list[ActionChange]:
        """Detect action changes: added, removed, model_changed, view_mode_changed."""
        changes: list[ActionChange] = []

        source_actions = {a.xmlid: a for a in source.actions if a.xmlid}
        target_actions = {a.xmlid: a for a in target.actions if a.xmlid}

        source_ids = set(source_actions.keys())
        target_ids = set(target_actions.keys())

        # Added actions
        for xmlid in sorted(target_ids - source_ids):
            ta = target_actions[xmlid]
            changes.append(ActionChange(
                xmlid=xmlid,
                change_type="added",
                details=f"New {ta.type} action: {ta.name} (model: {ta.res_model})",
            ))

        # Removed actions
        for xmlid in sorted(source_ids - target_ids):
            sa = source_actions[xmlid]
            changes.append(ActionChange(
                xmlid=xmlid,
                change_type="removed",
                details=f"Removed {sa.type} action: {sa.name} (model: {sa.res_model})",
            ))

        # Modified actions
        for xmlid in sorted(source_ids & target_ids):
            sa = source_actions[xmlid]
            ta = target_actions[xmlid]

            if sa.res_model != ta.res_model:
                changes.append(ActionChange(
                    xmlid=xmlid,
                    change_type="model_changed",
                    details=f"res_model: {sa.res_model} -> {ta.res_model}",
                ))

            if sa.view_mode != ta.view_mode:
                changes.append(ActionChange(
                    xmlid=xmlid,
                    change_type="view_mode_changed",
                    details=f"view_mode: {sa.view_mode} -> {ta.view_mode}",
                ))

        logger.info("Action comparison: %d changes detected", len(changes))
        return changes
