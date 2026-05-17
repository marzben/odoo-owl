"""Migration rules from Odoo 13.0 to 14.0 — OWL introduction."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from ..transforms.base import BaseTransformRule


class FlagOwlComponents(BaseTransformRule):
    """Flag files that already use OWL (introduced in v14)."""

    name = "flag_owl_components"
    description = "Detect early OWL adoption in v14"
    priority = 10
    source_version = OdooVersion.V13
    target_version = OdooVersion.V14

    def applies_to(self, content: str) -> bool:
        return "owl.Component" in content or "extends Component" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "File already uses OWL components. Minimal changes needed for v14."
        )
        return content, warnings


class DeprecateXmlRpc(BaseTransformRule):
    """Flag deprecated XML-RPC patterns."""

    name = "deprecate_xml_rpc"
    description = "Flag deprecated direct XML-RPC usage"
    priority = 40
    source_version = OdooVersion.V13
    target_version = OdooVersion.V14

    def applies_to(self, content: str) -> bool:
        return "xmlrpc" in content.lower() or "jsonrpc" in content.lower()

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "Direct XML-RPC/JSON-RPC usage detected. Use this._rpc() instead."
        )
        return content, warnings


def get_v13_to_v14_rules() -> list[BaseTransformRule]:
    """Return rules for v13 → v14 migration."""
    return [
        FlagOwlComponents(),
        DeprecateXmlRpc(),
    ]
