"""Tests for heuristic rename detection."""

from odoo_shift.core.enums import ChangeType, MatchConfidence, OdooVersion
from odoo_shift.core.models import (
    DatabaseSnapshot,
    OdooFieldInfo,
    OdooModelInfo,
)
from odoo_shift.analysis.heuristics.rename_detector import RenameDetector
from odoo_shift.analysis.heuristics.merge_detector import MergeDetector
from odoo_shift.analysis.heuristics.scoring import confidence_label, weighted_score
from odoo_shift.config.settings import AnalysisWeights


def _make_field(name: str, ttype: str = "char", relation: str | None = None, **kw) -> OdooFieldInfo:
    return OdooFieldInfo(name=name, model="test.model", ttype=ttype, relation=relation, **kw)


def _make_model(name: str, fields: dict[str, OdooFieldInfo] | None = None) -> OdooModelInfo:
    return OdooModelInfo(
        name=name,
        model=name,
        table_name=name.replace(".", "_"),
        fields=fields or {},
    )


class TestRenameDetector:
    def setup_method(self):
        self.detector = RenameDetector(
            rename_threshold=0.70,
            confirm_threshold=0.50,
        )

    def test_field_rename_same_type_similar_name(self):
        """Fields with similar names and same type should be matched."""
        removed = {
            "partner_id": _make_field("partner_id", "many2one", relation="res.partner"),
        }
        added = {
            "partner_contact_id": _make_field("partner_contact_id", "many2one", relation="res.partner"),
        }
        results = self.detector.detect_field_renames("test.model", removed, added)
        assert len(results) == 1
        assert results[0].old_name == "partner_id"
        assert results[0].new_name == "partner_contact_id"
        assert results[0].rename_score is not None
        assert results[0].rename_score >= 0.50

    def test_field_rename_different_type_low_score(self):
        """Fields with different types should score lower."""
        removed = {
            "amount": _make_field("amount", "float"),
        }
        added = {
            "amount_total": _make_field("amount_total", "char"),
        }
        results = self.detector.detect_field_renames("test.model", removed, added)
        # Should still detect but with lower confidence
        for r in results:
            assert r.rename_score < 0.90

    def test_field_rename_no_match(self):
        """Completely different fields should not match."""
        removed = {
            "xyz_field": _make_field("xyz_field", "boolean"),
        }
        added = {
            "abc_other": _make_field("abc_other", "many2one", relation="sale.order"),
        }
        results = self.detector.detect_field_renames("test.model", removed, added)
        # Should either not match or match with very low confidence
        for r in results:
            assert r.confidence != MatchConfidence.HIGH

    def test_model_rename_detection(self):
        """Models with similar names and shared fields should be matched."""
        source = DatabaseSnapshot(
            version=OdooVersion.V15,
            models={
                "hr.leave": _make_model("hr.leave", {
                    "employee_id": _make_field("employee_id", "many2one"),
                    "date_from": _make_field("date_from", "datetime"),
                    "date_to": _make_field("date_to", "datetime"),
                    "state": _make_field("state", "selection"),
                }),
            },
        )
        target = DatabaseSnapshot(
            version=OdooVersion.V16,
            models={
                "hr.time.off": _make_model("hr.time.off", {
                    "employee_id": _make_field("employee_id", "many2one"),
                    "date_from": _make_field("date_from", "datetime"),
                    "date_to": _make_field("date_to", "datetime"),
                    "state": _make_field("state", "selection"),
                }),
            },
        )
        results = self.detector.detect_model_renames(
            ["hr.leave"], ["hr.time.off"], source, target
        )
        assert len(results) == 1
        assert results[0].old_name == "hr.leave"
        assert results[0].new_name == "hr.time.off"

    def test_empty_inputs(self):
        """Empty inputs should return empty results."""
        assert self.detector.detect_field_renames("test", {}, {}) == []
        source = DatabaseSnapshot(version=OdooVersion.V15)
        target = DatabaseSnapshot(version=OdooVersion.V16)
        assert self.detector.detect_model_renames([], [], source, target) == []


class TestMergeDetector:
    def test_detect_merge(self):
        """Two removed models with overlapping fields in one added model."""
        detector = MergeDetector(min_overlap=0.50)
        source = DatabaseSnapshot(
            version=OdooVersion.V15,
            models={
                "model.a": _make_model("model.a", {
                    "name": _make_field("name", "char"),
                    "value": _make_field("value", "float"),
                    "partner_id": _make_field("partner_id", "many2one"),
                }),
                "model.b": _make_model("model.b", {
                    "name": _make_field("name", "char"),
                    "amount": _make_field("amount", "float"),
                    "partner_id": _make_field("partner_id", "many2one"),
                }),
            },
        )
        target = DatabaseSnapshot(
            version=OdooVersion.V16,
            models={
                "model.merged": _make_model("model.merged", {
                    "name": _make_field("name", "char"),
                    "value": _make_field("value", "float"),
                    "amount": _make_field("amount", "float"),
                    "partner_id": _make_field("partner_id", "many2one"),
                }),
            },
        )
        results = detector.detect_merges(
            ["model.a", "model.b"], ["model.merged"], source, target
        )
        assert len(results) == 1
        assert set(results[0].source_models) == {"model.a", "model.b"}
        assert results[0].target_model == "model.merged"


class TestScoring:
    def test_weighted_score(self):
        scores = {"a": 1.0, "b": 0.5}
        weights = {"a": 0.6, "b": 0.4}
        result = weighted_score(scores, weights)
        assert abs(result - 0.8) < 0.001

    def test_confidence_label(self):
        assert confidence_label(0.85) == "high"
        assert confidence_label(0.60) == "medium"
        assert confidence_label(0.30) == "low"
        assert confidence_label(0.0) == "none"
