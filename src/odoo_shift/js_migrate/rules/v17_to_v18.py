"""Migration rules from Odoo 17.0 to 18.0 — OWL 2 refinements."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from ..transforms.base import BaseTransformRule


class UpdateImportPaths(BaseTransformRule):
    """Update import paths reorganized in v18."""

    name = "update_import_paths_v18"
    description = "Update module import paths renamed in v18"
    priority = 10
    source_version = OdooVersion.V17
    target_version = OdooVersion.V18

    # Known path changes in v18
    RENAMES: dict[str, str] = {
        "@web/core/utils/hooks": "@web/core/utils/hooks",
        "@web/views/fields/field": "@web/views/fields/standard_field_props",
    }

    def applies_to(self, content: str) -> bool:
        for old in self.RENAMES:
            if old in content:
                return True
        return False

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        for old, new in self.RENAMES.items():
            if old in content and old != new:
                content = content.replace(old, new)
                warnings.append(f"Updated import path: {old} → {new}")
        return content, warnings


class UseServicePattern(BaseTransformRule):
    """Ensure consistent useService() patterns for v18."""

    name = "use_service_pattern_v18"
    description = "Standardize useService() declarations for v18"
    priority = 30
    source_version = OdooVersion.V17
    target_version = OdooVersion.V18

    def applies_to(self, content: str) -> bool:
        return "useService" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Ensure services are declared in setup()
        # Check if useService is called outside setup
        setup_match = re.search(r"setup\s*\(\)\s*\{", content)
        if not setup_match:
            if "useService" in content:
                warnings.append(
                    "useService() calls found but no setup() method. "
                    "Services must be initialized in setup()."
                )

        return content, warnings


class DeprecatedHooksCleanup(BaseTransformRule):
    """Clean up deprecated hook patterns in v18."""

    name = "deprecated_hooks_cleanup"
    description = "Update deprecated hook imports and patterns for v18"
    priority = 40
    source_version = OdooVersion.V17
    target_version = OdooVersion.V18

    def applies_to(self, content: str) -> bool:
        return "useListener" in content or "useBus" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        if "useListener" in content:
            warnings.append(
                "useListener is deprecated in v18. "
                "Use t-on-* directives in template or addEventListener in onMounted."
            )

        if "useBus" in content:
            warnings.append(
                "useBus usage detected. Verify it matches the v18 API signature."
            )

        return content, warnings


def get_v17_to_v18_rules() -> list[BaseTransformRule]:
    """Return rules for v17 → v18 migration (OWL 2 refinements)."""
    return [
        UpdateImportPaths(),
        UseServicePattern(),
        DeprecatedHooksCleanup(),
    ]
