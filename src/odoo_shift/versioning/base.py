"""Base class for version-specific migration handlers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from odoo_shift.core.enums import OdooVersion
from odoo_shift.core.models import MigrationOperation


class BaseVersionHandler(ABC):
    """Abstract base for version-specific migration handlers.

    Each handler covers one version hop (e.g., v15 -> v16) and provides:
    - Known model renames
    - Known field renames
    - Pre/data/post operations specific to that version transition
    """

    @property
    @abstractmethod
    def source_version(self) -> OdooVersion:
        """Source version this handler migrates FROM."""

    @property
    @abstractmethod
    def target_version(self) -> OdooVersion:
        """Target version this handler migrates TO."""

    def known_model_renames(self) -> dict[str, str]:
        """Return dict of {old_model_name: new_model_name} for this version hop."""
        return {}

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        """Return dict of {model: {old_field: new_field}} for this version hop."""
        return {}

    def pre_operations(self) -> list[MigrationOperation]:
        """Operations to run before the main schema migration."""
        return []

    def data_operations(self) -> list[MigrationOperation]:
        """Data migration operations specific to this version transition."""
        return []

    def post_operations(self) -> list[MigrationOperation]:
        """Operations to run after the main migration (cleanup, constraints)."""
        return []

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.source_version.value}->{self.target_version.value}>"
