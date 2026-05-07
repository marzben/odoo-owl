"""Capture a complete DatabaseSnapshot from an Odoo database."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import OdooVersion
from odoo_shift.core.events import Event, EventBus, EventType
from odoo_shift.core.exceptions import DatabaseError, SnapshotError
from odoo_shift.core.models import DatabaseSnapshot
from odoo_shift.db.connection import DatabaseConnection
from odoo_shift.db import queries

from .extractors.orm_extractor import OrmExtractor
from .extractors.pg_extractor import PgExtractor
from .extractors.xmlid_extractor import XmlIdExtractor
from .extractors.view_extractor import ViewExtractor

logger = logging.getLogger(__name__)


def detect_odoo_version(db: DatabaseConnection) -> str:
    """Detect the Odoo version from the database."""
    row = db.execute_scalar(queries.GET_ODOO_VERSION)
    if row is None:
        raise SnapshotError(
            "Cannot detect Odoo version: 'base' module not found or not installed."
        )
    # latest_version is like '15.0.1.3.0' - we want '15.0'
    version_str = str(row)
    parts = version_str.split(".")
    if len(parts) >= 2:
        return f"{parts[0]}.{parts[1]}"
    return version_str


def capture_snapshot(
    db: DatabaseConnection,
    version: OdooVersion | None = None,
    event_bus: EventBus | None = None,
) -> DatabaseSnapshot:
    """Capture un snapshot complet : ORM, XML IDs, Vues et Schéma PostgreSQL."""
    bus = event_bus or EventBus()
    bus.emit(Event(type=EventType.SNAPSHOT_STARTED, message="Démarrage de la capture du snapshot"))

    # 1. Détection ou validation de la version d'Odoo
    if version is None:
        detected = detect_odoo_version(db)
        try:
            version = OdooVersion(detected)
        except ValueError:
            raise SnapshotError(f"Version Odoo non supportée : {detected}")
        logger.info("Version Odoo détectée : %s", version.value)

    # 2. Extraction des métadonnées ORM (Modèles et Champs)
    bus.emit(Event(
        type=EventType.SNAPSHOT_PROGRESS,
        message="Extraction des métadonnées ORM...",
        data={"step": "orm", "progress": 0.1},
    ))
    orm = OrmExtractor(db)
    models, modules = orm.extract_all()

    # 3. Extraction et liaison des XML IDs
    bus.emit(Event(
        type=EventType.SNAPSHOT_PROGRESS,
        message="Extraction et liaison des XML IDs...",
        data={"step": "xmlids", "progress": 0.3},
    ))
    xmlid_ext = XmlIdExtractor(db)
    model_xid_map = xmlid_ext.get_res_id_mapping("ir.model")
    field_xid_map = xmlid_ext.get_res_id_mapping("ir.model.fields")

    for _model_name, model_info in models.items():
        if model_info.id in model_xid_map:
            model_info.xmlids = model_xid_map[model_info.id]
        for _field_name, field_info in model_info.fields.items():
            if field_info.id in field_xid_map:
                field_info.xmlids = field_xid_map[field_info.id]

    # 4. Extraction des Vues (non-bloquant si la table n'existe pas)
    bus.emit(Event(
        type=EventType.SNAPSHOT_PROGRESS,
        message="Extraction des vues Odoo...",
        data={"step": "views", "progress": 0.5},
    ))
    all_views = []
    try:
        view_ext = ViewExtractor(db)
        all_views = view_ext.extract_all()

        for view in all_views:
            if view.model in models:
                models[view.model].views.append(view)
    except DatabaseError:
        logger.warning("ir_ui_view inaccessible, vues ignorées.")

    # 5. Extraction du schéma PostgreSQL réel
    bus.emit(Event(
        type=EventType.SNAPSHOT_PROGRESS,
        message="Extraction du schéma PostgreSQL...",
        data={"step": "pg", "progress": 0.7},
    ))
    pg = PgExtractor(db)
    tables, indexes, constraints = pg.extract_all()

    # 6. Cross-reference : Enrichir les champs ORM avec les infos colonnes SQL
    for _model_name, model_info in models.items():
        table_cols = tables.get(model_info.table_name, [])
        col_map = {c.column_name: c for c in table_cols}
        for _field_name, field_info in model_info.fields.items():
            col = col_map.get(field_info.name)
            if col:
                field_info.column_name = col.column_name
                field_info.column_type = col.data_type

    # 7. Construction de l'objet Snapshot final
    bus.emit(Event(
        type=EventType.SNAPSHOT_PROGRESS,
        message="Finalisation du snapshot...",
        data={"step": "build", "progress": 0.9},
    ))

    db_name = ""
    try:
        db_name = str(db.execute_scalar("SELECT current_database()") or "")
    except Exception:
        pass

    # Extraction complète des xmlids pour le snapshot
    all_xmlids = []
    try:
        all_xmlids = xmlid_ext.extract_all()
    except DatabaseError:
        logger.warning("Extraction des xmlids bruts a échoué, liste vide.")

    snapshot = DatabaseSnapshot(
        version=version,
        database_name=db_name,
        models=models,
        modules=modules,
        xmlids=all_xmlids,
        views=all_views,
        tables=tables,
        indexes=indexes,
        constraints=constraints,
    )

    bus.emit(Event(
        type=EventType.SNAPSHOT_COMPLETED,
        message=f"Snapshot terminé : {len(models)} modèles, {len(tables)} tables, {len(all_views)} vues",
        data={"models": len(models), "tables": len(tables), "views": len(all_views)},
    ))

    return snapshot
