"""Compare fields between source and target snapshots."""

from __future__ import annotations

import logging
from typing import Any

from odoo_shift.core.enums import ChangeType, MatchConfidence, Severity
from odoo_shift.core.models import DatabaseSnapshot, FieldChange, OdooFieldInfo

logger = logging.getLogger(__name__)


class FieldComparator:
    """Compares fields within matching models between two snapshots."""

    def __init__(
        self,
        known_field_renames: dict[str, dict[str, str]] | None = None,
        model_rename_map: dict[str, str] | None = None,
    ) -> None:
        # known_field_renames: {model: {old_field: new_field}}
        self.known_field_renames = known_field_renames or {}
        # model_rename_map: {old_model: new_model}
        self.model_rename_map = model_rename_map or {}

    def compare(
        self, source: DatabaseSnapshot, target: DatabaseSnapshot
    ) -> list[FieldChange]:
        """Compare fields across all matching models."""
        changes: list[FieldChange] = []

        # Build model pairs (source_model -> target_model)
        pairs: list[tuple[str, str]] = []

        # Exact matches
        for model_name in source.models:
            if model_name in target.models:
                pairs.append((model_name, model_name))

        # Renamed models
        for old_name, new_name in self.model_rename_map.items():
            if old_name in source.models and new_name in target.models:
                pairs.append((old_name, new_name))

        for src_model, tgt_model in pairs:
            src_fields = source.models[src_model].fields
            tgt_fields = target.models[tgt_model].fields

            model_renames = self.known_field_renames.get(tgt_model, {})
            # Also check under old model name
            model_renames = {
                **self.known_field_renames.get(src_model, {}),
                **model_renames,
            }

            model_changes = self._compare_model_fields(
                tgt_model, src_fields, tgt_fields, model_renames
            )
            changes.extend(model_changes)

        logger.info("Field comparison: %d changes across %d model pairs", len(changes), len(pairs))
        return changes

    def _compare_model_fields(
        self,
        model: str,
        src_fields: dict[str, OdooFieldInfo],
        tgt_fields: dict[str, OdooFieldInfo],
        known_renames: dict[str, str],
    ) -> list[FieldChange]:
        changes: list[FieldChange] = []
        src_names = set(src_fields.keys())
        tgt_names = set(tgt_fields.keys())

        renamed_src: set[str] = set()
        renamed_tgt: set[str] = set()

        # Apply known renames
        for old_name, new_name in known_renames.items():
            if old_name in src_names and new_name in tgt_names:
                changes.append(FieldChange(
                    model=model,
                    field_name=new_name,
                    change_type=ChangeType.RENAMED,
                    severity=Severity.WARNING,
                    confidence=MatchConfidence.EXACT,
                    old_name=old_name,
                    new_name=new_name,
                    rename_score=1.0,
                    source_field=src_fields[old_name],
                    target_field=tgt_fields[new_name],
                    details=f"Known rename: {old_name} -> {new_name}",
                ))
                renamed_src.add(old_name)
                renamed_tgt.add(new_name)

        # Removed fields
        for name in sorted(src_names - tgt_names - renamed_src):
            changes.append(FieldChange(
                model=model,
                field_name=name,
                change_type=ChangeType.REMOVED,
                severity=Severity.WARNING,
                source_field=src_fields[name],
                details=f"Field {model}.{name} removed",
            ))

        # Added fields
        for name in sorted(tgt_names - src_names - renamed_tgt):
            changes.append(FieldChange(
                model=model,
                field_name=name,
                change_type=ChangeType.ADDED,
                severity=Severity.INFO,
                target_field=tgt_fields[name],
                details=f"Field {model}.{name} added",
            ))

        # Modified fields (same name in both)
        for name in sorted(src_names & tgt_names):
            src_f = src_fields[name]
            tgt_f = tgt_fields[name]
            field_changes = self._compare_field_attributes(model, name, src_f, tgt_f)
            changes.extend(field_changes)

        return changes

    def _compare_field_attributes(
        self,
        model: str,
        field_name: str,
        src: OdooFieldInfo,
        tgt: OdooFieldInfo,
    ) -> list[FieldChange]:
        changes: list[FieldChange] = []

        # Type change
        if src.ttype != tgt.ttype:
            changes.append(FieldChange(
                model=model,
                field_name=field_name,
                change_type=ChangeType.TYPE_CHANGED,
                severity=Severity.ERROR,
                old_ttype=src.ttype,
                new_ttype=tgt.ttype,
                old_column_type=src.column_type,
                new_column_type=tgt.column_type,
                source_field=src,
                target_field=tgt,
                details=f"Type changed: {src.ttype} -> {tgt.ttype}",
            ))

        # Check other attribute changes
        attrs_to_check: list[tuple[str, str]] = [
            ("required", "required"),
            ("stored", "stored"),
            ("index", "index"),
            ("relation", "relation"),
            ("translate", "translate"),
        ]

        for attr_name, label in attrs_to_check:
            old_val = getattr(src, attr_name)
            new_val = getattr(tgt, attr_name)
            if old_val != new_val:
                sev = Severity.WARNING
                if attr_name == "required" and new_val:
                    sev = Severity.ERROR  # Becoming required can break data
                changes.append(FieldChange(
                    model=model,
                    field_name=field_name,
                    change_type=ChangeType.MODIFIED,
                    severity=sev,
                    attribute=label,
                    old_value=old_val,
                    new_value=new_val,
                    source_field=src,
                    target_field=tgt,
                    details=f"{label} changed: {old_val} -> {new_val}",
                ))

        return changes
