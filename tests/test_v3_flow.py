"""Flow-layer tests including independently enumerated cyclic/parallel graphs."""

from dataclasses import FrozenInstanceError
from itertools import product
import random
import unittest

from kuryentipid_v3.flow import Arc, FlowError, solve_min_cost_flow


def brute_minimum_costs(arcs, source="s", sink="t"):
    """Enumerate original-arc flows; no residual graph or solver helper is used."""
    nodes = {source, sink}
    for arc in arcs:
        nodes.update((arc.tail, arc.head))
    minima = {}
    for counts in product(*(range(arc.capacity + 1) for arc in arcs)):
        balance = dict.fromkeys(nodes, 0)
        cost = 0
        for arc, count in zip(arcs, counts):
            balance[arc.tail] -= count
            balance[arc.head] += count
            cost += arc.cost * count
        value = -balance[source]
        if value < 0 or balance[sink] != value:
            continue
        if any(balance[node] for node in nodes - {source, sink}):
            continue
        minima[value] = min(cost, minima.get(value, cost))
    return minima


class MinimumCostFlowTests(unittest.TestCase):
    def test_reverse_arcs_reassign_shared_resource(self):
        # Greedy first assigns a to x. The optimal second path must undo that
        # assignment and route a to y, leaving x for b (2 rather than 100).
        arcs = [
            Arc("a_x", "a", "x", 1, 0), Arc("a_y", "a", "y", 1, 1),
            Arc("b_x", "b", "x", 1, 1), Arc("b_y", "b", "y", 1, 100),
            Arc("s_a", "s", "a", 1, 0), Arc("s_b", "s", "b", 1, 0),
            Arc("x_t", "x", "t", 1, 0), Arc("y_t", "y", "t", 1, 0),
        ]
        result = solve_min_cost_flow(arcs, "s", "t", 2)
        self.assertEqual((result.flow_value, result.total_cost), (2, 2))
        self.assertEqual(dict(result.arc_flows)["a_x"], 0)
        self.assertEqual(dict(result.arc_flows)["a_y"], 1)
        self.assertEqual(dict(result.arc_flows)["b_x"], 1)
        self.assertEqual(result.augmentations, 2)

    def test_parallel_arcs_keep_distinct_capacity_and_cost(self):
        arcs = [Arc("cheap", "s", "t", 1, 2), Arc("other", "s", "t", 2, 5)]
        result = solve_min_cost_flow(arcs, "s", "t", 3)
        self.assertEqual((result.flow_value, result.total_cost), (3, 12))
        self.assertEqual(dict(result.arc_flows), {"cheap": 1, "other": 2})

    def test_partial_flow_returns_method_bottleneck_cut(self):
        arcs = [
            Arc("demand", "s", "activity", 3, 0),
            Arc("method", "activity", "device", 1, 3),
            Arc("device", "device", "t", 9, 0),
        ]
        result = solve_min_cost_flow(arcs, "s", "t", 3)
        self.assertEqual((result.flow_value, result.total_cost), (1, 3))
        self.assertEqual(result.cut_arc_ids, ("method",))
        self.assertEqual(result.cut_capacity, 1)
        self.assertEqual(set(result.source_side), {"s", "activity"})

    def test_zero_capacity_crossing_edges_are_explained(self):
        arcs = [Arc("demand", "s", "a", 1, 0), Arc("unapproved", "a", "t", 0, 1)]
        result = solve_min_cost_flow(arcs, "s", "t", 1)
        self.assertEqual(result.flow_value, 0)
        self.assertEqual(result.cut_arc_ids, ("unapproved",))
        self.assertEqual(result.cut_capacity, 0)

    def test_empty_network_and_zero_request(self):
        result = solve_min_cost_flow([], "s", "t", 0)
        self.assertEqual((result.flow_value, result.total_cost, result.augmentations), (0, 0, 0))
        self.assertEqual(result.arc_flows, ())
        self.assertEqual(result.source_side, ("s",))

    def test_empty_network_positive_request_is_physical_failure(self):
        result = solve_min_cost_flow([], "s", "t", 2)
        self.assertEqual((result.flow_value, result.cut_capacity), (0, 0))
        self.assertNotIn("t", result.source_side)

    def test_requested_flow_stops_before_network_capacity(self):
        result = solve_min_cost_flow([Arc("edge", "s", "t", 10, 7)], "s", "t", 3)
        self.assertEqual((result.flow_value, result.total_cost), (3, 21))
        self.assertIn("t", result.source_side)
        # These fields are not a source-sink cut certificate in this state.
        self.assertEqual(result.cut_arc_ids, ())

    def test_zero_cost_cycle_and_self_loops(self):
        arcs = [
            Arc("sa", "s", "a", 2, 0), Arc("ab", "a", "b", 2, 0),
            Arc("ba", "b", "a", 2, 0), Arc("bt", "b", "t", 2, 0),
            Arc("loop", "a", "a", 4, 0), Arc("costly_loop", "b", "b", 9, 5),
        ]
        result = solve_min_cost_flow(arcs, "s", "t", 2)
        self.assertEqual((result.flow_value, result.total_cost), (2, 0))
        self.assertEqual(dict(result.arc_flows)["loop"], 0)
        self.assertEqual(dict(result.arc_flows)["costly_loop"], 0)

    def test_large_integer_cost_is_exact(self):
        cost = 10**60 + 17
        result = solve_min_cost_flow([Arc("edge", "s", "t", 9, cost)], "s", "t", 7)
        self.assertEqual(result.total_cost, 7 * cost)
        self.assertIsInstance(result.total_cost, int)

    def test_input_order_does_not_change_equal_cost_result(self):
        arcs = [
            Arc("left", "s", "a", 2, 0), Arc("right", "s", "b", 2, 0),
            Arc("left_end", "a", "t", 2, 1), Arc("right_end", "b", "t", 2, 1),
        ]
        forward = solve_min_cost_flow(arcs, "s", "t", 2)
        backward = solve_min_cost_flow(reversed(arcs), "s", "t", 2)
        self.assertEqual(forward, backward)

    def test_result_and_inputs_are_immutable(self):
        arc = Arc("edge", "s", "t", 2, 1)
        result = solve_min_cost_flow([arc], "s", "t", 1)
        self.assertEqual(arc.capacity, 2)
        with self.assertRaises(FrozenInstanceError):
            result.flow_value = 3
        with self.assertRaises(FrozenInstanceError):
            arc.capacity = 0

    def test_invalid_numeric_values_are_rejected(self):
        for bad in [True, False, -1, 1.0, "1", None]:
            with self.subTest(field="capacity", value=bad), self.assertRaises(FlowError):
                solve_min_cost_flow([Arc("e", "s", "t", bad, 1)], "s", "t", 1)
            with self.subTest(field="cost", value=bad), self.assertRaises(FlowError):
                solve_min_cost_flow([Arc("e", "s", "t", 1, bad)], "s", "t", 1)
            with self.subTest(field="required_flow", value=bad), self.assertRaises(FlowError):
                solve_min_cost_flow([], "s", "t", bad)

    def test_invalid_graph_identifiers_and_shape_are_rejected(self):
        cases = [
            ([Arc("e", "s", "t", 1, 0), Arc("e", "s", "t", 1, 0)], "s", "t"),
            ([Arc("", "s", "t", 1, 0)], "s", "t"),
            ([Arc("e", "", "t", 1, 0)], "s", "t"),
            ([Arc("e", "s", None, 1, 0)], "s", "t"),
            ([{"arc_id": "x"}], "s", "t"),
            (None, "s", "t"), ([], "s", "s"), ([], "", "t"), ([], "s", None),
        ]
        for arcs, source, sink in cases:
            with self.subTest(arcs=arcs, source=source, sink=sink), self.assertRaises(FlowError):
                solve_min_cost_flow(arcs, source, sink, 1)

    def test_tiny_graphs_match_independent_enumeration(self):
        rng = random.Random(1332026)
        topology = [("s", "a"), ("s", "b"), ("a", "b"), ("b", "a"),
                    ("a", "t"), ("b", "t"), ("a", "t")]
        for graph_number in range(24):
            arcs = [Arc(f"e{i}", tail, head, rng.randrange(3), rng.randrange(8))
                    for i, (tail, head) in enumerate(topology)]
            oracle = brute_minimum_costs(arcs)
            for required in range(5):
                expected_value = max(value for value in oracle if value <= required)
                with self.subTest(graph=graph_number, required=required):
                    result = solve_min_cost_flow(arcs, "s", "t", required)
                    self.assertEqual(result.flow_value, expected_value)
                    self.assertEqual(result.total_cost, oracle[expected_value])
                    if result.flow_value < required:
                        self.assertEqual(result.cut_capacity, result.flow_value)
                        self.assertNotIn("t", result.source_side)


if __name__ == "__main__":
    unittest.main()
