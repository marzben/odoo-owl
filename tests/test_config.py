"""Tests for configuration system."""

from pathlib import Path
import tempfile

from odoo_shift.config.settings import OwlSettings, load_settings


class TestOwlSettings:
    def test_defaults(self):
        settings = OwlSettings()
        assert settings.database.connect_timeout == 10
        assert settings.analysis.rename_threshold == 0.70
        assert settings.analysis.weights.name_similarity == 0.30
        assert settings.migration.default_mode == "dry_run"
        assert settings.web.port == 8080

    def test_load_from_toml(self):
        toml_content = b"""
[database]
connect_timeout = 30

[analysis]
rename_threshold = 0.80

[web]
port = 9090
"""
        with tempfile.NamedTemporaryFile(suffix=".toml", delete=False) as f:
            f.write(toml_content)
            f.flush()
            settings = load_settings(Path(f.name))

        assert settings.database.connect_timeout == 30
        assert settings.analysis.rename_threshold == 0.80
        assert settings.web.port == 9090
        # Defaults preserved for unset values
        assert settings.migration.default_mode == "dry_run"

    def test_load_nonexistent_file(self):
        settings = load_settings(Path("/nonexistent/owl.toml"))
        # Should return defaults
        assert settings.database.connect_timeout == 10

    def test_weights_sum_to_one(self):
        w = OwlSettings().analysis.weights
        total = (
            w.name_similarity + w.same_ttype + w.same_relation
            + w.xmlid_similarity + w.same_attributes
        )
        assert abs(total - 1.0) < 0.001
