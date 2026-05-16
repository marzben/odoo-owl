"""Compare selection field options between two snapshots."""

from __future__ import annotations

import logging

from odoo_shift.core.models import DatabaseSnapshot, SelectionChange

logger = logging.getLogger(__name__)


class SelectionComparator:
    """Compare selection options by (model, field, value) between snapshots."""

    def compare(self, source: DatabaseSnapshot, target: DatabaseSnapshot) -> list[SelectionChange]:
        """Detect selection option changes: added, removed, renamed."""
        changes: list[SelectionChange] = []

        # Index by (model, field, value)
        source_map: dict[tuple[str, str, str], str] = {}
        for opt in source.selection_options:
            source_map[(opt.field_model, opt.field_name, opt.value)] = opt.label

        target_map: dict[tuple[str, str, str], str] = {}
        for opt in target.selection_options:
            target_map[(opt.field_model, opt.field_name, opt.value)] = opt.label

        source_keys = set(source_map.keys())
        target_keys = set(target_map.keys())

        # Also group by (model, field) to detect renames
        source_by_field: dict[tuple[str, str], set[str]] = {}
        for model, field, value in source_keys:
            source_by_field.setdefault((model, field), set()).add(value)

        target_by_field: dict[tuple[str, str], set[str]] = {}
        for model, field, value in target_keys:
            target_by_field.setdefault((model, field), set()).add(value)

        # Added options
        for key in sorted(target_keys - source_keys):
            model, field, value = key
            changes.append(SelectionChange(
                model=model,
                field=field,
                change_type="option_added",
                new_value=value,
            ))

        # Removed options
        for key in sorted(source_keys - target_keys):
            model, field, value = key
            changes.append(SelectionChange(
                model=model,
                field=field,
                change_type="option_removed",
                old_value=value,
            ))

        # Label renamed (same key but different label)
        for key in sorted(source_keys & target_keys):
            if source_map[key] != target_map[key]:
                model, field, value = key
                changes.append(SelectionChange(
                    model=model,
                    field=field,
                    change_type="option_renamed",
                    old_value=f"{value}:{source_map[key]}",
                    new_value=f"{value}:{target_map[key]}",
                ))

        logger.info("Selection comparison: %d changes detected", len(changes))
        return changes
