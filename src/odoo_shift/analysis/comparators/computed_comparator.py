"""Compare computed fields between two snapshots."""

from __future__ import annotations

import logging

from odoo_shift.core.models import DatabaseSnapshot, ComputedFieldChange

logger = logging.getLogger(__name__)


class ComputedComparator:
    """Compare computed field definitions between snapshots."""

    def compare(self, source: DatabaseSnapshot, target: DatabaseSnapshot) -> list[ComputedFieldChange]:
        """Detect computed field changes: depends_changed, store_changed, compute_changed."""
        changes: list[ComputedFieldChange] = []

        # Index by (model, field)
        source_map = {(cf.model, cf.field): cf for cf in source.computed_fields}
        target_map = {(cf.model, cf.field): cf for cf in target.computed_fields}

        source_keys = set(source_map.keys())
        target_keys = set(target_map.keys())

        # New computed fields (might need initial computation if stored)
        for key in sorted(target_keys - source_keys):
            tf = target_map[key]
            if tf.store:
                changes.append(ComputedFieldChange(
                    model=tf.model,
                    field=tf.field,
                    change_type="new_stored_computed",
                    needs_recompute=True,
                    details=f"New stored computed field: compute={tf.compute}, depends={tf.depends}",
                ))

        # Modified computed fields
        for key in sorted(source_keys & target_keys):
            sf = source_map[key]
            tf = target_map[key]

            # store changed: non-store -> store means recompute needed
            if not sf.store and tf.store:
                changes.append(ComputedFieldChange(
                    model=tf.model,
                    field=tf.field,
                    change_type="store_changed",
                    needs_recompute=True,
                    details="Field changed from non-stored to stored: full recompute needed",
                ))
            elif sf.store and not tf.store:
                changes.append(ComputedFieldChange(
                    model=tf.model,
                    field=tf.field,
                    change_type="store_changed",
                    needs_recompute=False,
                    details="Field changed from stored to non-stored: column can be dropped",
                ))

            # depends changed
            if sorted(sf.depends) != sorted(tf.depends):
                changes.append(ComputedFieldChange(
                    model=tf.model,
                    field=tf.field,
                    change_type="depends_changed",
                    needs_recompute=tf.store,
                    details=f"depends: {sf.depends} -> {tf.depends}",
                ))

            # compute method changed
            if sf.compute != tf.compute:
                changes.append(ComputedFieldChange(
                    model=tf.model,
                    field=tf.field,
                    change_type="compute_changed",
                    needs_recompute=tf.store,
                    details=f"compute: {sf.compute} -> {tf.compute}",
                ))

            # related path changed
            if sf.related != tf.related:
                changes.append(ComputedFieldChange(
                    model=tf.model,
                    field=tf.field,
                    change_type="related_changed",
                    needs_recompute=tf.store,
                    details=f"related: {sf.related} -> {tf.related}",
                ))

        logger.info("Computed field comparison: %d changes detected", len(changes))
        return changes
