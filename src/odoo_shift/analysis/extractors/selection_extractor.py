"""Extract selection field options."""

from __future__ import annotations

import ast
import logging

from odoo_shift.core.models import SelectionOption
from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

# v16+ uses ir_model_fields_selection table
GET_SELECTIONS_V16 = """
SELECT
    m.model,
    f.name AS field_name,
    s.value,
    s.name AS label,
    s.sequence
FROM ir_model_fields_selection s
JOIN ir_model_fields f ON f.id = s.field_id
JOIN ir_model m ON m.id = f.model_id
ORDER BY m.model, f.name, s.sequence
"""

# v12-v15 uses selection column on ir_model_fields (Python repr)
GET_SELECTIONS_LEGACY = """
SELECT
    m.model,
    f.name AS field_name,
    f.selection_ids,
    f.selection
FROM ir_model_fields f
JOIN ir_model m ON m.id = f.model_id
WHERE f.ttype = 'selection'
   OR f.ttype = 'reference'
"""

CHECK_SELECTION_TABLE = """
SELECT EXISTS (
    SELECT 1 FROM information_schema.tables
    WHERE table_schema = 'public' AND table_name = 'ir_model_fields_selection'
)
"""


def _resolve_translated(value, fallback: str = "") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), fallback)
    return str(value)


class SelectionExtractor:
    """Extract selection field options.

    v16+: reads from ir_model_fields_selection table
    v12-v15: parses Python repr from ir_model_fields.selection column
    """

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> list[SelectionOption]:
        """Extract all selection options."""
        has_table = self.db.execute_scalar(CHECK_SELECTION_TABLE)
        if has_table:
            return self._extract_v16()
        return self._extract_legacy()

    def _extract_v16(self) -> list[SelectionOption]:
        """Extract from ir_model_fields_selection (v16+)."""
        logger.info("Extracting selections from ir_model_fields_selection (v16+)...")
        rows = self.db.execute(GET_SELECTIONS_V16)

        options: list[SelectionOption] = []
        for row in rows:
            options.append(SelectionOption(
                field_model=row.get("model") or "",
                field_name=row.get("field_name") or "",
                value=row.get("value") or "",
                label=_resolve_translated(row.get("label"), ""),
                sequence=row.get("sequence") or 0,
            ))

        logger.info("Extracted %d selection options", len(options))
        return options

    def _extract_legacy(self) -> list[SelectionOption]:
        """Extract from ir_model_fields.selection column (v12-v15)."""
        logger.info("Extracting selections from ir_model_fields.selection (legacy)...")

        try:
            rows = self.db.execute(GET_SELECTIONS_LEGACY)
        except Exception as exc:
            logger.warning("Could not query legacy selections: %s", exc)
            return []

        options: list[SelectionOption] = []
        for row in rows:
            selection_text = row.get("selection") or ""
            if not selection_text:
                continue

            model = row.get("model") or ""
            field = row.get("field_name") or ""

            # Parse Python list of tuples: [('value', 'Label'), ...]
            try:
                parsed = ast.literal_eval(selection_text)
                if isinstance(parsed, list):
                    for seq, item in enumerate(parsed):
                        if isinstance(item, (list, tuple)) and len(item) >= 2:
                            options.append(SelectionOption(
                                field_model=model,
                                field_name=field,
                                value=str(item[0]),
                                label=str(item[1]),
                                sequence=seq,
                            ))
            except (ValueError, SyntaxError):
                logger.debug("Could not parse selection for %s.%s", model, field)

        logger.info("Extracted %d selection options (legacy)", len(options))
        return options
