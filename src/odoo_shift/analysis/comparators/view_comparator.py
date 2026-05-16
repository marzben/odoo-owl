"""Compare view definitions between two snapshots."""

from __future__ import annotations

import logging
import re

from odoo_shift.core.models import DatabaseSnapshot, ViewChange

logger = logging.getLogger(__name__)

# Regex to extract field names from arch XML snippets
_FIELD_PATTERN = re.compile(r'<field\s+name=["\']([^"\']+)["\']', re.IGNORECASE)
_XPATH_PATTERN = re.compile(r'expr=["\']([^"\']+)["\']', re.IGNORECASE)


class ViewComparator:
    """Compare view definitions between snapshots.

    Parses arch_db XML snippets to detect field additions/removals
    and attribute changes in views.
    """

    def compare(self, source: DatabaseSnapshot, target: DatabaseSnapshot) -> list[ViewChange]:
        """Detect view changes by XML ID."""
        changes: list[ViewChange] = []

        source_views = {v.xmlid: v for v in source.views if v.xmlid}
        target_views = {v.xmlid: v for v in target.views if v.xmlid}

        source_ids = set(source_views.keys())
        target_ids = set(target_views.keys())

        # Added views
        for xmlid in sorted(target_ids - source_ids):
            tv = target_views[xmlid]
            changes.append(ViewChange(
                xmlid=xmlid,
                model=tv.model,
                change_type="view_added",
                details=f"New {tv.type} view: {tv.name}",
            ))

        # Removed views
        for xmlid in sorted(source_ids - target_ids):
            sv = source_views[xmlid]
            changes.append(ViewChange(
                xmlid=xmlid,
                model=sv.model,
                change_type="view_removed",
                details=f"Removed {sv.type} view: {sv.name}",
            ))

        # Modified views - compare fields in arch snippets
        for xmlid in sorted(source_ids & target_ids):
            sv = source_views[xmlid]
            tv = target_views[xmlid]

            source_fields = set(_FIELD_PATTERN.findall(sv.arch_snippet))
            target_fields = set(_FIELD_PATTERN.findall(tv.arch_snippet))

            for field in sorted(target_fields - source_fields):
                changes.append(ViewChange(
                    xmlid=xmlid,
                    model=tv.model,
                    change_type="field_added",
                    details=f"Field '{field}' added to view",
                ))

            for field in sorted(source_fields - target_fields):
                changes.append(ViewChange(
                    xmlid=xmlid,
                    model=sv.model,
                    change_type="field_removed",
                    details=f"Field '{field}' removed from view",
                ))

            # Detect model change
            if sv.model != tv.model:
                changes.append(ViewChange(
                    xmlid=xmlid,
                    model=tv.model,
                    change_type="model_changed",
                    details=f"View model changed: {sv.model} -> {tv.model}",
                ))

        logger.info("View comparison: %d changes detected", len(changes))
        return changes
