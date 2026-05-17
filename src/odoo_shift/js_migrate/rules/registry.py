"""Version registry for JS migration rules — multi-hop support."""

from __future__ import annotations

from odoo_shift.core.enums import OdooVersion

from ..transforms.base import BaseTransformRule


class JsVersionRegistry:
    """Registry that maps version hops to their transformation rules.

    Supports multi-hop migrations by chaining rules from each version step.
    """

    def __init__(self) -> None:
        self._hops: dict[tuple[OdooVersion, OdooVersion], list[BaseTransformRule]] = {}
        self._register_all_hops()

    def _register_all_hops(self) -> None:
        """Register all known version hops."""
        from .v12_to_v13 import get_v12_to_v13_rules
        from .v13_to_v14 import get_v13_to_v14_rules
        from .v14_to_v15 import get_v14_to_v15_rules
        from .v15_to_v16 import get_v15_to_v16_rules
        from .v16_to_v17 import get_v16_to_v17_rules
        from .v17_to_v18 import get_v17_to_v18_rules

        self._hops[(OdooVersion.V12, OdooVersion.V13)] = get_v12_to_v13_rules()
        self._hops[(OdooVersion.V13, OdooVersion.V14)] = get_v13_to_v14_rules()
        self._hops[(OdooVersion.V14, OdooVersion.V15)] = get_v14_to_v15_rules()
        self._hops[(OdooVersion.V15, OdooVersion.V16)] = get_v15_to_v16_rules()
        self._hops[(OdooVersion.V16, OdooVersion.V17)] = get_v16_to_v17_rules()
        self._hops[(OdooVersion.V17, OdooVersion.V18)] = get_v17_to_v18_rules()

    def get_rules(
        self, source: OdooVersion, target: OdooVersion
    ) -> list[BaseTransformRule]:
        """Get rules for a single version hop."""
        key = (source, target)
        return self._hops.get(key, [])

    def get_hop_chain(
        self, source: OdooVersion, target: OdooVersion
    ) -> list[tuple[OdooVersion, OdooVersion]]:
        """Get the chain of version hops from source to target.

        Example: get_hop_chain(V12, V16) → [(V12,V13), (V13,V14), (V14,V15), (V15,V16)]
        """
        versions = list(OdooVersion)
        src_idx = versions.index(source)
        tgt_idx = versions.index(target)

        if src_idx >= tgt_idx:
            return []

        chain: list[tuple[OdooVersion, OdooVersion]] = []
        for i in range(src_idx, tgt_idx):
            chain.append((versions[i], versions[i + 1]))

        return chain

    def get_all_rules_for_migration(
        self, source: OdooVersion, target: OdooVersion
    ) -> list[tuple[tuple[OdooVersion, OdooVersion], list[BaseTransformRule]]]:
        """Get all rules organized by hop for a multi-version migration.

        Returns list of (hop, rules) tuples in order.
        """
        chain = self.get_hop_chain(source, target)
        result: list[tuple[tuple[OdooVersion, OdooVersion], list[BaseTransformRule]]] = []

        for hop in chain:
            rules = self.get_rules(*hop)
            if rules:
                result.append((hop, rules))

        return result
