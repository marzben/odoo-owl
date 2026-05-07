"""Compare models between source and target snapshots."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import ChangeType, MatchConfidence, Severity
from odoo_shift.core.models import DatabaseSnapshot, ModelChange

logger = logging.getLogger(__name__)


class ModelComparator:
    """Compares models between two snapshots to find added/removed/renamed models."""

    def __init__(
        self,
        known_renames: dict[str, str] | None = None,
    ) -> None:
        self.known_renames = known_renames or {}

    def compare(
        self, source: DatabaseSnapshot, target: DatabaseSnapshot
    ) -> list[ModelChange]:
        """Compare models and return a list of changes."""
        changes: list[ModelChange] = []

        source_models = set(source.models.keys())
        target_models = set(target.models.keys())

        # Apply known renames first
        renamed_source: set[str] = set()
        renamed_target: set[str] = set()

        for old_name, new_name in self.known_renames.items():
            if old_name in source_models and new_name in target_models:
                changes.append(ModelChange(
                    model=new_name,
                    change_type=ChangeType.RENAMED,
                    severity=Severity.WARNING,
                    confidence=MatchConfidence.EXACT,
                    old_name=old_name,
                    new_name=new_name,
                    old_table=source.models[old_name].table_name,
                    new_table=target.models[new_name].table_name,
                    details=f"Known rename: {old_name} -> {new_name}",
                ))
                renamed_source.add(old_name)
                renamed_target.add(new_name)

        # Models only in source = removed
        for model_name in sorted(source_models - target_models - renamed_source):
            changes.append(ModelChange(
                model=model_name,
                change_type=ChangeType.REMOVED,
                severity=Severity.WARNING,
                old_name=model_name,
                old_table=source.models[model_name].table_name,
                details=f"Model {model_name} exists in source but not in target",
            ))

        # Models only in target = added
        for model_name in sorted(target_models - source_models - renamed_target):
            changes.append(ModelChange(
                model=model_name,
                change_type=ChangeType.ADDED,
                severity=Severity.INFO,
                new_name=model_name,
                new_table=target.models[model_name].table_name,
                details=f"Model {model_name} exists in target but not in source",
            ))

        # Models in both = check for modifications (field-level changes handled separately)
        for model_name in sorted(source_models & target_models - renamed_source):
            src = source.models[model_name]
            tgt = target.models[model_name]
            if src.table_name != tgt.table_name:
                changes.append(ModelChange(
                    model=model_name,
                    change_type=ChangeType.MODIFIED,
                    severity=Severity.WARNING,
                    old_table=src.table_name,
                    new_table=tgt.table_name,
                    details=f"Table name changed: {src.table_name} -> {tgt.table_name}",
                ))

        logger.info(
            "Model comparison: %d added, %d removed, %d renamed",
            sum(1 for c in changes if c.change_type == ChangeType.ADDED),
            sum(1 for c in changes if c.change_type == ChangeType.REMOVED),
            sum(1 for c in changes if c.change_type == ChangeType.RENAMED),
        )

        return changes
