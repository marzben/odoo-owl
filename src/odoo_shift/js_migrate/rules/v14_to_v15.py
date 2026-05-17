"""Migration rules from Odoo 14.0 to 15.0 — pre-OWL cleanup."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from ..transforms.base import BaseTransformRule


class UpdateRequirePaths(BaseTransformRule):
    """Update require() paths renamed in v15."""

    name = "update_require_paths_v15"
    description = "Update renamed require() module paths for v15"
    priority = 20
    source_version = OdooVersion.V14
    target_version = OdooVersion.V15

    # Modules renamed between v14 and v15
    RENAMES: dict[str, str] = {
        "web.ControlPanel": "web.SearchPanel",
        "web.data_manager": "web.model",
    }

    def applies_to(self, content: str) -> bool:
        for old in self.RENAMES:
            if old in content:
                return True
        return False

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        for old, new in self.RENAMES.items():
            if old in content:
                content = content.replace(old, new)
                warnings.append(f"Renamed require path: {old} → {new}")
        return content, warnings


class DeprecateJQueryUI(BaseTransformRule):
    """Flag deprecated jQuery UI usage."""

    name = "deprecate_jquery_ui"
    description = "Flag jQuery UI patterns deprecated in v15"
    priority = 30
    source_version = OdooVersion.V14
    target_version = OdooVersion.V15

    def applies_to(self, content: str) -> bool:
        return bool(re.search(r"\$\([^)]*\)\.(sortable|draggable|droppable|datepicker)\(", content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "jQuery UI usage detected (sortable/draggable/datepicker). "
            "These will need replacement in v16+."
        )
        return content, warnings


def get_v14_to_v15_rules() -> list[BaseTransformRule]:
    """Return rules for v14 → v15 migration."""
    return [
        UpdateRequirePaths(),
        DeprecateJQueryUI(),
    ]
