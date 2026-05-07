"""Version handler registry with transitive rename resolution for multi-hop migrations."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import OdooVersion
from odoo_shift.core.exceptions import VersionError
from odoo_shift.core.models import MigrationOperation

from .base import BaseVersionHandler
from .handlers.v12_to_v13 import V12ToV13Handler
from .handlers.v13_to_v14 import V13ToV14Handler
from .handlers.v14_to_v15 import V14ToV15Handler
from .handlers.v15_to_v16 import V15ToV16Handler
from .handlers.v16_to_v17 import V16ToV17Handler
from .handlers.v17_to_v18 import V17ToV18Handler
from .handlers.v18_to_v19 import V18ToV19Handler

logger = logging.getLogger(__name__)


class VersionRegistry:
    """Registry of all version handlers with multi-hop support.

    For a migration from v14 to v18, this aggregates handlers:
    v14->v15, v15->v16, v16->v17, v17->v18

    Renames are resolved transitively:
    if v15 renames A->B and v17 renames B->C, the net mapping is A->C.
    """

    def __init__(self) -> None:
        self._handlers: dict[tuple[OdooVersion, OdooVersion], BaseVersionHandler] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        for handler_cls in [
            V12ToV13Handler,
            V13ToV14Handler,
            V14ToV15Handler,
            V15ToV16Handler,
            V16ToV17Handler,
            V17ToV18Handler,
            V18ToV19Handler,
        ]:
            handler = handler_cls()
            self._handlers[(handler.source_version, handler.target_version)] = handler

    def register(self, handler: BaseVersionHandler) -> None:
        """Register a custom version handler."""
        key = (handler.source_version, handler.target_version)
        self._handlers[key] = handler

    def get_handler(
        self, source: OdooVersion, target: OdooVersion
    ) -> BaseVersionHandler | None:
        """Get a single-hop handler."""
        return self._handlers.get((source, target))

    def get_version_path(
        self, source: OdooVersion, target: OdooVersion
    ) -> list[BaseVersionHandler]:
        """Get the ordered list of handlers for a multi-hop migration."""
        if source.major >= target.major:
            raise VersionError(
                f"Source version {source.value} must be older than target {target.value}"
            )

        path: list[BaseVersionHandler] = []
        current = source
        while current != target:
            next_major = current.major + 1
            try:
                next_version = OdooVersion(f"{next_major}.0")
            except ValueError:
                raise VersionError(
                    f"No handler path from {current.value} to {target.value}: "
                    f"version {next_major}.0 is not supported"
                )

            handler = self._handlers.get((current, next_version))
            if handler is None:
                raise VersionError(
                    f"No handler registered for {current.value} -> {next_version.value}"
                )
            path.append(handler)
            current = next_version

        return path

    def get_aggregated_model_renames(
        self, source: OdooVersion, target: OdooVersion
    ) -> dict[str, str]:
        """Get transitively resolved model renames across all version hops.

        If v15 renames A->B and v17 renames B->C, returns {A: C}.
        """
        path = self.get_version_path(source, target)
        # net_renames maps original name -> current name
        net_renames: dict[str, str] = {}

        for handler in path:
            step_renames = handler.known_model_renames()
            # Update existing chains
            for original, current in list(net_renames.items()):
                if current in step_renames:
                    net_renames[original] = step_renames[current]
            # Add new renames from this step
            for old, new in step_renames.items():
                if old not in net_renames:
                    net_renames[old] = new

        return net_renames

    def get_aggregated_field_renames(
        self, source: OdooVersion, target: OdooVersion
    ) -> dict[str, dict[str, str]]:
        """Get transitively resolved field renames, accounting for model renames."""
        path = self.get_version_path(source, target)
        # {current_model: {original_field: current_field}}
        net_renames: dict[str, dict[str, str]] = {}
        # Track model name evolution
        model_name_map: dict[str, str] = {}  # original -> current

        for handler in path:
            model_renames = handler.known_model_renames()
            field_renames = handler.known_field_renames()

            # Update model name tracking
            for original, current in list(model_name_map.items()):
                if current in model_renames:
                    new_name = model_renames[current]
                    model_name_map[original] = new_name
                    # Move field renames to new model name
                    if current in net_renames:
                        net_renames[new_name] = net_renames.pop(current)
            for old, new in model_renames.items():
                if old not in model_name_map:
                    model_name_map[old] = new
                    if old in net_renames:
                        net_renames[new] = net_renames.pop(old)

            # Apply field renames
            for model, fld_renames in field_renames.items():
                if model not in net_renames:
                    net_renames[model] = {}
                # Update existing chains
                for orig_field, current_field in list(net_renames[model].items()):
                    if current_field in fld_renames:
                        net_renames[model][orig_field] = fld_renames[current_field]
                # Add new renames
                for old_f, new_f in fld_renames.items():
                    if old_f not in net_renames[model]:
                        net_renames[model][old_f] = new_f

        return net_renames

    def get_all_operations(
        self, source: OdooVersion, target: OdooVersion
    ) -> list[MigrationOperation]:
        """Get all version-specific operations across the migration path."""
        path = self.get_version_path(source, target)
        ops: list[MigrationOperation] = []
        for handler in path:
            ops.extend(handler.pre_operations())
            ops.extend(handler.data_operations())
            ops.extend(handler.post_operations())
        return ops
