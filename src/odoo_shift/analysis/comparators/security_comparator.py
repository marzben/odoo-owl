"""Compare security rules and access rights between two snapshots."""

from __future__ import annotations

import logging

from odoo_shift.core.models import DatabaseSnapshot, SecurityChange, SecurityRule

logger = logging.getLogger(__name__)


def _rule_key(rule: SecurityRule) -> str:
    """Generate a stable key for a security rule for comparison."""
    if rule.group_xmlid:
        return f"{rule.model}:{rule.group_xmlid}"
    return f"{rule.model}:id_{rule.id}"


class SecurityComparator:
    """Compare security (access rights + record rules) between snapshots."""

    def compare(self, source: DatabaseSnapshot, target: DatabaseSnapshot) -> list[SecurityChange]:
        """Detect security changes in access rights and record rules."""
        changes: list[SecurityChange] = []

        # Compare access rights
        changes.extend(self._compare_rules(
            source.access_rights, target.access_rights, "access_right"
        ))

        # Compare record rules
        changes.extend(self._compare_rules(
            source.security_rules, target.security_rules, "record_rule"
        ))

        logger.info("Security comparison: %d changes detected", len(changes))
        return changes

    def _compare_rules(
        self,
        source_rules: list[SecurityRule],
        target_rules: list[SecurityRule],
        rule_type: str,
    ) -> list[SecurityChange]:
        changes: list[SecurityChange] = []

        source_map = {_rule_key(r): r for r in source_rules}
        target_map = {_rule_key(r): r for r in target_rules}

        source_keys = set(source_map.keys())
        target_keys = set(target_map.keys())

        # Added
        for key in sorted(target_keys - source_keys):
            tr = target_map[key]
            changes.append(SecurityChange(
                xmlid=tr.group_xmlid,
                model=tr.model,
                change_type="added",
                details=f"New {rule_type}: {tr.name} on {tr.model}",
                severity="info",
            ))

        # Removed
        for key in sorted(source_keys - target_keys):
            sr = source_map[key]
            changes.append(SecurityChange(
                xmlid=sr.group_xmlid,
                model=sr.model,
                change_type="removed",
                details=f"Removed {rule_type}: {sr.name} on {sr.model}",
                severity="warning",
            ))

        # Modified
        for key in sorted(source_keys & target_keys):
            sr = source_map[key]
            tr = target_map[key]

            perms_changed = (
                sr.perm_read != tr.perm_read
                or sr.perm_write != tr.perm_write
                or sr.perm_create != tr.perm_create
                or sr.perm_unlink != tr.perm_unlink
            )
            if perms_changed:
                old_perms = f"r={sr.perm_read} w={sr.perm_write} c={sr.perm_create} u={sr.perm_unlink}"
                new_perms = f"r={tr.perm_read} w={tr.perm_write} c={tr.perm_create} u={tr.perm_unlink}"
                changes.append(SecurityChange(
                    xmlid=tr.group_xmlid,
                    model=tr.model,
                    change_type="permission_changed",
                    details=f"Permissions changed: {old_perms} -> {new_perms}",
                    severity="warning",
                ))

            if sr.domain_force != tr.domain_force:
                changes.append(SecurityChange(
                    xmlid=tr.group_xmlid,
                    model=tr.model,
                    change_type="domain_changed",
                    details=f"Domain changed: {sr.domain_force} -> {tr.domain_force}",
                    severity="warning",
                ))

        return changes
