"""Extract Odoo view definitions for analysis."""

from __future__ import annotations

import logging
from typing import Any

from odoo_shift.core.models import ViewInfo
from odoo_shift.db.connection import DatabaseConnection
from odoo_shift.db import queries

logger = logging.getLogger(__name__)


def _resolve_translated(value: Any, fallback: str = "") -> str:
    """Résout un champ traduit (JSONB en v16+ ou string en v15-)."""
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), fallback)
    return str(value)


class ViewExtractor:
    """Extract view definitions from ir_ui_view."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> list[ViewInfo]:
        """Extract all active views."""
        logger.info("Extracting views from ir_ui_view...")
        rows = self.db.execute(queries.GET_VIEWS)
        views: list[ViewInfo] = []
        for row in rows:
            xmlid = ""
            if row.get("module") and row.get("xmlid_name"):
                xmlid = f"{row['module']}.{row['xmlid_name']}"

            # arch peut être un str (XML), un dict (JSONB traduit), ou None
            arch_raw = row.get("arch") or ""
            if isinstance(arch_raw, dict):
                # JSONB traduit (v13+) : on prend la valeur "en_US" ou la première
                arch = arch_raw.get("en_US") or next(iter(arch_raw.values()), "")
            else:
                arch = str(arch_raw)

            # On garde max 500 chars pour la mémoire
            snippet = arch[:500] if arch else ""

            views.append(
                ViewInfo(
                    id=row["id"],
                    name=_resolve_translated(row.get("name"), ""),
                    model=row.get("model") or "",
                    type=row.get("type") or "",
                    priority=row.get("priority") or 16,
                    xmlid=xmlid,
                    arch_snippet=snippet,
                )
            )
        logger.info("Extracted %d views", len(views))
        return views
