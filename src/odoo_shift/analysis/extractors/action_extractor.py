"""Extract Odoo action definitions."""

from __future__ import annotations

import logging
from typing import Any

from odoo_shift.core.models import ActionInfo
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

GET_ACT_WINDOW = """
SELECT
    a.id,
    a.name,
    a.res_model,
    a.view_mode,
    a.domain,
    a.context,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_act_window a
LEFT JOIN ir_model_data d
    ON d.model = 'ir.actions.act_window' AND d.res_id = a.id
"""

GET_SERVER_ACTIONS = """
SELECT
    a.id,
    a.name,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_act_server a
LEFT JOIN ir_model_data d
    ON d.model = 'ir.actions.server' AND d.res_id = a.id
"""

GET_REPORT_ACTIONS = """
SELECT
    a.id,
    a.name,
    a.model AS res_model,
    a.report_type,
    a.report_name,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_act_report_xml a
LEFT JOIN ir_model_data d
    ON d.model = 'ir.actions.report' AND d.res_id = a.id
"""


def _resolve_translated(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), fallback)
    return str(value)


class ActionExtractor:
    """Extract action definitions from ir_actions tables."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> list[ActionInfo]:
        """Extract all actions (act_window, server, report)."""
        logger.info("Extracting actions...")
        actions: list[ActionInfo] = []

        # Window actions
        try:
            rows = self.db.execute(GET_ACT_WINDOW)
            for row in rows:
                xmlid = None
                if row.get("xmlid_module") and row.get("xmlid_name"):
                    xmlid = f"{row['xmlid_module']}.{row['xmlid_name']}"
                actions.append(ActionInfo(
                    id=row["id"],
                    name=_resolve_translated(row.get("name"), ""),
                    type="act_window",
                    res_model=row.get("res_model"),
                    view_mode=row.get("view_mode"),
                    domain=str(row["domain"]) if row.get("domain") else None,
                    context=str(row["context"]) if row.get("context") else None,
                    xmlid=xmlid,
                ))
        except Exception as exc:
            logger.warning("Could not extract window actions: %s", exc)

        # Server actions
        try:
            rows = self.db.execute(GET_SERVER_ACTIONS)
            for row in rows:
                xmlid = None
                if row.get("xmlid_module") and row.get("xmlid_name"):
                    xmlid = f"{row['xmlid_module']}.{row['xmlid_name']}"
                actions.append(ActionInfo(
                    id=row["id"],
                    name=_resolve_translated(row.get("name"), ""),
                    type="server",
                    xmlid=xmlid,
                ))
        except Exception as exc:
            logger.warning("Could not extract server actions: %s", exc)

        # Report actions
        try:
            rows = self.db.execute(GET_REPORT_ACTIONS)
            for row in rows:
                xmlid = None
                if row.get("xmlid_module") and row.get("xmlid_name"):
                    xmlid = f"{row['xmlid_module']}.{row['xmlid_name']}"
                actions.append(ActionInfo(
                    id=row["id"],
                    name=_resolve_translated(row.get("name"), ""),
                    type="report",
                    res_model=row.get("res_model"),
                    xmlid=xmlid,
                ))
        except Exception as exc:
            logger.warning("Could not extract report actions: %s", exc)

        logger.info("Extracted %d actions", len(actions))
        return actions
