"""Extract XML ID (ir.model.data) information for tracking renames."""

from __future__ import annotations

import logging

from odoo_shift.core.models import XmlIdInfo
from odoo_shift.db.connection import DatabaseConnection
from odoo_shift.db import queries

logger = logging.getLogger(__name__)


class XmlIdExtractor:
    """Reads XML IDs from ir_model_data to track entity identity across versions."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_all(self) -> list[XmlIdInfo]:
        """Extract all XML IDs (liste brute)."""
        logger.info("Extracting XML IDs from ir_model_data...")
        rows = self.db.execute(queries.GET_XMLIDS)
        xmlids = [
            XmlIdInfo(
                module=row["module"],
                name=row["name"],
                model=row["model"],
                res_id=row["res_id"],
                noupdate=bool(row.get("noupdate", False)),
            )
            for row in rows
        ]
        logger.info("Extracted %d XML IDs", len(xmlids))
        return xmlids

    def get_res_id_mapping(self, model_name: str) -> dict[int, list[str]]:
        """
        Retourne un mapping { res_id: [xmlid_complet, ...] } pour un modèle Odoo donné.
        Utile pour lier ir.model ou ir.model.fields à leurs XML IDs.
        """
        logger.info("Building res_id mapping for %s...", model_name)
        # On utilise une requête filtrée pour la performance
        sql = "SELECT module, name, res_id FROM ir_model_data WHERE model = %s"
        rows = self.db.execute(sql, (model_name,))
        
        mapping: dict[int, list[str]] = {}
        for row in rows:
            xmlid = f"{row['module']}.{row['name']}"
            res_id = row["res_id"]
            mapping.setdefault(res_id, []).append(xmlid)
        return mapping

    def extract_model_xmlids(self) -> dict[str, list[str]]:
        """Mapping technique combiné {model:res_id: [xmlid, ...]}."""
        logger.info("Extracting model/field XML IDs...")
        rows = self.db.execute(queries.GET_MODEL_XMLIDS)
        result: dict[str, list[str]] = {}
        for row in rows:
            xmlid = f"{row['module']}.{row['name']}"
            key = f"{row['model']}:{row['res_id']}"
            result.setdefault(key, []).append(xmlid)
        return result
