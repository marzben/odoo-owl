"""Compare XML IDs between snapshots to detect entity identity changes."""

from __future__ import annotations

import logging

from odoo_shift.core.models import DatabaseSnapshot

logger = logging.getLogger(__name__)


class XmlIdComparator:
    """Compares XML IDs between two snapshots.

    Useful for:
    - Detecting renamed entities that share an XML ID
    - Tracking which records moved between modules
    - Identifying module splits/merges
    """

    def compare(
        self, source: DatabaseSnapshot, target: DatabaseSnapshot
    ) -> XmlIdDiff:
        """Compare XML IDs between source and target."""
        src_ids: dict[str, tuple[str, int]] = {}
        for xid in source.xmlids:
            src_ids[xid.complete_id] = (xid.model, xid.res_id)

        tgt_ids: dict[str, tuple[str, int]] = {}
        for xid in target.xmlids:
            tgt_ids[xid.complete_id] = (xid.model, xid.res_id)

        src_set = set(src_ids.keys())
        tgt_set = set(tgt_ids.keys())

        added = tgt_set - src_set
        removed = src_set - tgt_set
        common = src_set & tgt_set

        # Detect model changes for same XML ID
        model_changed: dict[str, tuple[str, str]] = {}
        for xmlid in common:
            src_model = src_ids[xmlid][0]
            tgt_model = tgt_ids[xmlid][0]
            if src_model != tgt_model:
                model_changed[xmlid] = (src_model, tgt_model)

        result = XmlIdDiff(
            added=added,
            removed=removed,
            common=common,
            model_changed=model_changed,
        )

        logger.info(
            "XML ID comparison: %d added, %d removed, %d common, %d model-changed",
            len(added), len(removed), len(common), len(model_changed),
        )
        return result


class XmlIdDiff:
    """Result of XML ID comparison."""

    __slots__ = ("added", "removed", "common", "model_changed")

    def __init__(
        self,
        added: set[str],
        removed: set[str],
        common: set[str],
        model_changed: dict[str, tuple[str, str]],
    ) -> None:
        self.added = added
        self.removed = removed
        self.common = common
        self.model_changed = model_changed

    def get_renames_by_model(self) -> dict[str, str]:
        """Extract model renames from XML IDs that changed model."""
        renames: dict[str, str] = {}
        for _xmlid, (old_model, new_model) in self.model_changed.items():
            if old_model not in renames:
                renames[old_model] = new_model
        return renames
