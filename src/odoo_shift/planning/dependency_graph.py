"""Dependency graph for migration operations using topological sort."""

from __future__ import annotations

import logging
from graphlib import TopologicalSorter, CycleError

from odoo_shift.core.exceptions import DependencyCycleError
from odoo_shift.core.models import MigrationOperation

logger = logging.getLogger(__name__)


class DependencyGraph:
    """DAG of migration operations with topological ordering.

    Uses Python's stdlib graphlib.TopologicalSorter for cycle detection
    and deterministic ordering.
    """

    def __init__(self) -> None:
        self._nodes: dict[str, MigrationOperation] = {}
        self._edges: dict[str, set[str]] = {}  # node -> predecessors

    def add_operation(self, op: MigrationOperation) -> None:
        """Add an operation to the graph."""
        self._nodes[op.id] = op
        self._edges.setdefault(op.id, set())
        for dep_id in op.depends_on:
            self._edges.setdefault(op.id, set()).add(dep_id)

    def add_dependency(self, op_id: str, depends_on: str) -> None:
        """Add a dependency edge: op_id depends on depends_on."""
        self._edges.setdefault(op_id, set()).add(depends_on)

    def get_execution_order(self) -> list[str]:
        """Compute topological order of operations.

        Returns a list of operation IDs in valid execution order.
        Raises DependencyCycleError if there are cycles.
        """
        try:
            sorter = TopologicalSorter(self._edges)
            order = list(sorter.static_order())
            # Filter to only nodes that exist (deps might reference external ops)
            order = [n for n in order if n in self._nodes]
            logger.info("Computed execution order: %d operations", len(order))
            return order
        except CycleError as exc:
            raise DependencyCycleError(
                f"Cycle detected in operation dependencies: {exc}"
            ) from exc

    def get_parallel_groups(self) -> list[list[str]]:
        """Compute groups of operations that can run in parallel.

        Returns a list of groups, where each group contains operation IDs
        that have no dependencies on each other.
        """
        try:
            sorter = TopologicalSorter(self._edges)
            sorter.prepare()
            groups: list[list[str]] = []
            while sorter.is_active():
                ready = sorted(sorter.get_ready())
                ready = [n for n in ready if n in self._nodes]
                if ready:
                    groups.append(ready)
                for node in ready:
                    sorter.done(node)
            return groups
        except CycleError as exc:
            raise DependencyCycleError(
                f"Cycle detected in operation dependencies: {exc}"
            ) from exc

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    @property
    def edge_count(self) -> int:
        return sum(len(deps) for deps in self._edges.values())
