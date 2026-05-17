"""Migration rules from Odoo 16.0 to 17.0 — OWL 1 → OWL 2."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from ..transforms.base import BaseTransformRule


class PatchToHook(BaseTransformRule):
    """Convert Component.patch() to proper hook patterns."""

    name = "patch_to_hook"
    description = "Convert Component.patch() to hook-based patterns in OWL 2"
    priority = 20
    source_version = OdooVersion.V16
    target_version = OdooVersion.V17

    def applies_to(self, content: str) -> bool:
        return ".patch(" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "Component.patch() is deprecated in OWL 2. "
            "Use hooks or inheritance instead. Manual review required."
        )
        return content, warnings


class SetupInConstructor(BaseTransformRule):
    """Ensure setup() is used instead of constructor for initialization."""

    name = "setup_in_constructor"
    description = "Move constructor logic to setup() for OWL 2 compliance"
    priority = 30
    source_version = OdooVersion.V16
    target_version = OdooVersion.V17

    def applies_to(self, content: str) -> bool:
        return bool(re.search(r"constructor\s*\([^)]*\)\s*\{", content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "Constructor found in OWL component. In OWL 2, use setup() instead. "
            "super() calls in constructor are OK for class inheritance."
        )
        return content, warnings


class UseStateReactive(BaseTransformRule):
    """Ensure useState() is used for reactive state."""

    name = "use_state_reactive"
    description = "Convert this.state = {...} to useState() pattern"
    priority = 40
    source_version = OdooVersion.V16
    target_version = OdooVersion.V17

    def applies_to(self, content: str) -> bool:
        return bool(re.search(r"this\.state\s*=\s*\{", content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Replace this.state = {} with this.state = useState({})
        content = re.sub(
            r"this\.state\s*=\s*(\{)",
            r"this.state = useState(\1",
            content,
        )

        # Find the matching closing brace and add )
        # This is a simplification — complex state objects need manual review
        content = re.sub(
            r"(this\.state\s*=\s*useState\(\{[^}]*)\}(\s*;)",
            r"\1})\2",
            content,
        )

        warnings.append(
            "Wrapped state initialization in useState(). "
            "Ensure 'useState' is imported from '@odoo/owl'."
        )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


class TSetSlotUpdate(BaseTransformRule):
    """Update t-set slot syntax for OWL 2."""

    name = "t_set_slot_update"
    description = "Update slot syntax to t-set-slot for OWL 2"
    priority = 50
    source_version = OdooVersion.V16
    target_version = OdooVersion.V17

    def applies_to(self, content: str) -> bool:
        return "t-slot" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "Slot syntax may need updates for OWL 2. Review t-slot and t-set-slot usage."
        )
        return content, warnings


class OnchangeToWillUpdateProps(BaseTransformRule):
    """Convert onchange patterns to willUpdateProps."""

    name = "onchange_to_will_update_props"
    description = "Convert component prop watching to onWillUpdateProps hook"
    priority = 45
    source_version = OdooVersion.V16
    target_version = OdooVersion.V17

    def applies_to(self, content: str) -> bool:
        return "onWillUpdateProps" in content or "willUpdateProps" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        # Rename if old hook name is used
        if "willUpdateProps" in content and "onWillUpdateProps" not in content:
            content = content.replace("willUpdateProps", "onWillUpdateProps")
            warnings.append("Renamed willUpdateProps to onWillUpdateProps")
        return content, warnings


def get_v16_to_v17_rules() -> list[BaseTransformRule]:
    """Return rules for v16 → v17 migration (OWL 1 → OWL 2)."""
    return [
        PatchToHook(),
        SetupInConstructor(),
        UseStateReactive(),
        TSetSlotUpdate(),
        OnchangeToWillUpdateProps(),
    ]
