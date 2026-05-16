"""Compare menus between two snapshots."""

from __future__ import annotations

import logging

from odoo_shift.core.models import DatabaseSnapshot, MenuChange

logger = logging.getLogger(__name__)


class MenuComparator:
    """Compare menus by XML ID between source and target snapshots."""

    def compare(self, source: DatabaseSnapshot, target: DatabaseSnapshot) -> list[MenuChange]:
        """Detect menu changes: added, removed, moved, action_changed, groups_changed."""
        changes: list[MenuChange] = []

        # Index menus by xmlid
        source_menus = {m.xmlid: m for m in source.menus if m.xmlid}
        target_menus = {m.xmlid: m for m in target.menus if m.xmlid}

        source_ids = set(source_menus.keys())
        target_ids = set(target_menus.keys())

        # Added menus
        for xmlid in sorted(target_ids - source_ids):
            tm = target_menus[xmlid]
            changes.append(MenuChange(
                xmlid=xmlid,
                change_type="added",
                new_value={"name": tm.name, "parent_id": tm.parent_id, "sequence": tm.sequence},
            ))

        # Removed menus
        for xmlid in sorted(source_ids - target_ids):
            sm = source_menus[xmlid]
            changes.append(MenuChange(
                xmlid=xmlid,
                change_type="removed",
                old_value={"name": sm.name, "parent_id": sm.parent_id, "sequence": sm.sequence},
            ))

        # Modified menus
        for xmlid in sorted(source_ids & target_ids):
            sm = source_menus[xmlid]
            tm = target_menus[xmlid]

            # Parent changed (moved)
            if sm.parent_id != tm.parent_id:
                changes.append(MenuChange(
                    xmlid=xmlid,
                    change_type="moved",
                    old_value={"parent_id": sm.parent_id},
                    new_value={"parent_id": tm.parent_id},
                ))

            # Action changed
            if sm.action_type != tm.action_type or sm.action_id != tm.action_id:
                changes.append(MenuChange(
                    xmlid=xmlid,
                    change_type="action_changed",
                    old_value={"action_type": sm.action_type, "action_id": sm.action_id},
                    new_value={"action_type": tm.action_type, "action_id": tm.action_id},
                ))

            # Groups changed
            if sorted(sm.group_ids) != sorted(tm.group_ids):
                changes.append(MenuChange(
                    xmlid=xmlid,
                    change_type="groups_changed",
                    old_value={"group_ids": sm.group_ids},
                    new_value={"group_ids": tm.group_ids},
                ))

        logger.info("Menu comparison: %d changes detected", len(changes))
        return changes
