"""Migration rules from Odoo 12.0 to 13.0 — minor JS changes."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from ..transforms.base import BaseTransformRule


class RemoveIncludeMixin(BaseTransformRule):
    """Remove deprecated include() mixin pattern."""

    name = "remove_include_mixin"
    description = "Remove Widget.include() pattern deprecated in v13"
    priority = 20
    source_version = OdooVersion.V12
    target_version = OdooVersion.V13

    def applies_to(self, content: str) -> bool:
        return ".include(" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "Widget.include() found. This monkey-patching pattern needs manual review."
        )
        return content, warnings


class DeprecateWebClient(BaseTransformRule):
    """Flag deprecated web.WebClient usage."""

    name = "deprecate_web_client"
    description = "Flag deprecated web.WebClient direct usage"
    priority = 30
    source_version = OdooVersion.V12
    target_version = OdooVersion.V13

    def applies_to(self, content: str) -> bool:
        return "web.WebClient" in content or "WebClient" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "Direct WebClient usage is deprecated. Consider using services instead."
        )
        return content, warnings


def get_v12_to_v13_rules() -> list[BaseTransformRule]:
    """Return rules for v12 → v13 migration."""
    return [
        RemoveIncludeMixin(),
        DeprecateWebClient(),
    ]
