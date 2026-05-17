"""Base class for transformation rules."""

from __future__ import annotations

from abc import ABC, abstractmethod

from odoo_shift.core.enums import OdooVersion


class BaseTransformRule(ABC):
    """Abstract base class for a single transformation rule.

    Each rule transforms a specific pattern in the source code.
    Rules are applied in priority order (lower number = applied first).
    """

    name: str = "unnamed_rule"
    description: str = ""
    priority: int = 50
    source_version: OdooVersion = OdooVersion.V15
    target_version: OdooVersion = OdooVersion.V16

    @abstractmethod
    def applies_to(self, content: str) -> bool:
        """Check if this rule should be applied to the given content."""
        ...

    @abstractmethod
    def apply(self, content: str) -> tuple[str, list[str]]:
        """Apply the transformation rule.

        Returns:
            Tuple of (transformed_content, list_of_warnings)
        """
        ...

    @property
    def confidence_contribution(self) -> float:
        """How much confidence this rule adds when successfully applied.

        Default is 0.1. Override for rules that cover major transformations.
        """
        return 0.1
