"""Independent tiny references and exact descriptive metrics for V3 core runs."""

import copy
from dataclasses import replace
from fractions import Fraction
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from experiments.v3.metrics import allocation_metrics
from experiments.v3.reference import enumerate_reference
from kuryentipid_v3.decoder import DecodeResult, decode, precheck
from kuryentipid_v3.model import ValidationError, parse_scenario
from kuryentipid_v3.verify import VerificationError
from tests.v3_reference import enumerate_method_reference, inspect_method_allocation


ROOT = Path(__file__).resolve().parents[1]


def raw_fixture():
    return json.loads((ROOT / "examples/v3/shared_device.json").read_text(encoding="utf-8"))


def direct_affordable(payload, reference):
    target = {row["activity_id"]: 2 * Fraction(row["desired_hours"]) for row in payload["activities"]}
    rows = []
    for units, value in reference.optima.items():
        cost = (Fraction(payload["incurred_php"]) + payload["remaining_days"] *
                Fraction(payload["rate_php_per_kwh"]) * value.total_energy_kwh)
        if cost <= Fraction(payload["budget_php"]):
            hafi = sum(Fraction(count, target[aid])
                       for aid, count in zip(reference.activity_order, units)) / len(target)
            rows.append(((hafi, -value.total_energy_kwh), units))
    return rows


class CoreReferenceTests(unittest.TestCase):
    def test_exact_global_pair_and_ties_match_direct_method_enumeration(self):
        payload = raw_fixture()
        scenario = parse_scenario(payload)
        reference = enumerate_method_reference(payload)
        candidates = direct_affordable(payload, reference)
        result = enumerate_reference(scenario)
        optimum = max(key for key, _ in candidates)
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(result.total_vectors, 4)
        self.assertEqual(result.visited_vectors, 4)
        self.assertEqual(result.physical_feasible_vectors, len(reference.optima))
        self.assertEqual(result.affordable_vectors, len(candidates))
        self.assertEqual(result.optimum_fitness, optimum)
        self.assertEqual(optimum, (Fraction(3, 4), -Fraction("0.12")))
        self.assertEqual(result.equivalent_optimal_vectors, 2)
        self.assertEqual(result.best_units, (1, 2))
        inspected = inspect_method_allocation(payload, dict(zip(reference.activity_order, result.best_units)),
                                              result.allocation_units)
        self.assertEqual((inspected.hafi, -inspected.total_energy_kwh), optimum)

    def test_capacity_budget_matrix_agrees_with_independent_reference(self):
        for capacity in ("0", "0.5", "1"):
            for budget in ("21.59", "21.60", "43.20", "54.00", "64.80"):
                with self.subTest(capacity=capacity, budget=budget):
                    payload = raw_fixture()
                    payload["appliances"][0]["available_hours_per_unit"] = capacity
                    payload["budget_php"] = budget
                    raw = enumerate_method_reference(payload)
                    affordable = direct_affordable(payload, raw)
                    result = enumerate_reference(parse_scenario(payload))
                    if affordable:
                        self.assertEqual(result.status, "COMPLETE")
                        self.assertEqual(result.visited_vectors, 4)
                        self.assertEqual(result.physical_feasible_vectors, len(raw.optima))
                        self.assertEqual(result.affordable_vectors, len(affordable))
                        self.assertEqual(result.optimum_fitness, max(key for key, _ in affordable))
                    else:
                        self.assertEqual(result.status, "CERTIFIED_INFEASIBLE")
                        self.assertEqual(result.visited_vectors, 0)
                        self.assertIsNone(result.optimum_fitness)
                        self.assertEqual(result.allocation_units, ())

    def test_exact_one_cent_shortfall_is_certified_without_enumeration(self):
        payload = raw_fixture()
        payload["budget_php"] = "21.59"
        with patch("experiments.v3.reference.decode", side_effect=AssertionError("must not enumerate")):
            result = enumerate_reference(parse_scenario(payload))
        self.assertEqual(result.status, "CERTIFIED_INFEASIBLE")
        self.assertEqual(result.precheck.status, "ESSENTIAL_SHORTFALL")
        self.assertEqual(result.precheck.shortfall_php, Fraction("0.01"))

    def test_physical_impossibility_is_certified_not_scored_zero(self):
        payload = raw_fixture()
        for method in payload["methods"]:
            if method["activity_id"] == "a":
                method["approved"] = False
        result = enumerate_reference(parse_scenario(payload))
        self.assertEqual(result.status, "CERTIFIED_INFEASIBLE")
        self.assertEqual(result.precheck.status, "AGGREGATE_PHYSICAL_INFEASIBLE")
        self.assertIsNotNone(result.precheck.decode_result.certificate)
        self.assertIsNone(result.optimum_fitness)

    def test_limit_returns_unknown_without_partial_optimum(self):
        with patch("experiments.v3.reference.decode", side_effect=AssertionError("must not enumerate")):
            result = enumerate_reference(parse_scenario(raw_fixture()), max_vectors=3)
        self.assertEqual(result.status, "LIMIT_EXCEEDED")
        self.assertEqual(result.total_vectors, 4)
        self.assertEqual(result.visited_vectors, 0)
        self.assertIsNone(result.best_units)
        self.assertIsNone(result.optimum_fitness)
        self.assertEqual(result.equivalent_optimal_vectors, 0)

    def test_failed_partial_enumeration_never_labels_incumbent_optimal(self):
        scenario = parse_scenario(raw_fixture())
        first = decode(scenario, {"a": 1, "b": 1})
        failure = DecodeResult("COMPUTATION_FAILURE", 3, None, error="injected failure")
        with patch("experiments.v3.reference.decode", side_effect=(first, failure)):
            result = enumerate_reference(scenario)
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertEqual(result.visited_vectors, 2)
        self.assertEqual(result.affordable_vectors, 1)
        self.assertIsNone(result.optimum_fitness)
        self.assertIsNone(result.best_units)
        self.assertEqual(result.allocation_units, ())
        self.assertIn("injected failure", result.error)

    def test_corrupt_success_and_false_physical_witness_are_computation_failures(self):
        scenario = parse_scenario(raw_fixture())
        valid = decode(scenario, {"a": 1, "b": 1})
        invalid = [replace(valid, total_energy_kwh=valid.total_energy_kwh + Fraction("0.01")),
                   replace(valid, status="AGGREGATE_PHYSICAL_INFEASIBLE", delivered_units=0,
                           certificate=None), None]
        for candidate in invalid:
            with self.subTest(candidate=candidate), patch("experiments.v3.reference.decode", return_value=candidate):
                result = enumerate_reference(scenario)
            self.assertEqual(result.status, "COMPUTATION_FAILURE")
            self.assertIsNone(result.optimum_fitness)

    def test_precheck_failure_and_unknown_status_are_not_infeasibility(self):
        scenario = parse_scenario(raw_fixture())
        checked = precheck(scenario)
        for value in (replace(checked, status="COMPUTATION_FAILURE", error="injected precheck failure"),
                      replace(checked, status="UNKNOWN")):
            with self.subTest(status=value.status), patch("experiments.v3.reference.precheck", return_value=value):
                result = enumerate_reference(scenario)
            self.assertEqual(result.status, "COMPUTATION_FAILURE")
            self.assertEqual(result.visited_vectors, 0)

    def test_completed_and_baseline_states_have_no_hafi_reference(self):
        completed = raw_fixture()
        completed.update(remaining_days=0, rate_php_per_kwh=None)
        baseline = raw_fixture()
        baseline.update(activities=[], methods=[], appliances=[], fixed_energy_kwh_day="0.1")
        for payload in (completed, baseline):
            result = enumerate_reference(parse_scenario(payload))
            self.assertEqual(result.status, "NOT_APPLICABLE")
            self.assertIsNone(result.optimum_fitness)
            self.assertEqual(result.visited_vectors, 0)

    def test_single_vector_no_discretionary_reference_completes(self):
        payload = raw_fixture()
        for activity in payload["activities"]:
            activity["desired_hours"] = activity["essential_hours"]
        result = enumerate_reference(parse_scenario(payload))
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(result.total_vectors, 1)
        self.assertEqual(result.visited_vectors, 1)
        self.assertEqual(result.equivalent_optimal_vectors, 1)
        self.assertEqual(result.optimum_fitness, (Fraction(1), -Fraction("0.06")))

    def test_input_order_does_not_change_exact_witness(self):
        payload = raw_fixture()
        initial = copy.deepcopy(payload)
        first = enumerate_reference(parse_scenario(payload))
        for key in ("activities", "appliances", "methods"):
            payload[key].reverse()
        second = enumerate_reference(parse_scenario(payload))
        self.assertEqual(replace(first, elapsed_seconds=0), replace(second, elapsed_seconds=0))
        self.assertEqual(raw_fixture(), initial)

    def test_invalid_reference_arguments_fail_before_optimization(self):
        scenario = parse_scenario(raw_fixture())
        for limit in (True, 0, -1, 1.0, 100001):
            with self.subTest(limit=limit), self.assertRaises(ValidationError):
                enumerate_reference(scenario, max_vectors=limit)
        with self.assertRaises(ValidationError):
            enumerate_reference({})


class DescriptiveMetricTests(unittest.TestCase):
    def metrics(self, payload, units):
        scenario = parse_scenario(payload)
        decoded = decode(scenario, dict(zip((a.activity_id for a in scenario.activities), units)))
        self.assertEqual(decoded.status, "FEASIBLE")
        return allocation_metrics(scenario, units, decoded.allocation_units)

    def test_unequal_discretionary_fulfillment_and_exact_money(self):
        result = self.metrics(raw_fixture(), (1, 2))
        self.assertEqual(result.hafi, Fraction(3, 4))
        self.assertEqual(result.hafi_floor, Fraction(1, 2))
        self.assertEqual(result.normalized_gain_above_floor, Fraction(1, 2))
        self.assertEqual(result.discretionary_by_activity, (("a", Fraction(0)), ("b", Fraction(1))))
        self.assertEqual(result.discretionary_min, 0)
        self.assertEqual(result.jain_index, Fraction(1, 2))
        self.assertEqual(result.total_energy_kwh, Fraction("0.12"))
        self.assertEqual(result.projected_cost_php, Fraction("43.20"))
        self.assertEqual(result.remaining_budget_php, Fraction(54))
        self.assertEqual(result.budget_headroom_php, Fraction("10.80"))

    def test_all_zero_discretionary_service_has_undefined_jain_index(self):
        result = self.metrics(raw_fixture(), (1, 1))
        self.assertEqual(result.normalized_gain_above_floor, 0)
        self.assertEqual(result.discretionary_min, 0)
        self.assertIsNone(result.jain_index)

    def test_full_discretionary_service_and_unaffordable_cost_remain_explicit(self):
        result = self.metrics(raw_fixture(), (2, 2))
        self.assertEqual(result.hafi, 1)
        self.assertEqual(result.normalized_gain_above_floor, 1)
        self.assertEqual(result.discretionary_min, 1)
        self.assertEqual(result.jain_index, 1)
        self.assertFalse(result.within_budget)
        self.assertEqual(result.budget_headroom_php, Fraction("-10.80"))

    def test_no_discretionary_activities_has_undefined_normalization_and_fairness(self):
        payload = raw_fixture()
        for activity in payload["activities"]:
            activity["desired_hours"] = activity["essential_hours"]
        result = self.metrics(payload, (1, 1))
        self.assertEqual(result.hafi, 1)
        self.assertEqual(result.hafi_floor, 1)
        self.assertIsNone(result.normalized_gain_above_floor)
        self.assertIsNone(result.discretionary_min)
        self.assertIsNone(result.jain_index)
        self.assertEqual(result.discretionary_by_activity, ())

    def test_different_target_denominators_are_exact(self):
        payload = raw_fixture()
        payload["activities"][0]["desired_hours"] = "1.5"
        result = self.metrics(payload, (2, 1))
        self.assertEqual(result.hafi, Fraction(7, 12))
        self.assertEqual(result.hafi_floor, Fraction(5, 12))
        self.assertEqual(result.normalized_gain_above_floor, Fraction(2, 7))
        self.assertEqual(result.discretionary_by_activity, (("a", Fraction(1, 2)), ("b", Fraction(0))))
        self.assertEqual(result.jain_index, Fraction(1, 2))

    def test_baseline_only_has_no_fulfillment_metrics(self):
        payload = raw_fixture()
        payload.update(activities=[], methods=[], appliances=[], fixed_energy_kwh_day="0.1", incurred_php="5")
        result = self.metrics(payload, ())
        self.assertIsNone(result.hafi)
        self.assertIsNone(result.hafi_floor)
        self.assertIsNone(result.jain_index)
        self.assertEqual(result.total_energy_kwh, Fraction("0.1"))
        self.assertEqual(result.projected_cost_php, Fraction(41))
        self.assertEqual(result.remaining_budget_php, Fraction(49))
        self.assertEqual(result.budget_headroom_php, Fraction(13))

    def test_invalid_units_and_duplicate_method_pairs_are_rejected(self):
        scenario = parse_scenario(raw_fixture())
        decoded = decode(scenario, {"a": 1, "b": 1})
        for units in ((1,), (True, 1), "11", (0, 1)):
            with self.subTest(units=units), self.assertRaises(ValidationError):
                allocation_metrics(scenario, units, decoded.allocation_units)
        duplicate = decoded.allocation_units + (decoded.allocation_units[0],)
        with self.assertRaises(VerificationError):
            allocation_metrics(scenario, (1, 1), duplicate)


if __name__ == "__main__":
    unittest.main()
