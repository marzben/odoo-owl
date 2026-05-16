"""Extract Odoo menu definitions from ir_ui_menu."""

from __future__ import annotations

import logging
from typing import Any

from odoo_shift.core.models import MenuInfo
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

GET_MENUS = """
SELECT
    m.id,
    m.name,
    m.parent_id,
    m.action,
    m.sequence,
    m.web_icon,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_ui_menu m
LEFT JOIN ir_model_data d
    ON d.model = 'ir.ui.menu' AND d.res_id = m.id
ORDER BY m.sequence, m.id
"""

GET_MENU_GROUPS = """
SELECT
    menu_id,
    gid AS group_id
FROM ir_ui_menu_group_rel
"""


def _resolve_translated(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), fallback)
    return str(value)


class MenuExtractor:
    """Extract menu definitions from ir_ui_menu."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> list[MenuInfo]:
        """Extract all menus with their groups."""
        logger.info("Extracting menus from ir_ui_menu...")

        rows = self.db.execute(GET_MENUS)

        # Load group relations
        group_map: dict[int, list[int]] = {}
        try:
            group_rows = self.db.execute(GET_MENU_GROUPS)
            for gr in group_rows:
                group_map.setdefault(gr["menu_id"], []).append(gr["group_id"])
        except Exception:
            logger.debug("Could not load menu group relations")

        menus: list[MenuInfo] = []
        for row in rows:
            xmlid = None
            if row.get("xmlid_module") and row.get("xmlid_name"):
                xmlid = f"{row['xmlid_module']}.{row['xmlid_name']}"

            # Parse action reference: "ir.actions.act_window,123"
            action_type = None
            action_id = None
            action_ref = row.get("action")
            if action_ref and isinstance(action_ref, str) and "," in action_ref:
                parts = action_ref.split(",", 1)
                action_type = parts[0]
                try:
                    action_id = int(parts[1])
                except (ValueError, IndexError):
                    pass

            menus.append(MenuInfo(
                id=row["id"],
                name=_resolve_translated(row.get("name"), ""),
                parent_id=row.get("parent_id"),
                action_type=action_type,
                action_id=action_id,
                sequence=row.get("sequence") or 10,
                group_ids=group_map.get(row["id"], []),
                xmlid=xmlid,
            ))

        logger.info("Extracted %d menus", len(menus))
        return menus
