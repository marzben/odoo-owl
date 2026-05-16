"""Extract Odoo security definitions (access rights and record rules)."""

from __future__ import annotations

import logging
from typing import Any

from odoo_shift.core.models import SecurityRule
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

GET_ACCESS_RIGHTS = """
SELECT
    a.id,
    a.name,
    m.model AS model_name,
    a.perm_read,
    a.perm_write,
    a.perm_create,
    a.perm_unlink,
    gd.module || '.' || gd.name AS group_xmlid,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_model_access a
JOIN ir_model m ON m.id = a.model_id
LEFT JOIN ir_model_data gd
    ON gd.model = 'res.groups' AND gd.res_id = a.group_id
LEFT JOIN ir_model_data d
    ON d.model = 'ir.model.access' AND d.res_id = a.id
"""

GET_RECORD_RULES = """
SELECT
    r.id,
    r.name,
    m.model AS model_name,
    r.domain_force,
    r.perm_read,
    r.perm_write,
    r.perm_create,
    r.perm_unlink,
    r."global" AS is_global,
    d.module AS xmlid_module,
    d.name AS xmlid_name
FROM ir_rule r
JOIN ir_model m ON m.id = r.model_id
LEFT JOIN ir_model_data d
    ON d.model = 'ir.rule' AND d.res_id = r.id
"""


def _resolve_translated(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), fallback)
    return str(value)


class SecurityExtractor:
    """Extract access rights and record rules."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_access_rights(self) -> list[SecurityRule]:
        """Extract ir_model_access records."""
        logger.info("Extracting access rights from ir_model_access...")
        rows = self.db.execute(GET_ACCESS_RIGHTS)
        rules: list[SecurityRule] = []
        for row in rows:
            xmlid = None
            if row.get("xmlid_module") and row.get("xmlid_name"):
                xmlid = f"{row['xmlid_module']}.{row['xmlid_name']}"
            rules.append(SecurityRule(
                id=row["id"],
                name=_resolve_translated(row.get("name"), ""),
                model=row.get("model_name") or "",
                group_xmlid=row.get("group_xmlid"),
                perm_read=bool(row.get("perm_read")),
                perm_write=bool(row.get("perm_write")),
                perm_create=bool(row.get("perm_create")),
                perm_unlink=bool(row.get("perm_unlink")),
                global_rule=False,
            ))
        logger.info("Extracted %d access rights", len(rules))
        return rules

    def extract_record_rules(self) -> list[SecurityRule]:
        """Extract ir_rule records."""
        logger.info("Extracting record rules from ir_rule...")
        rows = self.db.execute(GET_RECORD_RULES)
        rules: list[SecurityRule] = []
        for row in rows:
            xmlid = None
            if row.get("xmlid_module") and row.get("xmlid_name"):
                xmlid = f"{row['xmlid_module']}.{row['xmlid_name']}"

            domain_force = row.get("domain_force")
            if isinstance(domain_force, dict):
                domain_force = str(domain_force)

            rules.append(SecurityRule(
                id=row["id"],
                name=_resolve_translated(row.get("name"), ""),
                model=row.get("model_name") or "",
                group_xmlid=xmlid,
                perm_read=bool(row.get("perm_read")),
                perm_write=bool(row.get("perm_write")),
                perm_create=bool(row.get("perm_create")),
                perm_unlink=bool(row.get("perm_unlink")),
                domain_force=domain_force,
                global_rule=bool(row.get("is_global")),
            ))
        logger.info("Extracted %d record rules", len(rules))
        return rules

    def extract_all(self) -> tuple[list[SecurityRule], list[SecurityRule]]:
        """Extract both access rights and record rules."""
        access_rights = self.extract_access_rights()
        record_rules = self.extract_record_rules()
        return access_rights, record_rules
