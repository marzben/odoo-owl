"""Main analysis engine that orchestrates snapshot comparison."""

from __future__ import annotations

import logging

from odoo_shift.core.enums import ChangeType
from odoo_shift.core.events import Event, EventBus, EventType
from odoo_shift.core.models import DatabaseSnapshot, FieldChange, SchemaDiff
from odoo_shift.config.settings import OwlSettings, AnalysisWeights

from .comparators.model_comparator import ModelComparator
from .comparators.field_comparator import FieldComparator
from .comparators.table_comparator import TableComparator
from .comparators.xmlid_comparator import XmlIdComparator
from .comparators.menu_comparator import MenuComparator
from .comparators.action_comparator import ActionComparator
from .comparators.security_comparator import SecurityComparator
from .comparators.view_comparator import ViewComparator
from .comparators.selection_comparator import SelectionComparator
from .comparators.computed_comparator import ComputedComparator
from .heuristics.rename_detector import RenameDetector
from .heuristics.merge_detector import MergeDetector

logger = logging.getLogger(__name__)


class AnalysisEngine:
    """Orchestrates the full schema analysis between two snapshots.

    Steps:
    1. Compare XML IDs to detect entity identity changes
    2. Compare models (exact match + known renames)
    3. Run heuristic rename detection on unmatched models
    4. Compare fields within matched models
    5. Run heuristic field rename detection
    6. Compare raw PostgreSQL tables
    7. Aggregate results into SchemaDiff
    """

    def __init__(
        self,
        settings: OwlSettings | None = None,
        known_model_renames: dict[str, str] | None = None,
        known_field_renames: dict[str, dict[str, str]] | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self.settings = settings
        self.known_model_renames = known_model_renames or {}
        self.known_field_renames = known_field_renames or {}
        self.bus = event_bus or EventBus()

        # Configure from settings
        analysis_cfg = settings.analysis if settings else None
        weights = analysis_cfg.weights if analysis_cfg else AnalysisWeights()
        threshold = analysis_cfg.rename_threshold if analysis_cfg else 0.70
        confirm = analysis_cfg.rename_confirm_threshold if analysis_cfg else 0.50

        self.rename_detector = RenameDetector(
            weights=weights,
            rename_threshold=threshold,
            confirm_threshold=confirm,
        )
        self.merge_detector = MergeDetector()

    def analyze(
        self,
        source: DatabaseSnapshot,
        target: DatabaseSnapshot,
    ) -> SchemaDiff:
        """Run the full analysis pipeline."""
        self.bus.emit(Event(
            type=EventType.ANALYSIS_STARTED,
            message=f"Analyzing {source.version.value} -> {target.version.value}",
        ))

        # 1. XML ID comparison
        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing XML IDs..."))
        xmlid_comp = XmlIdComparator()
        xmlid_diff = xmlid_comp.compare(source, target)
        xmlid_renames = xmlid_diff.get_renames_by_model()

        # Merge known renames with xmlid-discovered renames (known takes priority)
        all_model_renames = {**xmlid_renames, **self.known_model_renames}

        # 2. Model comparison
        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing models..."))
        model_comp = ModelComparator(known_renames=all_model_renames)
        model_changes = model_comp.compare(source, target)

        # 3. Heuristic rename detection for unmatched models
        renamed_old = {c.old_name for c in model_changes if c.change_type == ChangeType.RENAMED and c.old_name}
        renamed_new = {c.new_name for c in model_changes if c.change_type == ChangeType.RENAMED and c.new_name}
        removed = [c.model for c in model_changes if c.change_type == ChangeType.REMOVED]
        added = [c.model for c in model_changes if c.change_type == ChangeType.ADDED]

        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Detecting model renames..."))
        heuristic_renames = self.rename_detector.detect_model_renames(
            removed, added, source, target
        )
        if heuristic_renames:
            # Remove matched from added/removed, add rename entries
            heur_old = {c.old_name for c in heuristic_renames}
            heur_new = {c.new_name for c in heuristic_renames}
            model_changes = [
                c for c in model_changes
                if not (c.change_type == ChangeType.REMOVED and c.model in heur_old)
                and not (c.change_type == ChangeType.ADDED and c.model in heur_new)
            ]
            model_changes.extend(heuristic_renames)
            all_model_renames.update({c.old_name: c.new_name for c in heuristic_renames if c.old_name and c.new_name})

        # Build rename map for field comparison
        model_rename_map = {
            c.old_name: c.new_name
            for c in model_changes
            if c.change_type == ChangeType.RENAMED and c.old_name and c.new_name
        }

        # 4. Field comparison
        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing fields..."))
        field_comp = FieldComparator(
            known_field_renames=self.known_field_renames,
            model_rename_map=model_rename_map,
        )
        field_changes = field_comp.compare(source, target)

        # 5. Heuristic field rename detection
        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Detecting field renames..."))
        field_changes = self._detect_field_renames(field_changes, source, target, model_rename_map)

        # 6. Table comparison
        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing tables..."))
        table_renames = {
            source.models[old].table_name: target.models[new].table_name
            for old, new in model_rename_map.items()
            if old in source.models and new in target.models
        }
        table_comp = TableComparator(known_table_renames=table_renames)
        table_changes = table_comp.compare(source, target)

        # 7. Extended comparisons (menus, actions, security, views, selections, computed)
        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing menus..."))
        menu_changes = MenuComparator().compare(source, target)

        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing actions..."))
        action_changes = ActionComparator().compare(source, target)

        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing security..."))
        security_changes = SecurityComparator().compare(source, target)

        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing views..."))
        view_changes = ViewComparator().compare(source, target)

        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing selections..."))
        selection_changes = SelectionComparator().compare(source, target)

        self.bus.emit(Event(type=EventType.ANALYSIS_PROGRESS, message="Comparing computed fields..."))
        computed_field_changes = ComputedComparator().compare(source, target)

        # 8. Build SchemaDiff
        diff = SchemaDiff(
            source_version=source.version,
            target_version=target.version,
            model_changes=model_changes,
            field_changes=field_changes,
            table_changes=table_changes,
            menu_changes=menu_changes,
            action_changes=action_changes,
            security_changes=security_changes,
            view_changes=view_changes,
            selection_changes=selection_changes,
            computed_field_changes=computed_field_changes,
            models_added=sum(1 for c in model_changes if c.change_type == ChangeType.ADDED),
            models_removed=sum(1 for c in model_changes if c.change_type == ChangeType.REMOVED),
            models_renamed=sum(1 for c in model_changes if c.change_type == ChangeType.RENAMED),
            fields_added=sum(1 for c in field_changes if c.change_type == ChangeType.ADDED),
            fields_removed=sum(1 for c in field_changes if c.change_type == ChangeType.REMOVED),
            fields_renamed=sum(1 for c in field_changes if c.change_type == ChangeType.RENAMED),
            fields_type_changed=sum(1 for c in field_changes if c.change_type == ChangeType.TYPE_CHANGED),
        )

        self.bus.emit(Event(
            type=EventType.ANALYSIS_COMPLETED,
            message=f"Analysis complete: {diff.total_changes} changes detected",
            data={"total_changes": diff.total_changes},
        ))

        return diff

    def _detect_field_renames(
        self,
        field_changes: list[FieldChange],
        source: DatabaseSnapshot,
        target: DatabaseSnapshot,
        model_rename_map: dict[str, str],
    ) -> list[FieldChange]:
        """Run heuristic rename detection on removed/added fields per model."""
        # Group removed/added fields by model
        removed_by_model: dict[str, dict[str, object]] = {}
        added_by_model: dict[str, dict[str, object]] = {}

        for fc in field_changes:
            if fc.change_type == ChangeType.REMOVED and fc.source_field:
                removed_by_model.setdefault(fc.model, {})[fc.field_name] = fc.source_field
            elif fc.change_type == ChangeType.ADDED and fc.target_field:
                added_by_model.setdefault(fc.model, {})[fc.field_name] = fc.target_field

        heuristic_renames: list[FieldChange] = []
        matched_removed: set[tuple[str, str]] = set()
        matched_added: set[tuple[str, str]] = set()

        for model in set(removed_by_model) & set(added_by_model):
            renames = self.rename_detector.detect_field_renames(
                model, removed_by_model[model], added_by_model[model]
            )
            for r in renames:
                matched_removed.add((model, r.old_name))
                matched_added.add((model, r.new_name))
            heuristic_renames.extend(renames)

        # Filter out matched removed/added, add renames
        result = [
            fc for fc in field_changes
            if not (fc.change_type == ChangeType.REMOVED and (fc.model, fc.field_name) in matched_removed)
            and not (fc.change_type == ChangeType.ADDED and (fc.model, fc.field_name) in matched_added)
        ]
        result.extend(heuristic_renames)
        return result
