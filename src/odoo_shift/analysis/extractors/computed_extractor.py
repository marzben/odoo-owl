"""Extract computed field metadata from ir_model_fields."""

from __future__ import annotations

import logging

from odoo_shift.core.models import ComputedFieldInfo
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

GET_COMPUTED_FIELDS = """
SELECT
    m.model,
    f.name AS field_name,
    f.compute,
    f.depends,
    f.related,
    f.store,
    f.readonly
FROM ir_model_fields f
JOIN ir_model m ON m.id = f.model_id
WHERE f.compute IS NOT NULL
   OR f.related IS NOT NULL
ORDER BY m.model, f.name
"""


class ComputedFieldExtractor:
    """Extract computed field information and dependency graph."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> list[ComputedFieldInfo]:
        """Extract all computed/related fields with their dependencies."""
        logger.info("Extracting computed fields from ir_model_fields...")
        rows = self.db.execute(GET_COMPUTED_FIELDS)

        fields: list[ComputedFieldInfo] = []
        for row in rows:
            # Parse depends: comma-separated list of field paths
            depends_raw = row.get("depends") or ""
            depends = [d.strip() for d in depends_raw.split(",") if d.strip()]

            fields.append(ComputedFieldInfo(
                model=row.get("model") or "",
                field=row.get("field_name") or "",
                compute=row.get("compute"),
                depends=depends,
                related=row.get("related"),
                store=bool(row.get("store")),
                readonly=bool(row.get("readonly")),
            ))

        logger.info("Extracted %d computed fields", len(fields))
        return fields
