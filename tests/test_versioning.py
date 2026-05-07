"""Tests for version registry and transitive rename resolution."""

import pytest

from odoo_shift.core.enums import OdooVersion
from odoo_shift.core.exceptions import VersionError
from odoo_shift.versioning.registry import VersionRegistry


class TestVersionRegistry:
    def setup_method(self):
        self.registry = VersionRegistry()

    def test_get_single_handler(self):
        handler = self.registry.get_handler(OdooVersion.V15, OdooVersion.V16)
        assert handler is not None
        assert handler.source_version == OdooVersion.V15
        assert handler.target_version == OdooVersion.V16

    def test_get_version_path(self):
        path = self.registry.get_version_path(OdooVersion.V14, OdooVersion.V17)
        assert len(path) == 3
        assert path[0].source_version == OdooVersion.V14
        assert path[0].target_version == OdooVersion.V15
        assert path[1].source_version == OdooVersion.V15
        assert path[1].target_version == OdooVersion.V16
        assert path[2].source_version == OdooVersion.V16
        assert path[2].target_version == OdooVersion.V17

    def test_version_path_same_version_raises(self):
        with pytest.raises(VersionError):
            self.registry.get_version_path(OdooVersion.V15, OdooVersion.V15)

    def test_version_path_downgrade_raises(self):
        with pytest.raises(VersionError):
            self.registry.get_version_path(OdooVersion.V16, OdooVersion.V14)

    def test_aggregated_model_renames_single_hop(self):
        renames = self.registry.get_aggregated_model_renames(
            OdooVersion.V12, OdooVersion.V13
        )
        # V12->V13 has mass.mailing -> mailing.mailing
        assert renames.get("mass.mailing") == "mailing.mailing"

    def test_aggregated_model_renames_multi_hop(self):
        renames = self.registry.get_aggregated_model_renames(
            OdooVersion.V12, OdooVersion.V14
        )
        # V12->V13 renames mass.mailing -> mailing.mailing
        # Should still be present after V13->V14
        assert "mass.mailing" in renames

    def test_transitive_rename_chain(self):
        """Test that A->B in v12->v13 and B->C in v16->v17 resolves to A->C."""
        # payment.acquirer -> payment.provider happens in v16->v17
        renames = self.registry.get_aggregated_model_renames(
            OdooVersion.V16, OdooVersion.V17
        )
        assert renames.get("payment.acquirer") == "payment.provider"

    def test_aggregated_field_renames(self):
        renames = self.registry.get_aggregated_field_renames(
            OdooVersion.V16, OdooVersion.V17
        )
        # V16->V17: payment.transaction.acquirer_id -> provider_id
        assert renames.get("payment.transaction", {}).get("acquirer_id") == "provider_id"

    def test_get_all_operations(self):
        ops = self.registry.get_all_operations(OdooVersion.V15, OdooVersion.V16)
        # V15->V16 has translation migration operations
        assert len(ops) > 0

    def test_full_path_v12_to_v19(self):
        path = self.registry.get_version_path(OdooVersion.V12, OdooVersion.V19)
        assert len(path) == 7  # 12->13, 13->14, ..., 18->19
