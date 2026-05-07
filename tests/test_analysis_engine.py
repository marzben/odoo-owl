"""Tests for the analysis engine with synthetic data."""

from odoo_shift.core.enums import ChangeType, OdooVersion
from odoo_shift.core.models import (
    DatabaseSnapshot,
    OdooFieldInfo,
    OdooModelInfo,
)
from odoo_shift.analysis.engine import AnalysisEngine
from odoo_shift.config.settings import OwlSettings


def _field(name: str, ttype: str = "char", **kw) -> OdooFieldInfo:
    return OdooFieldInfo(name=name, model="test", ttype=ttype, **kw)


def _model(name: str, fields: dict[str, OdooFieldInfo]) -> OdooModelInfo:
    return OdooModelInfo(
        name=name, model=name, table_name=name.replace(".", "_"), fields=fields
    )


class TestAnalysisEngine:
    def test_basic_analysis_detects_added_removed(self):
        source = DatabaseSnapshot(
            version=OdooVersion.V15,
            models={
                "model.a": _model("model.a", {"name": _field("name")}),
                "model.b": _model("model.b", {
                    "name": _field("name"),
                    "specific_b": _field("specific_b", "boolean"),
                }),
            },
        )
        target = DatabaseSnapshot(
            version=OdooVersion.V16,
            models={
                "model.a": _model("model.a", {"name": _field("name")}),
                "model.c": _model("model.c", {
                    "name": _field("name"),
                    "specific_c": _field("specific_c", "many2one", relation="sale.order"),
                }),
            },
        )

        engine = AnalysisEngine(settings=OwlSettings())
        diff = engine.analyze(source, target)

        # model.b and model.c are structurally different enough to not be a rename
        assert diff.total_changes >= 1

    def test_known_rename_detected(self):
        source = DatabaseSnapshot(
            version=OdooVersion.V15,
            models={
                "old.model": _model("old.model", {"name": _field("name")}),
            },
        )
        target = DatabaseSnapshot(
            version=OdooVersion.V16,
            models={
                "new.model": _model("new.model", {"name": _field("name")}),
            },
        )

        engine = AnalysisEngine(
            settings=OwlSettings(),
            known_model_renames={"old.model": "new.model"},
        )
        diff = engine.analyze(source, target)

        assert diff.models_renamed >= 1
        renamed = [c for c in diff.model_changes if c.change_type == ChangeType.RENAMED]
        assert any(c.old_name == "old.model" and c.new_name == "new.model" for c in renamed)

    def test_field_added_and_removed(self):
        source = DatabaseSnapshot(
            version=OdooVersion.V15,
            models={
                "res.partner": _model("res.partner", {
                    "name": _field("name"),
                    "old_field": _field("old_field"),
                }),
            },
        )
        target = DatabaseSnapshot(
            version=OdooVersion.V16,
            models={
                "res.partner": _model("res.partner", {
                    "name": _field("name"),
                    "new_field": _field("new_field"),
                }),
            },
        )

        engine = AnalysisEngine(settings=OwlSettings())
        diff = engine.analyze(source, target)

        # old_field removed, new_field added (or detected as rename)
        assert diff.total_changes > 0

    def test_field_type_change_detected(self):
        source = DatabaseSnapshot(
            version=OdooVersion.V15,
            models={
                "test.model": _model("test.model", {
                    "amount": _field("amount", "integer"),
                }),
            },
        )
        target = DatabaseSnapshot(
            version=OdooVersion.V16,
            models={
                "test.model": _model("test.model", {
                    "amount": _field("amount", "float"),
                }),
            },
        )

        engine = AnalysisEngine(settings=OwlSettings())
        diff = engine.analyze(source, target)

        assert diff.fields_type_changed >= 1
        type_changes = [c for c in diff.field_changes if c.change_type == ChangeType.TYPE_CHANGED]
        assert any(c.field_name == "amount" for c in type_changes)

    def test_empty_snapshots(self):
        source = DatabaseSnapshot(version=OdooVersion.V15)
        target = DatabaseSnapshot(version=OdooVersion.V16)

        engine = AnalysisEngine(settings=OwlSettings())
        diff = engine.analyze(source, target)

        assert diff.total_changes == 0
