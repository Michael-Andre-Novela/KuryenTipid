"""Compare conditional decoding to independent raw-method enumeration.

The cases below are bounded correctness fixtures, not household observations,
GA experiments, or a runtime benchmark against enumeration.
"""

import copy
from fractions import Fraction
from itertools import product
import unittest

from kuryentipid_v3.decoder import decode, precheck
from kuryentipid_v3.model import parse_scenario
from tests.v3_reference import enumerate_method_reference, inspect_method_allocation


def shared_fixture():
    """The four-method, two-resource hand-check from docs/v3/MODEL.md."""
    return {
        "schema_version": "kuryentipid.v3.input/1",
        "scenario_id": "reference-shared",
        "provenance": "Synthetic independent correctness fixture; not household data.",
        "budget_php": "54.00",
        "incurred_php": "0",
        "remaining_days": 30,
        "rate_php_per_kwh": "12",
        "fixed_energy_kwh_day": "0",
        "committed_energy_kwh_day": "0",
        "activities": [
            {"activity_id": "a", "essential_hours": "0.5", "desired_hours": "1"},
            {"activity_id": "b", "essential_hours": "0.5", "desired_hours": "1"},
        ],
        "appliances": [
            {"appliance_id": "cheap", "quantity": 1, "available_hours_per_unit": "1",
             "reserved_device_hours": "0", "physical_unit_ids": ["cheap-1"]},
            {"appliance_id": "alternative", "quantity": 1, "available_hours_per_unit": "1",
             "reserved_device_hours": "0", "physical_unit_ids": ["alternative-1"]},
        ],
        "methods": [
            {"method_id": "a-cheap", "activity_id": "a", "appliance_id": "cheap",
             "approved": True, "max_hours_day": "1", "average_watts": "60"},
            {"method_id": "a-alternative", "activity_id": "a", "appliance_id": "alternative",
             "approved": True, "max_hours_day": "1", "average_watts": "120"},
            {"method_id": "b-cheap", "activity_id": "b", "appliance_id": "cheap",
             "approved": True, "max_hours_day": "1", "average_watts": "60"},
            {"method_id": "b-alternative", "activity_id": "b", "appliance_id": "alternative",
             "approved": True, "max_hours_day": "1", "average_watts": "180"},
        ],
    }


class IndependentDecoderReferenceTests(unittest.TestCase):
    def assert_matches_reference(self, payload, totals, reference=None):
        reference = reference or enumerate_method_reference(payload)
        key = tuple(totals[identifier] for identifier in reference.activity_order)
        optimum = reference.optima.get(key)
        result = decode(parse_scenario(payload), totals)
        if optimum is None:
            self.assertEqual(result.status, "AGGREGATE_PHYSICAL_INFEASIBLE")
            self.assertIsNone(result.total_energy_kwh)
            self.assertLess(result.delivered_units, result.requested_units)
        else:
            self.assertEqual(result.status, "FEASIBLE")
            evaluation = inspect_method_allocation(payload, totals, result.allocation_units)
            self.assertEqual(result.total_energy_kwh, optimum.total_energy_kwh)
            self.assertEqual(evaluation.total_energy_kwh, optimum.total_energy_kwh)
            self.assertEqual(result.hafi, evaluation.hafi)
            self.assertEqual(result.delivered_units, sum(totals.values()))
            self.assertEqual(result.requested_units, sum(totals.values()))
        return result

    def test_document_fixture_all_totals_and_equivalent_global_pairs(self):
        payload = shared_fixture()
        reference = enumerate_method_reference(payload)
        self.assertEqual(reference.candidate_combinations, 81)
        expected = {(1, 1): Fraction("0.06"), (1, 2): Fraction("0.12"),
                    (2, 1): Fraction("0.12"), (2, 2): Fraction("0.18")}
        self.assertEqual({key: value.total_energy_kwh for key, value in reference.optima.items()}, expected)
        best = []
        for key in expected:
            result = self.assert_matches_reference(payload, dict(zip(("a", "b"), key)), reference)
            if result.total_energy_kwh <= Fraction("0.15"):
                best.append((result.hafi, -result.total_energy_kwh, key))
        optimum = max(row[:2] for row in best)
        self.assertEqual(optimum, (Fraction(3, 4), -Fraction("0.12")))
        self.assertEqual({key for value, energy, key in best if (value, energy) == optimum}, {(1, 2), (2, 1)})

    def test_320_bounded_capacity_approval_and_decimal_power_cases(self):
        cheap_settings = [(0, "1", "0"), (1, "1", "0"), (1, "1", "0.5"),
                          (2, "0.5", "0"), (2, "1", "0.5")]
        alternative_settings = [(0, "1", "0"), (1, "1", "0"),
                                (1, "1", "0.5"), (2, "0.5", "0")]
        powers = [("0", "20.125", "20.25", "30.5"),
                  ("18.25", "18.25", "18.25", "18.25"),
                  ("30.1", "0.1", "0.2", "30.2")]
        checked = 0
        for case_id, (cheap, alternative, mask) in enumerate(product(cheap_settings, alternative_settings, range(16))):
            payload = shared_fixture()
            payload["scenario_id"] = f"reference-family-{case_id}"
            payload["fixed_energy_kwh_day"] = "0.015"
            payload["committed_energy_kwh_day"] = "0.0075"
            payload["budget_php"] = "100" if case_id % 2 else "0.01"
            for row, setting in zip(payload["appliances"], (cheap, alternative)):
                quantity, hours, reserved = setting
                row.update(quantity=quantity, available_hours_per_unit=hours, reserved_device_hours=reserved,
                           physical_unit_ids=[f"{row['appliance_id']}-{index}" for index in range(quantity)])
            for index, row in enumerate(payload["methods"]):
                row["approved"] = bool(mask & (1 << index))
                row["average_watts"] = powers[case_id % len(powers)][index]
            reference = enumerate_method_reference(payload, max_combinations=81)
            for key in product((1, 2), repeat=2):
                with self.subTest(case=case_id, totals=key):
                    self.assert_matches_reference(payload, dict(zip(("a", "b"), key)), reference)
                checked += 1
            essential = reference.optima.get((1, 1))
            actual = precheck(parse_scenario(payload))
            if essential is None:
                self.assertEqual(actual.status, "AGGREGATE_PHYSICAL_INFEASIBLE")
            else:
                expected_cost = (Fraction(payload["incurred_php"]) + payload["remaining_days"] *
                                 Fraction(payload["rate_php_per_kwh"]) * essential.total_energy_kwh)
                expected_shortfall = max(Fraction(0), expected_cost - Fraction(payload["budget_php"]))
                self.assertEqual(actual.minimum_energy_kwh, essential.total_energy_kwh)
                self.assertEqual(actual.minimum_cost_php, expected_cost)
                self.assertEqual(actual.shortfall_php, expected_shortfall)
                self.assertEqual(actual.status, "ESSENTIAL_SHORTFALL" if expected_shortfall else "FEASIBLE")
        self.assertEqual(checked, 1280)

    def test_essential_financial_boundaries_and_exhausted_budget(self):
        payload = shared_fixture()
        for budget, incurred, expected_shortfall in [
            ("21.60", "0", "0"), ("21.59", "0", "0.01"),
            ("21.24", "0", "0.36"), ("21.60", "22", "22"),
        ]:
            with self.subTest(budget=budget, incurred=incurred):
                payload.update(budget_php=budget, incurred_php=incurred)
                result = precheck(parse_scenario(payload))
                self.assertEqual(result.minimum_energy_kwh, Fraction("0.06"))
                self.assertEqual(result.shortfall_php, Fraction(expected_shortfall))
                self.assertEqual(result.status, "FEASIBLE" if expected_shortfall == "0" else "ESSENTIAL_SHORTFALL")

    def test_method_caps_can_cause_failure_despite_spare_device_capacity(self):
        payload = shared_fixture()
        for row in payload["appliances"]:
            row["available_hours_per_unit"] = "24"
        for row in payload["methods"]:
            if row["activity_id"] == "a":
                row["max_hours_day"] = "0"
        reference = enumerate_method_reference(payload)
        self.assertEqual(reference.optima, {})
        self.assert_matches_reference(payload, {"a": 1, "b": 1}, reference)
        self.assertEqual(precheck(parse_scenario(payload)).status, "AGGREGATE_PHYSICAL_INFEASIBLE")

    def test_minimum_cut_certificates_match_raw_method_and_device_bottlenecks(self):
        method_case = shared_fixture()
        method_case["activities"][0]["essential_hours"] = "1"
        for row in method_case["appliances"]:
            row["available_hours_per_unit"] = "24"
        for row in method_case["methods"]:
            if row["method_id"] == "a-cheap":
                row["max_hours_day"] = "0.5"
            elif row["method_id"] == "a-alternative":
                row["approved"] = False

        device_case = shared_fixture()
        device_case["appliances"][0]["available_hours_per_unit"] = "0.5"
        device_case["appliances"][1]["available_hours_per_unit"] = "0"

        for payload, requested, bottleneck in [
            (method_case, {"a": 2, "b": 1}, "method_limit"),
            (device_case, {"a": 1, "b": 1}, "appliance_capacity"),
        ]:
            with self.subTest(bottleneck=bottleneck):
                result = self.assert_matches_reference(payload, requested)
                certificate = result.certificate
                self.assertIsNotNone(certificate)
                side = set(certificate.source_side_nodes)
                self.assertIn("source", side)
                self.assertNotIn("sink", side)

                # Reconstruct physical capacities from raw input; do not call
                # the production graph builder or read its normalized arcs.
                raw_edges = []
                for row in payload["activities"]:
                    aid = row["activity_id"]
                    raw_edges.append(("source", f"a:{aid}", requested[aid], "activity_demand"))
                for row in payload["methods"]:
                    cap = int(2 * Fraction(row["max_hours_day"])) if row["approved"] else 0
                    method_node = f"m:{row['method_id']}"
                    raw_edges.append((f"a:{row['activity_id']}", method_node, cap, "method_limit"))
                    raw_edges.append((method_node, f"d:{row['appliance_id']}", cap, "method_resource"))
                for row in payload["appliances"]:
                    cap = 2 * (row["quantity"] * Fraction(row["available_hours_per_unit"])
                               - Fraction(row["reserved_device_hours"]))
                    self.assertEqual(cap.denominator, 1)
                    raw_edges.append((f"d:{row['appliance_id']}", "sink", int(cap), "appliance_capacity"))
                known_nodes = {"source", "sink"} | {node for edge in raw_edges for node in edge[:2]}
                self.assertLessEqual(side, known_nodes)
                expected_crossing = {edge for edge in raw_edges if edge[0] in side and edge[1] not in side}
                reported_crossing = {(edge.tail, edge.head, edge.capacity_units, edge.kind)
                                     for edge in certificate.cut_edges}
                self.assertEqual(len(reported_crossing), len(certificate.cut_edges))
                self.assertEqual(reported_crossing, expected_crossing)
                self.assertIn(bottleneck, {edge[3] for edge in reported_crossing})
                self.assertTrue(any(edge[2] == 0 for edge in reported_crossing))
                cut_capacity = sum(edge[2] for edge in expected_crossing)
                self.assertEqual(certificate.cut_capacity_units, cut_capacity)
                self.assertEqual(certificate.delivered_units, cut_capacity)
                self.assertEqual(certificate.requested_units, sum(requested.values()))
                self.assertEqual(certificate.unserved_units, sum(requested.values()) - cut_capacity)
                self.assertEqual(certificate.affected_activity_ids,
                                 tuple(sorted(aid for aid in requested if f"a:{aid}" in side)))

                # An independent partial-service enumeration also confirms the
                # maximum deliverable count; it does not use the reported cut.
                partial_payload = copy.deepcopy(payload)
                for row in partial_payload["activities"]:
                    row["essential_hours"] = "0"
                partial = enumerate_method_reference(partial_payload)
                max_delivered = max(sum(key) for key in partial.optima
                                    if all(value <= requested[aid]
                                           for aid, value in zip(partial.activity_order, key)))
                self.assertEqual(result.delivered_units, max_delivered)

    def test_zero_requested_service_keeps_fixed_and_committed_energy(self):
        payload = shared_fixture()
        for row in payload["activities"]:
            row["essential_hours"] = "0"
        for row in payload["methods"]:
            row["average_watts"] = "0"
        payload.update(fixed_energy_kwh_day="0.125", committed_energy_kwh_day="0.0625")
        result = self.assert_matches_reference(payload, {"a": 0, "b": 0})
        self.assertEqual(result.total_energy_kwh, Fraction(3, 16))
        self.assertEqual(result.hafi, 0)

    def test_three_activity_rerouting_chain_keeps_all_essentials(self):
        payload = shared_fixture()
        payload["activities"] = [
            {"activity_id": aid, "essential_hours": "0.5", "desired_hours": "0.5"}
            for aid in ("a", "b", "c")
        ]
        payload["appliances"] = [
            {"appliance_id": resource, "quantity": 1, "available_hours_per_unit": "0.5",
             "reserved_device_hours": "0", "physical_unit_ids": [f"{resource}-1"]}
            for resource in ("r1", "r2", "r3")
        ]
        payload["methods"] = [
            {"method_id": f"{aid}-{resource}", "activity_id": aid, "appliance_id": resource,
             "approved": True, "max_hours_day": "0.5", "average_watts": power}
            for aid, resource, power in [
                ("a", "r1", "0"), ("a", "r2", "1"),
                ("b", "r2", "0"), ("b", "r3", "1"), ("c", "r1", "2"),
            ]
        ]
        reference = enumerate_method_reference(payload)
        self.assertEqual(reference.candidate_combinations, 32)
        result = self.assert_matches_reference(payload, {"a": 1, "b": 1, "c": 1}, reference)
        self.assertEqual(result.total_energy_kwh, Fraction("0.002"))
        self.assertEqual(result.hafi, 1)
        self.assertEqual({mid: count for mid, count in result.allocation_units if count},
                         {"a-r2": 1, "b-r3": 1, "c-r1": 1})

    def test_equivalent_assignments_and_input_permutations(self):
        payload = shared_fixture()
        for row in payload["methods"]:
            row["average_watts"] = "50.25"
        reference = enumerate_method_reference(payload)
        self.assertGreater(reference.optima[(1, 1)].equivalent_allocations, 1)
        result = self.assert_matches_reference(payload, {"a": 1, "b": 1}, reference)
        reversed_payload = copy.deepcopy(payload)
        for key in ("activities", "appliances", "methods"):
            reversed_payload[key].reverse()
        permuted = self.assert_matches_reference(reversed_payload, {"b": 1, "a": 1})
        self.assertEqual(result.allocation_units, permuted.allocation_units)
        self.assertEqual(result.total_energy_kwh, permuted.total_energy_kwh)

    def test_independent_evaluator_rejects_shared_resource_overuse(self):
        payload = shared_fixture()
        with self.assertRaisesRegex(ValueError, "Shared resource"):
            inspect_method_allocation(payload, {"a": 2, "b": 2}, (("a-cheap", 2), ("b-cheap", 2)))

    def test_reference_limit_never_labels_an_unfinished_enumeration_optimal(self):
        payload = shared_fixture()
        with self.assertRaisesRegex(ValueError, "requires 81 combinations"):
            enumerate_method_reference(payload, max_combinations=80)


if __name__ == "__main__":
    unittest.main()
