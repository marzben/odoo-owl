"""Extract Odoo ORM metadata from ir_model, ir_model_fields, ir_module_module."""

from __future__ import annotations

import ast
import logging
from typing import Any

from odoo_shift.core.models import OdooFieldInfo, OdooModelInfo, OdooModuleInfo
from odoo_shift.db.connection import DatabaseConnection
from odoo_shift.core.exceptions import DatabaseError
from odoo_shift.db import queries
from odoo_shift.utils.naming import model_to_table

logger = logging.getLogger(__name__)


def _resolve_translated(value: Any, fallback: str = "") -> str:
    """Résout un champ traduit Odoo.

    En v16+, les champs traduits sont en JSONB : {"en_US": "Account", "fr_FR": "Compte"}
    En v12-v15, c'est un simple string : "Account"
    """
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), fallback)
    return str(value)


def _parse_selection_keys(raw: str | None) -> list[str]:
    """Parse le champ 'selection' d'ir_model_fields (repr Python) en liste de clés.

    Exemples d'entrée :
        "[('draft', 'Brouillon'), ('confirmed', 'Confirmé')]"
        "[]"
        None

    Retourne : ['draft', 'confirmed'] ou [] en cas d'erreur.
    """
    if not raw or not raw.strip():
        return []
    try:
        parsed = ast.literal_eval(raw)
        if isinstance(parsed, list):
            return [str(item[0]) for item in parsed if isinstance(item, (list, tuple)) and len(item) >= 1]
    except (ValueError, SyntaxError):
        pass
    return []


class OrmExtractor:
    """Reads ORM-level metadata from an Odoo database."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def extract_models(self) -> dict[str, OdooModelInfo]:
        """Extract all models from ir_model."""
        logger.info("Extracting models from ir_model...")
        rows = self.db.execute(queries.GET_MODELS)
        models: dict[str, OdooModelInfo] = {}
        for row in rows:
            model_name = row["model"]
            models[model_name] = OdooModelInfo(
                id=row["id"],
                name=_resolve_translated(row.get("name"), model_name),
                model=model_name,
                table_name=model_to_table(model_name),
                transient=bool(row.get("transient", False)),
            )
        logger.info("Extracted %d models", len(models))
        return models

    def extract_fields(self, models: dict[str, OdooModelInfo]) -> None:
        """Extract fields from ir_model_fields and attach them to models."""
        logger.info("Extracting fields from ir_model_fields...")
        rows = self.db.execute(queries.GET_MODEL_FIELDS)

        # Construire un index field_id -> model pour enrichir les selections après
        field_id_map: dict[int, OdooFieldInfo] = {}

        count = 0
        for row in rows:
            model_name = row["model"]
            if model_name not in models:
                continue
            field = OdooFieldInfo(
                id=row["id"],
                name=row["name"],
                model=model_name,
                ttype=row["ttype"],
                relation=row.get("relation") or None,
                relation_field=row.get("relation_field") or None,
                required=bool(row.get("required", False)),
                stored=bool(row.get("stored", True)),
                index=bool(row.get("index", False)),
                readonly=bool(row.get("readonly", False)),
                translate=bool(row.get("translate", False)),
                compute=row.get("compute") or None,
                related=row.get("related") or None,
            )
            models[model_name].fields[field.name] = field
            field_id_map[field.id] = field
            count += 1
        logger.info("Extracted %d fields", count)

        # Enrichir avec les selection_keys (deux stratégies selon la version)
        self._load_selections(field_id_map)

    def _load_selections(self, field_id_map: dict[int, OdooFieldInfo]) -> None:
        """Charge les selection_keys, selon la version d'Odoo.

        - v16+ : table ir_model_fields_selection
        - v12-v15 : colonne 'selection' (text repr Python) sur ir_model_fields
        """
        # Essayer d'abord la table v16+ (ir_model_fields_selection)
        try:
            rows = self.db.execute(queries.GET_FIELD_SELECTIONS_V16)
            for row in rows:
                field_id = row["field_id"]
                keys = row.get("selection_keys") or []
                if field_id in field_id_map:
                    field_id_map[field_id].selection_keys = list(keys)
            logger.info("Loaded selections from ir_model_fields_selection (v16+ mode)")
            return
        except DatabaseError:
            pass

        # Fallback : colonne 'selection' sur ir_model_fields (v12-v15)
        try:
            rows = self.db.execute(queries.GET_FIELD_SELECTIONS_LEGACY)
            for row in rows:
                field_id = row["field_id"]
                if field_id in field_id_map:
                    field_id_map[field_id].selection_keys = _parse_selection_keys(
                        row.get("selection")
                    )
            logger.info("Loaded selections from ir_model_fields.selection (legacy mode)")
        except DatabaseError:
            logger.warning("Cannot load selection keys (neither v16+ table nor legacy column found)")

    def extract_modules(self) -> dict[str, OdooModuleInfo]:
        """Extract installed modules from ir_module_module."""
        logger.info("Extracting modules...")
        rows = self.db.execute(queries.GET_MODULES)
        modules: dict[str, OdooModuleInfo] = {}
        for row in rows:
            modules[row["name"]] = OdooModuleInfo(
                name=row["name"],
                state=row["state"],
                latest_version=row.get("latest_version"),
                author=_resolve_translated(row.get("author")),
                category=_resolve_translated(row.get("category")),
            )
        logger.info("Extracted %d modules", len(modules))
        return modules

    def extract_all(self) -> tuple[dict[str, OdooModelInfo], dict[str, OdooModuleInfo]]:
        """Extract models (with fields) and modules."""
        models = self.extract_models()
        self.extract_fields(models)
        modules = self.extract_modules()
        return models, modules
