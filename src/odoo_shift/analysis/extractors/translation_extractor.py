"""Extract Odoo translations (v12-v15: ir_translation table)."""

from __future__ import annotations

import logging

from odoo_shift.db.connection import DatabaseConnection

logger = logging.getLogger(__name__)

GET_TRANSLATIONS = """
SELECT
    name,
    lang,
    type,
    res_id,
    src,
    value
FROM ir_translation
WHERE state = 'translated'
ORDER BY name, lang
"""

CHECK_TABLE_EXISTS = """
SELECT EXISTS (
    SELECT 1 FROM information_schema.tables
    WHERE table_schema = 'public' AND table_name = 'ir_translation'
)
"""


class TranslationExtractor:
    """Extract translations from ir_translation (v12-v15).

    In v16+, translations are stored as JSONB directly on model columns,
    so they are already captured by the PG extractor.
    """

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> dict[str, dict]:
        """Extract translations grouped by lang.

        Returns: {lang: {name: {res_id: value}}}
        """
        # Check if ir_translation exists (v12-v15 only)
        exists = self.db.execute_scalar(CHECK_TABLE_EXISTS)
        if not exists:
            logger.info("ir_translation table not found (v16+ uses JSONB), skipping")
            return {}

        logger.info("Extracting translations from ir_translation...")
        rows = self.db.execute(GET_TRANSLATIONS)

        translations: dict[str, dict] = {}
        for row in rows:
            lang = row.get("lang") or "en_US"
            name = row.get("name") or ""
            res_id = row.get("res_id") or 0
            value = row.get("value") or ""

            if lang not in translations:
                translations[lang] = {}
            key = f"{name}:{res_id}"
            translations[lang][key] = value

        lang_count = len(translations)
        total_entries = sum(len(v) for v in translations.values())
        logger.info("Extracted translations: %d languages, %d entries", lang_count, total_entries)
        return translations
