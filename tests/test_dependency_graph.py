"""Tests for dependency graph and topological sort."""

import pytest

from odoo_shift.core.enums import MigrationPhase, OperationType, Severity
from odoo_shift.core.exceptions import DependencyCycleError
from odoo_shift.core.models import MigrationOperation
from odoo_shift.planning.dependency_graph import DependencyGraph


def _make_op(id: str, depends_on: list[str] | None = None) -> MigrationOperation:
    return MigrationOperation(
        id=id,
        type=OperationType.CUSTOM_SQL,
        phase=MigrationPhase.SCHEMA_MIGRATION,
        description=f"Operation {id}",
        severity=Severity.INFO,
        sql=f"SELECT 1; -- {id}",
        depends_on=depends_on or [],
    )


class TestDependencyGraph:
    def test_empty_graph(self):
        graph = DependencyGraph()
        assert graph.get_execution_order() == []
        assert graph.node_count == 0

    def test_linear_chain(self):
        graph = DependencyGraph()
        graph.add_operation(_make_op("a"))
        graph.add_operation(_make_op("b", ["a"]))
        graph.add_operation(_make_op("c", ["b"]))

        order = graph.get_execution_order()
        assert order.index("a") < order.index("b")
        assert order.index("b") < order.index("c")

    def test_diamond_dependency(self):
        """A -> B, A -> C, B -> D, C -> D"""
        graph = DependencyGraph()
        graph.add_operation(_make_op("a"))
        graph.add_operation(_make_op("b", ["a"]))
        graph.add_operation(_make_op("c", ["a"]))
        graph.add_operation(_make_op("d", ["b", "c"]))

        order = graph.get_execution_order()
        assert order.index("a") < order.index("b")
        assert order.index("a") < order.index("c")
        assert order.index("b") < order.index("d")
        assert order.index("c") < order.index("d")

    def test_independent_operations(self):
        graph = DependencyGraph()
        graph.add_operation(_make_op("a"))
        graph.add_operation(_make_op("b"))
        graph.add_operation(_make_op("c"))

        order = graph.get_execution_order()
        assert set(order) == {"a", "b", "c"}

    def test_cycle_detection(self):
        graph = DependencyGraph()
        graph.add_operation(_make_op("a", ["c"]))
        graph.add_operation(_make_op("b", ["a"]))
        graph.add_operation(_make_op("c", ["b"]))

        with pytest.raises(DependencyCycleError):
            graph.get_execution_order()

    def test_parallel_groups(self):
        graph = DependencyGraph()
        graph.add_operation(_make_op("a"))
        graph.add_operation(_make_op("b"))
        graph.add_operation(_make_op("c", ["a", "b"]))

        groups = graph.get_parallel_groups()
        assert len(groups) >= 2
        # First group should contain a and b (parallel)
        assert set(groups[0]) == {"a", "b"}
        # Second group should contain c
        assert "c" in groups[1]

    def test_node_and_edge_count(self):
        graph = DependencyGraph()
        graph.add_operation(_make_op("a"))
        graph.add_operation(_make_op("b", ["a"]))
        graph.add_operation(_make_op("c", ["a", "b"]))

        assert graph.node_count == 3
        assert graph.edge_count == 3  # b->a, c->a, c->b

    def test_add_dependency_after_creation(self):
        graph = DependencyGraph()
        graph.add_operation(_make_op("a"))
        graph.add_operation(_make_op("b"))
        graph.add_dependency("b", "a")

        order = graph.get_execution_order()
        assert order.index("a") < order.index("b")
