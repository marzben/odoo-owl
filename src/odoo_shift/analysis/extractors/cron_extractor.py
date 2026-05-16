"""Extract Odoo scheduled actions (ir.cron)."""

from __future__ import annotations

import logging
from typing import Any

from odoo_shift.core.models import CronInfo
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

GET_CRONS = """
SELECT
    c.id,
    c.cron_name AS name,
    m.model AS model_name,
    c.code,
    c.interval_type,
    c.interval_number,
    c.active,
    c.numbercall,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_cron c
JOIN ir_model m ON m.id = c.model_id
LEFT JOIN ir_model_data d
    ON d.model = 'ir.cron' AND d.res_id = c.id
"""

# Fallback for older versions where column names differ
GET_CRONS_LEGACY = """
SELECT
    c.id,
    c.name,
    m.model AS model_name,
    c.code,
    c.interval_type,
    c.interval_number,
    c.active,
    c.numbercall,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_cron c
JOIN ir_model m ON m.id = c.model_id
LEFT JOIN ir_model_data d
    ON d.model = 'ir.cron' AND d.res_id = c.id
"""


def _resolve_translated(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), fallback)
    return str(value)


class CronExtractor:
    """Extract scheduled action definitions from ir_cron."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> list[CronInfo]:
        """Extract all cron jobs."""
        logger.info("Extracting crons from ir_cron...")

        rows = []
        try:
            rows = self.db.execute(GET_CRONS)
        except Exception:
            try:
                rows = self.db.execute(GET_CRONS_LEGACY)
            except Exception as exc:
                logger.warning("Could not extract crons: %s", exc)
                return []

        crons: list[CronInfo] = []
        for row in rows:
            xmlid = None
            if row.get("xmlid_module") and row.get("xmlid_name"):
                xmlid = f"{row['xmlid_module']}.{row['xmlid_name']}"

            crons.append(CronInfo(
                id=row["id"],
                name=_resolve_translated(row.get("name") or row.get("cron_name"), ""),
                model=row.get("model_name") or "",
                code=row.get("code"),
                interval_type=row.get("interval_type") or "months",
                interval_number=row.get("interval_number") or 1,
                active=bool(row.get("active", True)),
                xmlid=xmlid,
            ))

        logger.info("Extracted %d crons", len(crons))
        return crons
