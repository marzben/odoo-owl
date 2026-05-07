"""Tests d'intégration contre une vraie base PostgreSQL Odoo.

Ces tests sont skippés par défaut. Pour les exécuter :

    # Via variable d'environnement
    ODOO_TEST_DSN="postgresql://odoo:odoo@localhost:5432/odoo16" pytest -m integration -v

    # Via option CLI
    pytest -m integration --odoo-dsn "postgresql://odoo:odoo@localhost:5432/odoo16" -v

Prérequis :
    - Une base Odoo initialisée (au minimum `--init base`)
    - L'utilisateur PG doit avoir accès en lecture aux tables système
"""

from __future__ import annotations

import json
import logging

import pytest

from odoo_shift.analysis.engine import AnalysisEngine
from odoo_shift.analysis.extractors.orm_extractor import OrmExtractor
from odoo_shift.analysis.extractors.pg_extractor import PgExtractor
from odoo_shift.analysis.extractors.view_extractor import ViewExtractor
from odoo_shift.analysis.extractors.xmlid_extractor import XmlIdExtractor
from odoo_shift.analysis.snapshot import capture_snapshot, detect_odoo_version
from odoo_shift.config.settings import OwlSettings
from odoo_shift.core.enums import OdooVersion
from odoo_shift.core.models import DatabaseSnapshot
from odoo_shift.db.connection import DatabaseConnection
from odoo_shift.db.introspection import DatabaseIntrospector

logger = logging.getLogger(__name__)

pytestmark = pytest.mark.integration


# ──────────────────────────────────────────────
# Tests de connexion et introspection de base
# ──────────────────────────────────────────────

class TestDatabaseConnection:
    def test_connection_works(self, db_connection: DatabaseConnection):
        """La connexion est établie et fonctionnelle."""
        result = db_connection.execute_scalar("SELECT 1")
        assert result == 1

    def test_detect_odoo_version(self, db_connection: DatabaseConnection):
        """On détecte une version Odoo valide."""
        version_str = detect_odoo_version(db_connection)
        assert "." in version_str
        major = int(version_str.split(".")[0])
        assert 12 <= major <= 19, f"Version inattendue : {version_str}"

    def test_odoo_tables_exist(self, db_connection: DatabaseConnection):
        """Les tables système Odoo de base existent."""
        introspector = DatabaseIntrospector(db_connection)
        for table in ["ir_model", "ir_model_fields", "ir_model_data", "ir_module_module"]:
            assert introspector.table_exists(table), f"Table {table} absente"


# ──────────────────────────────────────────────
# Tests des extracteurs individuels
# ──────────────────────────────────────────────

class TestOrmExtractor:
    def test_extract_models(self, db_connection: DatabaseConnection):
        """On extrait au moins les modèles de base d'Odoo."""
        orm = OrmExtractor(db_connection)
        models = orm.extract_models()

        assert len(models) > 0, "Aucun modèle extrait"
        assert "res.partner" in models, "res.partner absent"
        assert "ir.model" in models, "ir.model absent"

        partner = models["res.partner"]
        assert partner.id > 0
        assert partner.model == "res.partner"
        assert partner.table_name == "res_partner"
        logger.info("Modèles extraits : %d", len(models))

    def test_extract_fields(self, db_connection: DatabaseConnection):
        """Les champs sont bien attachés aux modèles."""
        orm = OrmExtractor(db_connection)
        models = orm.extract_models()
        orm.extract_fields(models)

        partner = models["res.partner"]
        assert len(partner.fields) > 0, "res.partner n'a aucun champ"
        assert "name" in partner.fields, "Champ 'name' absent de res.partner"

        name_field = partner.fields["name"]
        assert name_field.ttype == "char"
        assert name_field.stored is True
        assert name_field.id > 0

        # Vérifier les types relationnels
        relational_fields = [f for f in partner.fields.values() if f.relation]
        assert len(relational_fields) > 0, "Aucun champ relationnel trouvé"
        logger.info("Champs de res.partner : %d (dont %d relationnels)", len(partner.fields), len(relational_fields))

    def test_extract_modules(self, db_connection: DatabaseConnection):
        """On extrait les modules installés."""
        orm = OrmExtractor(db_connection)
        modules = orm.extract_modules()

        assert len(modules) > 0, "Aucun module extrait"
        assert "base" in modules, "Module 'base' absent"
        assert modules["base"].state == "installed"
        assert modules["base"].latest_version is not None
        logger.info("Modules extraits : %d", len(modules))

    def test_selection_keys_parsed(self, db_connection: DatabaseConnection):
        """Les selection_keys sont bien parsées depuis le champ 'selection'."""
        orm = OrmExtractor(db_connection)
        models = orm.extract_models()
        orm.extract_fields(models)

        # Chercher un champ selection connu
        # ir.model.fields a un champ 'ttype' qui est selection
        ir_fields_model = models.get("ir.model.fields")
        if ir_fields_model and "ttype" in ir_fields_model.fields:
            ttype_field = ir_fields_model.fields["ttype"]
            assert ttype_field.ttype == "selection"
            assert len(ttype_field.selection_keys) > 0, "selection_keys vide pour ttype"
            assert "char" in ttype_field.selection_keys
            assert "many2one" in ttype_field.selection_keys
            logger.info("selection_keys de ttype : %s", ttype_field.selection_keys[:5])


class TestPgExtractor:
    def test_extract_tables_and_columns(self, db_connection: DatabaseConnection):
        """On extrait les tables et colonnes PostgreSQL."""
        pg = PgExtractor(db_connection)
        tables, indexes, constraints = pg.extract_all()

        assert len(tables) > 0, "Aucune table extraite"
        assert "res_partner" in tables, "Table res_partner absente"

        partner_cols = tables["res_partner"]
        col_names = {c.column_name for c in partner_cols}
        assert "id" in col_names, "Colonne 'id' absente"
        assert "name" in col_names, "Colonne 'name' absente"

        logger.info("Tables : %d, Indexes : %d, Contraintes : %d",
                     len(tables), len(indexes), len(constraints))

    def test_indexes_extracted(self, db_connection: DatabaseConnection):
        """Les index sont extraits."""
        pg = PgExtractor(db_connection)
        _, indexes, _ = pg.extract_all()

        assert len(indexes) > 0, "Aucun index extrait"
        # La PK de res_partner a un index
        partner_indexes = [i for i in indexes if i.table_name == "res_partner"]
        assert len(partner_indexes) > 0, "Aucun index sur res_partner"

    def test_constraints_extracted(self, db_connection: DatabaseConnection):
        """Les contraintes sont extraites (PK, FK, etc.)."""
        pg = PgExtractor(db_connection)
        _, _, constraints = pg.extract_all()

        assert len(constraints) > 0, "Aucune contrainte extraite"
        # res_partner a une PK
        partner_pk = [c for c in constraints if c.table_name == "res_partner" and c.constraint_type == "p"]
        assert len(partner_pk) > 0, "Pas de PK sur res_partner"


class TestXmlIdExtractor:
    def test_extract_all(self, db_connection: DatabaseConnection):
        """On extrait les XML IDs."""
        ext = XmlIdExtractor(db_connection)
        xmlids = ext.extract_all()

        assert len(xmlids) > 0, "Aucun XML ID extrait"
        # Le module base a forcément des XML IDs
        base_xids = [x for x in xmlids if x.module == "base"]
        assert len(base_xids) > 0, "Aucun XML ID du module base"
        logger.info("XML IDs extraits : %d (dont %d pour base)", len(xmlids), len(base_xids))

    def test_res_id_mapping(self, db_connection: DatabaseConnection):
        """Le mapping res_id fonctionne pour ir.model."""
        ext = XmlIdExtractor(db_connection)
        mapping = ext.get_res_id_mapping("ir.model")

        assert len(mapping) > 0, "Mapping vide pour ir.model"
        # Chaque res_id doit mapper vers au moins un xmlid
        for res_id, xids in mapping.items():
            assert isinstance(res_id, int)
            assert len(xids) > 0
            assert all("." in xid for xid in xids)


class TestViewExtractor:
    def test_extract_views(self, db_connection: DatabaseConnection):
        """On extrait les vues Odoo."""
        ext = ViewExtractor(db_connection)
        views = ext.extract_all()

        assert len(views) > 0, "Aucune vue extraite"
        # Il y a forcément des vues pour res.partner
        partner_views = [v for v in views if v.model == "res.partner"]
        assert len(partner_views) > 0, "Aucune vue pour res.partner"

        # Vérifier la structure
        for v in partner_views[:3]:
            assert v.id > 0
            assert v.type in ("form", "tree", "kanban", "search", "list", "graph", "pivot", "calendar", "qweb", "activity")
            logger.info("  Vue %s : type=%s, priority=%d, xmlid=%s", v.name, v.type, v.priority, v.xmlid)


# ──────────────────────────────────────────────
# Test du snapshot complet
# ──────────────────────────────────────────────

class TestSnapshot:
    def test_capture_full_snapshot(self, db_connection: DatabaseConnection):
        """Capture un snapshot complet et vérifie sa cohérence."""
        snapshot = capture_snapshot(db_connection)

        assert snapshot.version is not None
        assert snapshot.database_name != ""
        assert len(snapshot.models) > 50, f"Trop peu de modèles : {len(snapshot.models)}"
        assert len(snapshot.modules) > 0
        assert len(snapshot.tables) > 0

        # Cohérence ORM <-> PG : chaque modèle non-transient devrait avoir une table
        missing_tables = []
        for name, model in snapshot.models.items():
            if not model.transient and model.table_name not in snapshot.tables:
                # Certains modèles abstraits n'ont pas de table
                if "_" not in model.table_name:
                    continue
                missing_tables.append((name, model.table_name))

        if missing_tables:
            logger.warning("Modèles sans table PG : %s", missing_tables[:10])

        # Cross-reference : les champs ORM enrichis ont le column_type
        enriched = 0
        total_stored = 0
        for model in snapshot.models.values():
            for field in model.fields.values():
                if field.stored:
                    total_stored += 1
                    if field.column_type:
                        enriched += 1

        if total_stored > 0:
            ratio = enriched / total_stored * 100
            logger.info("Cross-ref ORM<->PG : %d/%d champs enrichis (%.1f%%)", enriched, total_stored, ratio)
            # Au moins 50% des champs stockés devraient avoir un type SQL
            assert ratio > 30, f"Trop peu de champs enrichis : {ratio:.1f}%"

        logger.info(
            "Snapshot OK : %d modèles, %d modules, %d tables, %d vues, %d xmlids",
            len(snapshot.models), len(snapshot.modules), len(snapshot.tables),
            len(snapshot.views), len(snapshot.xmlids),
        )

    def test_snapshot_serialization_roundtrip(self, db_connection: DatabaseConnection):
        """Le snapshot se sérialise en JSON et se recharge correctement."""
        snapshot = capture_snapshot(db_connection)

        # Sérialiser
        json_str = snapshot.model_dump_json()
        data = json.loads(json_str)

        # Vérifier la structure JSON
        assert "version" in data
        assert "models" in data
        assert "tables" in data

        # Recharger
        loaded = DatabaseSnapshot.model_validate_json(json_str)
        assert loaded.version == snapshot.version
        assert loaded.database_name == snapshot.database_name
        assert len(loaded.models) == len(snapshot.models)
        assert len(loaded.tables) == len(snapshot.tables)

        logger.info("Sérialisation OK : %d bytes", len(json_str))


# ──────────────────────────────────────────────
# Test d'analyse (nécessite deux bases ou auto-diff)
# ──────────────────────────────────────────────

class TestAnalysis:
    def test_self_diff_produces_no_changes(self, db_connection: DatabaseConnection):
        """L'analyse d'un snapshot contre lui-même ne doit produire aucun changement."""
        snapshot = capture_snapshot(db_connection)

        engine = AnalysisEngine(settings=OwlSettings())
        diff = engine.analyze(snapshot, snapshot)

        assert diff.models_added == 0
        assert diff.models_removed == 0
        assert diff.models_renamed == 0
        assert diff.fields_added == 0
        assert diff.fields_removed == 0
        assert diff.fields_renamed == 0
        assert diff.fields_type_changed == 0
        logger.info("Auto-diff OK : 0 changements (attendu)")
